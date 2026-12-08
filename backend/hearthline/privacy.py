"""Role-based redaction. A vulnerability map is also a map of vulnerable people,
so access is tiered:

  responder : exact location (needed to knock on a door)
  planner   : ~1 km grid cells with counts only
  public    : tier totals only
"""
from __future__ import annotations

import hashlib
import hmac
import os

_KEY = os.environ.get("HEARTHLINE_PSEUDONYM_KEY", "dev-only-change-me").encode()


def pseudonym(building_id: str) -> str:
    return "H-" + hmac.new(_KEY, building_id.encode(), hashlib.sha256).hexdigest()[:8]


def coarsen(lat: float, lon: float, cell_deg: float = 0.01) -> tuple[float, float]:
    return round(round(lat / cell_deg) * cell_deg, 4), round(round(lon / cell_deg) * cell_deg, 4)


def redact(assessments: list, role: str) -> list[dict]:
    """Return JSON-safe rows appropriate for `role`."""
    if role == "responder":
        return [{**a.__dict__} for a in assessments]
    if role == "planner":
        cells: dict[tuple[float, float], dict] = {}
        for a in assessments:
            key = coarsen(a.lat, a.lon)
            c = cells.setdefault(key, {"lat": key[0], "lon": key[1], "count": 0, "worst": "STABLE"})
            c["count"] += 1
            order = ["STABLE", "WATCH", "URGENT", "CRITICAL", "BREACHED"]
            if order.index(a.tier) > order.index(c["worst"]):
                c["worst"] = a.tier
        return list(cells.values())
    totals: dict[str, int] = {}
    for a in assessments:
        totals[a.tier] = totals.get(a.tier, 0) + 1
    return [{"tier": k, "count": v} for k, v in totals.items()]
