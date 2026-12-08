"""REST API + dashboard host. One process serves: map, Slack commands, GitHub webhooks."""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from .github_ops import handle_webhook, verify_github_signature
from .privacy import redact
from .service import HearthlineService
from .slack_app import handle_interaction, handle_slash_command, verify_signature

app = FastAPI(title="Hearthline", version="0.1.0")
svc = HearthlineService(calib_path=os.environ.get("HEARTHLINE_CALIB", "calibration.json"))
STATIC = Path(os.environ.get("HEARTHLINE_FRONTEND") or Path(__file__).resolve().parents[2] / "frontend" / "dashboard")
ROLE_KEYS = {k: r for r, k in (("responder", os.environ.get("RESPONDER_KEY")), ("planner", os.environ.get("PLANNER_KEY"))) if k}


def role_for(request: Request) -> str:
    """Public by default; elevated roles need an API key (dev mode: ?role= honoured only if HEARTHLINE_DEV=1)."""
    key = request.headers.get("x-api-key", "")
    if key in ROLE_KEYS:
        return ROLE_KEYS[key]
    if os.environ.get("HEARTHLINE_DEV") == "1":
        return request.query_params.get("role", "public")
    return "public"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/summary")
def summary(hours: float | None = None):
    if hours is not None:
        svc.elapsed_h = hours
    return svc.summary()


@app.get("/api/risk")
def risk(request: Request, hours: float | None = None):
    role = role_for(request)
    if hours is not None:
        svc.elapsed_h = hours
    if role == "public":
        return JSONResponse({"role": role, "summary": svc.summary()})
    return JSONResponse({"role": role, **svc.geojson(role)})


@app.get("/api/priority")
def priority(request: Request, limit: int = 15):
    if role_for(request) != "responder":
        raise HTTPException(403, "responder role required")
    return [a.__dict__ for a in svc.rank(limit)]


@app.get("/api/briefing")
def briefing(request: Request, n: int = 5):
    if role_for(request) != "responder":
        raise HTTPException(403, "responder role required")
    from .llm_briefing import generate_briefing
    return generate_briefing(svc, n=n)


@app.get("/api/dispatch")
def dispatch(request: Request):
    if role_for(request) != "responder":
        raise HTTPException(403, "responder role required")
    plan, _ = svc.plan()
    return {
        "routes": [{"team": r.team_id, "stops": [{"building": s.building_id, "eta": s.eta.isoformat(), "slack_h": s.slack_h}
                                                for s in r.stops]} for r in plan.routes],
        "escalations": [e.__dict__ for e in plan.escalations],
    }


@app.post("/slack/commands")
async def slack_commands(request: Request):
    body = await request.body()
    secret = os.environ.get("SLACK_SIGNING_SECRET", "")
    if not verify_signature(secret, request.headers.get("x-slack-request-timestamp", ""), body,
                            request.headers.get("x-slack-signature", "")):
        raise HTTPException(401, "bad signature")
    form = parse_qs(body.decode())
    return handle_slash_command(svc, form.get("text", [""])[0])


@app.post("/slack/interactions")
async def slack_interactions(request: Request):
    body = await request.body()
    secret = os.environ.get("SLACK_SIGNING_SECRET", "")
    if not verify_signature(secret, request.headers.get("x-slack-request-timestamp", ""), body,
                            request.headers.get("x-slack-signature", "")):
        raise HTTPException(401, "bad signature")
    payload = json.loads(parse_qs(body.decode())["payload"][0])
    return handle_interaction(svc, payload)


@app.post("/github/webhook")
async def github_webhook(request: Request):
    body = await request.body()
    secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    if not verify_github_signature(secret, body, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(401, "bad signature")
    return handle_webhook(svc, request.headers.get("x-github-event", ""), json.loads(body))
