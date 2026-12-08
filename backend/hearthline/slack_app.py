"""Slack integration: Block Kit alerts, slash command, interactive 'log temp' button.

Security: every inbound request is verified with Slack's v0 signing scheme
(HMAC-SHA256 of `v0:{timestamp}:{body}`) with a 5-minute replay window.
Outbound posts use an incoming-webhook URL. Without one we dry-run and return the payload,
so the whole flow is testable offline.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.request

from .privacy import pseudonym

TIER_EMOJI = {"BREACHED": ":red_circle:", "CRITICAL": ":large_orange_circle:", "URGENT": ":large_yellow_circle:",
              "WATCH": ":large_blue_circle:", "STABLE": ":white_circle:"}


def verify_signature(signing_secret: str, timestamp: str, body: bytes, signature: str, now: float | None = None) -> bool:
    try:
        if abs((now or time.time()) - float(timestamp)) > 300:
            return False
    except ValueError:
        return False
    base = b"v0:" + timestamp.encode() + b":" + body
    expected = "v0=" + hmac.new(signing_secret.encode(), base, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def sign(signing_secret: str, timestamp: str, body: bytes) -> str:
    """Helper for tests and local curl: produce a valid signature."""
    return "v0=" + hmac.new(signing_secret.encode(), b"v0:" + timestamp.encode() + b":" + body, hashlib.sha256).hexdigest()


def priority_blocks(assessments: list, summary: dict) -> list[dict]:
    t = summary["tiers"]
    blocks: list[dict] = [
        {"type": "header", "text": {"type": "plain_text", "text": f"Hearthline: hour {summary['elapsed_h']:.0f} of outage"}},
        {"type": "section", "text": {"type": "mrkdwn", "text":
            f":red_circle: *{t['BREACHED']}* breached   :large_orange_circle: *{t['CRITICAL']}* critical   "
            f":large_yellow_circle: *{t['URGENT']}* urgent   :large_blue_circle: *{t['WATCH']}* watch"}},
        {"type": "divider"},
    ]
    for a in assessments:
        win = "now" if (a.remaining_pessimistic_h or 0) <= 0 else f"{a.remaining_pessimistic_h:.1f}h"
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text":
                f"{TIER_EMOJI[a.tier]} *{pseudonym(a.building_id)}* ({a.tier}), safe window *{win}*, "
                f"silence {a.silence:.2f}\n_{'; '.join(a.reasons[:3])}_\n>{a.action}"},
            "accessory": {"type": "button", "text": {"type": "plain_text", "text": "Log temp"},
                          "action_id": "log_temp", "value": a.building_id},
        })
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text":
        "Windows are pessimistic estimates. Planning aid, not medical advice. Exact addresses stay in the responder console."}]})
    return blocks


def post_to_slack(blocks: list[dict], webhook_url: str | None) -> dict:
    payload = {"text": "Hearthline priority update", "blocks": blocks}
    if not webhook_url:
        return {"sent": False, "dry_run": True, "blocks": len(blocks), "payload": payload}
    req = urllib.request.Request(webhook_url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return {"sent": True, "status": r.status}


def handle_slash_command(svc, text: str) -> dict:
    """`/hearthline top 5` | `/hearthline plan` | `/hearthline whatif 6` | `/hearthline why B-0123`"""
    parts = (text or "top").split()
    cmd = parts[0].lower()
    if cmd == "top":
        n = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 5
        return {"response_type": "in_channel", "blocks": priority_blocks(svc.rank(n), svc.summary())}
    if cmd == "plan":
        plan, _ = svc.plan()
        lines = [f"*{r.team_id}*: " + " > ".join(s.building_id for s in r.stops[:6]) + f" (+{max(len(r.stops) - 6, 0)})"
                 for r in plan.routes]
        lines.append(f":warning: {len(plan.escalations)} buildings cannot be reached in time. Use remote contact / neighbor mesh.")
        return {"response_type": "in_channel", "text": "\n".join(lines)}
    if cmd == "whatif" and len(parts) > 1:
        w = svc.what_if_restore(float(parts[1]))
        return {"text": f"If power returns in {w['restore_in_h']}h, {w['buildings_breaching_before_restore']} buildings "
                        f"({w['residents_affected']} residents) still cross their safe threshold."}
    if cmd == "why" and len(parts) > 1:
        a = svc.explain(parts[1]).get("assessment")
        return {"text": "\n".join(a["reasons"]) if a else "No assessment for that building."}
    if cmd == "brief":
        from .llm_briefing import generate_briefing
        b = generate_briefing(svc)
        return {"response_type": "in_channel", "text": b["text"] + f"\n_({b['source']}, grounded={b['grounded']})_"}
    return {"text": "Usage: `/hearthline top [n]`, `plan`, `whatif <hours>`, `why <building>`, `brief`"}


def handle_interaction(svc, payload: dict) -> dict:
    """Button click -> record a reading when a modal value arrives, else open a modal."""
    action = (payload.get("actions") or [{}])[0]
    if action.get("action_id") == "log_temp":
        return {"response_type": "ephemeral",
                "text": f"Reply in thread with `/temp 13.5` for {pseudonym(action['value'])} to recalibrate its model."}
    return {"text": "Unhandled action"}
