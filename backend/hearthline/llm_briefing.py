"""AI layer: a grounded, LLM-written shift briefing.

Design rules (this is an emergency tool, so the model is a *writer*, never the *decider*):
  * The LLM receives only structured facts computed by the physics/risk engine, with
    pseudonymised building ids. It never sees addresses, names or raw resident data.
  * It may not introduce numbers. Every number in its answer is checked against the facts;
    if any number is not grounded we discard the text and use the deterministic template.
  * No API key, no network, an error, or an ungrounded answer all degrade to the template,
    so the briefing always works during an outage.
Calls the Anthropic Messages API over plain HTTPS (no SDK dependency).
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Callable

from .privacy import pseudonym

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = os.environ.get("HEARTHLINE_LLM_MODEL", "claude-sonnet-5-5")

SYSTEM = (
    "You write a six-line shift briefing for an emergency operations centre during a winter power outage. "
    "Use ONLY the facts in the JSON the user sends. Never invent or calculate new numbers, names, places or "
    "medical claims. Refer to buildings by their pseudonym. State that safe windows are pessimistic estimates. "
    "Plain sentences, no numbering, no markdown. This is a planning aid, not medical advice."
)

Post = Callable[[dict, dict], dict]


def facts(svc, n: int = 5) -> dict:
    plan, ass = svc.plan()
    top = [a for a in ass if a.tier != "STABLE"][:n]
    w6 = svc.what_if_restore(6)
    return {
        "hours_since_outage": svc.elapsed_h,
        "tiers": svc.summary()["tiers"],
        "top_buildings": [
            {"id": pseudonym(a.building_id), "tier": a.tier,
             "safe_window_hours": None if a.remaining_pessimistic_h is None else round(max(a.remaining_pessimistic_h, 0), 1),
             "silence_index": a.silence, "reasons": a.reasons[:3], "action": a.action}
            for a in top
        ],
        "crews_with_routes": len(plan.routes),
        "buildings_no_crew_can_reach_in_time": len(plan.escalations),
        "restore_scenario_hours": 6,
        "if_power_returns_in_6h": {"still_breach": w6["buildings_breaching_before_restore"],
                                   "residents_affected": w6["residents_affected"]},
    }


def deterministic_briefing(f: dict) -> str:
    t = f["tiers"]
    lines = [
        f"Hour {f['hours_since_outage']:g} of the outage: {t['BREACHED']} buildings have crossed their safe temperature, "
        f"{t['CRITICAL']} are critical, {t['URGENT']} urgent and {t['WATCH']} on watch.",
    ]
    for b in f["top_buildings"][:3]:
        w = "now" if not b["safe_window_hours"] else f"{b['safe_window_hours']:g} h"
        lines.append(f"{b['id']} ({b['tier']}): safe window {w}, silence index {b['silence_index']}. {b['action']}")
    lines.append(f"{f['crews_with_routes']} crews have routes; {f['buildings_no_crew_can_reach_in_time']} buildings cannot be reached "
                 "in time and need remote contact, neighbour check or warming-centre transport.")
    w = f["if_power_returns_in_6h"]
    lines.append(f"If power returns in {f['restore_scenario_hours']} h, {w['still_breach']} buildings ({w['residents_affected']} residents) still cross "
                 "their threshold. Windows are pessimistic estimates. Planning aid, not medical advice.")
    return "\n".join(lines)


_NUM = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")


def _numbers(text: str) -> list[float]:
    return [float(x) for x in _NUM.findall(text)]


def is_grounded(text: str, f: dict) -> bool:
    """Every number in `text` must appear in the facts (within rounding)."""
    allowed = _numbers(json.dumps(f))
    allowed += [round(x) for x in allowed]
    for x in _numbers(text):
        if not any(abs(x - a) <= 0.051 for a in allowed):
            return False
    return True


def _default_post(headers: dict, body: dict) -> dict:
    req = urllib.request.Request(API_URL, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def generate_briefing(svc, n: int = 5, post: Post | None = None, model: str | None = None) -> dict:
    f = facts(svc, n)
    key = os.environ.get("ANTHROPIC_API_KEY")
    fallback = {"text": deterministic_briefing(f), "source": "template", "grounded": True, "model": None}
    if not key and post is None:
        return fallback
    body = {"model": model or DEFAULT_MODEL, "max_tokens": 500, "system": SYSTEM,
            "messages": [{"role": "user", "content": "Facts:\n" + json.dumps(f, indent=1)}]}
    headers = {"x-api-key": key or "test", "anthropic-version": "2023-06-01", "content-type": "application/json"}
    try:
        resp = (post or _default_post)(headers, body)
        text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text").strip()
    except Exception as e:  # network down, auth, rate limit: the briefing must still work
        return {**fallback, "error": type(e).__name__}
    if not text or not is_grounded(text, f):
        return {**fallback, "rejected_llm_output": True}
    return {"text": text, "source": "llm", "grounded": True, "model": body["model"]}
