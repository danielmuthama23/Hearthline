"""Hearthline as an MCP server.

Any MCP client (Claude Desktop, Claude Code, an EOC copilot) can ask in plain
language: "Who is going to need help next, and which crew should go?" and get
structured, explainable answers. Responder-role data only: exact locations are
exposed, so run this server inside the emergency-operations network.

Run:   python -m hearthline mcp          (stdio)
"""
from __future__ import annotations

import os
from dataclasses import asdict

from mcp.server.mcpserver import MCPServer

from .github_ops import incident_issue_body, open_incident_issues
from .service import HearthlineService
from .slack_app import post_to_slack, priority_blocks

mcp = MCPServer(
    "hearthline",
    instructions=(
        "Hearthline predicts which buildings become unsafe from cold NEXT, before residents call. "
        "Start with situation_summary, then priority_list. Use explain_building before telling a "
        "responder why a building is ranked. Windows are PESSIMISTIC (uncertainty-aware); say so. "
        "Never present thresholds as medical advice."
    ),
)
_svc: HearthlineService | None = None


def svc() -> HearthlineService:
    global _svc
    if _svc is None:
        _svc = HearthlineService(calib_path=os.environ.get("HEARTHLINE_CALIB", "calibration.json"))
    return _svc


@mcp.tool()
def situation_summary(hours_since_outage: float | None = None) -> dict:
    """Tier counts across the outage area, optionally advancing the clock (hours since outage began)."""
    if hours_since_outage is not None:
        svc().elapsed_h = hours_since_outage
    return svc().summary()


@mcp.tool()
def priority_list(limit: int = 10) -> list[dict]:
    """Buildings predicted to need help next, ranked by vulnerability x silence / remaining safe window."""
    return [asdict(a) for a in svc().rank(limit)]


@mcp.tool()
def explain_building(building_id: str) -> dict:
    """Full reasoning and projected indoor temperature curve (median and pessimistic) for one building."""
    return svc().explain(building_id)


@mcp.tool()
def dispatch_plan() -> dict:
    """Deadline-aware crew routes, plus escalations for buildings no crew can reach in time."""
    plan, _ = svc().plan()
    return {
        "routes": [
            {"team": r.team_id, "stops": [{"building": s.building_id, "eta": s.eta.isoformat(),
                                           "slack_h": s.slack_h, "tier": s.tier} for s in r.stops[:12]],
             "total_stops": len(r.stops)}
            for r in plan.routes
        ],
        "escalations": [asdict(e) for e in plan.escalations[:15]],
        "escalation_total": len(plan.escalations),
    }


@mcp.tool()
def what_if_power_restored(in_hours: float) -> dict:
    """If power returns in N hours, how many buildings still cross their safe threshold first?"""
    return svc().what_if_restore(in_hours)


@mcp.tool()
def record_indoor_reading(building_id: str, temp_c: float) -> dict:
    """Responder reports a measured indoor temperature; the building's thermal model is recalibrated."""
    return {"building_id": building_id, "new_ua_scale": svc().observe(building_id, temp_c)}


@mcp.tool()
def ai_shift_briefing(n: int = 5) -> dict:
    """LLM-written shift briefing, grounded: it may only cite numbers Hearthline computed. Falls back to a template."""
    from .llm_briefing import generate_briefing
    return generate_briefing(svc(), n=n)


@mcp.tool()
def alert_slack(channel_webhook_env: str = "SLACK_WEBHOOK_URL", limit: int = 5) -> dict:
    """Post the current top-priority buildings to the incident Slack channel (dry-run if no webhook set)."""
    s = svc()
    return post_to_slack(priority_blocks(s.rank(limit), s.summary()), os.environ.get(channel_webhook_env))


@mcp.tool()
def open_github_incidents(max_issues: int = 5) -> dict:
    """Open pseudonymised GitHub incident issues for CRITICAL/BREACHED buildings (dry-run unless configured)."""
    return open_incident_issues(svc().rank(max_issues * 3), max_issues=max_issues)


@mcp.resource("hearthline://heat-risk.geojson")
def heat_risk_geojson() -> dict:
    """Live heat-risk map as GeoJSON (responder role)."""
    return svc().geojson("responder")


@mcp.prompt()
def shift_briefing() -> str:
    return (
        "Run situation_summary, then priority_list(10), then dispatch_plan. Write a 6-line shift "
        "briefing: tier counts, the 3 most urgent buildings with the single reason each, which crews "
        "go where, how many escalations need remote contact, and what_if_power_restored(6)."
    )


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
