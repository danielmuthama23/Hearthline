import asyncio
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from hearthline.github_ops import handle_webhook, open_incident_issues, verify_github_signature
from hearthline.privacy import pseudonym
from hearthline.service import HearthlineService
from hearthline.slack_app import handle_slash_command, post_to_slack, priority_blocks, sign, verify_signature


@pytest.fixture(scope="module")
def svc():
    return HearthlineService(n=150, seed=3)


def test_slack_signature_roundtrip_and_replay_window():
    body, ts = b"text=top", str(int(time.time()))
    sig = sign("s3cret", ts, body)
    assert verify_signature("s3cret", ts, body, sig)
    assert not verify_signature("wrong", ts, body, sig)
    assert not verify_signature("s3cret", ts, b"text=tampered", sig)
    old = str(int(time.time()) - 3600)
    assert not verify_signature("s3cret", old, body, sign("s3cret", old, body))


def test_slack_blocks_never_leak_building_ids_or_addresses(svc):
    blocks = priority_blocks(svc.rank(3), svc.summary())
    text = json.dumps(blocks)
    top = svc.rank(1)[0]
    assert pseudonym(top.building_id) in text
    assert f"*{top.building_id}*" not in text
    assert post_to_slack(blocks, None)["dry_run"] is True


def test_slash_commands(svc):
    assert handle_slash_command(svc, "top 3")["blocks"]
    assert "cannot be reached" in handle_slash_command(svc, "plan")["text"]
    assert "power returns" in handle_slash_command(svc, "whatif 6")["text"]
    assert "Usage" in handle_slash_command(svc, "nonsense")["text"]


def test_github_issue_dry_run_is_pseudonymised(svc):
    out = open_incident_issues(svc.rank(30), max_issues=3)
    assert out["dry_run"] and out["would_create"] >= 1
    for i in out["issues"]:
        assert "B-0" not in i["title"] and "welfare-check" in i["labels"]


def test_github_comment_recalibrates_building(svc):
    top = svc.rank(1)[0]
    payload = {"action": "created", "comment": {"body": "On site. /temp 9.5"},
               "issue": {"body": f"x <!-- hearthline:{top.building_id} --> y"}}
    out = handle_webhook(svc, "issue_comment", payload)
    assert out["reading_c"] == 9.5 and top.building_id in svc.calib.scales
    assert handle_webhook(svc, "push", {})["ignored"] == "push"


def test_github_signature():
    body = b'{"a":1}'
    good = "sha256=" + hmac.new(b"k", body, hashlib.sha256).hexdigest()
    assert verify_github_signature("k", body, good) and not verify_github_signature("k", body, "sha256=bad")


def test_mcp_tools_registered_and_callable():
    from hearthline import mcp_server as m

    names = {t.name for t in asyncio.run(m.mcp.list_tools())}
    assert {"situation_summary", "priority_list", "explain_building", "dispatch_plan",
            "what_if_power_restored", "record_indoor_reading", "alert_slack", "open_github_incidents", "ai_shift_briefing"} <= names
    res = asyncio.run(m.mcp.call_tool("situation_summary", {}))
    assert res is not None


def test_api_role_gating(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("HEARTHLINE_DEV", "0")
    from hearthline import api

    api.ROLE_KEYS["k-resp"] = "responder"
    c = TestClient(api.app)
    assert "features" not in c.get("/api/risk?role=responder").json()  # ?role= ignored outside dev mode
    assert c.get("/api/priority").status_code == 403
    r = c.get("/api/risk", headers={"x-api-key": "k-resp"}).json()
    assert r["role"] == "responder" and r["features"]
    assert c.post("/slack/commands", content=b"text=top").status_code == 401
