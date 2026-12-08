"""GitHub as the incident ledger + calibration feedback loop.

* Each CRITICAL/BREACHED building gets ONE issue, titled with a pseudonym (never an address),
  so every welfare check has an assignee, an audit trail, and a place to report the indoor reading.
* A responder comments `/temp 13.5`; the webhook parses it and recalibrates that building's model.
* Closing the issue (check complete) is the human-in-the-loop record that the household was reached.
Dry-run unless GITHUB_TOKEN and GITHUB_REPO are set.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import urllib.request

from .calibration import parse_temp_comment
from .privacy import pseudonym

API = "https://api.github.com"


def incident_issue_body(a) -> str:
    return (
        f"**Tier:** {a.tier}  \n**Predicted safe window (pessimistic):** "
        f"{'now' if (a.remaining_pessimistic_h or 0) <= 0 else f'{a.remaining_pessimistic_h:.1f}h'}  \n"
        f"**Residents:** {a.residents}  **Silence index:** {a.silence}\n\n"
        "### Why\n" + "\n".join(f"- {r}" for r in a.reasons) +
        f"\n\n### Action\n{a.action}\n\n"
        "### Close the loop\nOn arrival, comment `/temp <indoor °C>` so the model learns this building. "
        "Close the issue when the household is safe.\n\n"
        "<!-- hearthline:" + a.building_id + " -->\n_Exact address is only in the responder console._"
    )


def open_incident_issues(assessments: list, max_issues: int = 5) -> dict:
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPO")
    picks = [a for a in assessments if a.tier in ("BREACHED", "CRITICAL")][:max_issues]
    issues = [{"title": f"[{a.tier}] Welfare check {pseudonym(a.building_id)}", "body": incident_issue_body(a),
               "labels": ["hearthline", a.tier.lower(), "welfare-check"]} for a in picks]
    if not (token and repo):
        return {"dry_run": True, "would_create": len(issues), "issues": issues}
    created = []
    for i in issues:
        req = urllib.request.Request(
            f"{API}/repos/{repo}/issues", data=json.dumps(i).encode(), method="POST",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            created.append(json.load(r)["html_url"])
    return {"dry_run": False, "created": created}


def verify_github_signature(secret: str, body: bytes, header: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header or "")


def handle_webhook(svc, event: str, payload: dict) -> dict:
    """issue_comment.created containing `/temp N` -> recalibrate building from the issue marker."""
    if event != "issue_comment" or payload.get("action") != "created":
        return {"ignored": event}
    temp = parse_temp_comment(payload["comment"]["body"])
    issue_body = payload["issue"].get("body") or ""
    marker = "<!-- hearthline:"
    if temp is None or marker not in issue_body:
        return {"ignored": "no /temp reading or not a hearthline issue"}
    bid = issue_body.split(marker, 1)[1].split("-->", 1)[0].strip()
    return {"building": pseudonym(bid), "reading_c": temp, "new_ua_scale": svc.observe(bid, temp)}
