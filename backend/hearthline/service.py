"""One service object shared by the CLI, REST API, Slack handler and MCP server."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta

from .calibration import SETPOINT_C, Calibration, Observation
from .dispatch import DispatchPlan, plan_dispatch
from .models import Building
from .privacy import redact
from .risk import Assessment, assess_all, assess_building, tier_counts
from .sim import City, generate_city
from .thermal import cool
from .weather import get_forecast


class HearthlineService:
    def __init__(self, n: int = 400, seed: int = 7, elapsed_h: float = 4.0,
                 live_weather: bool = False, calib_path: str | None = None):
        self.city: City = generate_city(n, seed)
        self.elapsed_h = elapsed_h
        self.forecast = get_forecast(44.98, -93.27, self.city.outage_start - timedelta(hours=2), live_weather)
        self.calib_path = calib_path
        self.calib = Calibration.load(calib_path) if calib_path else Calibration()
        self._by_id = {b.id: b for b in self.city.buildings}

    @property
    def now(self) -> datetime:
        return self.city.outage_start + timedelta(hours=self.elapsed_h)

    def assessments(self, elapsed_h: float | None = None) -> list[Assessment]:
        if elapsed_h is not None:
            self.elapsed_h = elapsed_h
        return assess_all(self.city.buildings, self.now, self.forecast, self.calib)

    def summary(self) -> dict:
        a = self.assessments()
        return {"elapsed_h": self.elapsed_h, "tiers": tier_counts(a), "assessed": len(a)}

    def rank(self, limit: int = 15) -> list[Assessment]:
        return self.assessments()[:limit]

    def plan(self) -> tuple[DispatchPlan, list[Assessment]]:
        a = self.assessments()
        return plan_dispatch(a, self.city.teams, self.now, self.city.centers, a), a

    def explain(self, building_id: str) -> dict:
        b: Building = self._by_id[building_id]
        a = assess_building(b, self.now, self.forecast, self.calib)
        if a is None:
            return {"building_id": building_id, "note": "not in outage or no residents"}
        scale, pessimism = self.calib.scale_for(b.id)
        elapsed = self.elapsed_h
        pes = cool(b, SETPOINT_C, b.outage_start, self.forecast, elapsed + 24, scale * pessimism)
        med = cool(b, SETPOINT_C, b.outage_start, self.forecast, elapsed + 24, scale)
        pick = lambda tr: [(round(h, 1), round(t, 1)) for h, t in tr if abs((h - elapsed) % 2) < 1e-9 and h >= elapsed]
        return {
            "assessment": asdict(a),
            "calibrated": b.id in self.calib.scales,
            "projected_indoor_temp_c": {"median": pick(med), "pessimistic": pick(pes)},
        }

    def what_if_restore(self, hours: float) -> dict:
        """If power returns in `hours`, who still breaches first? (answers: where to pre-position)"""
        a = self.assessments()
        doomed = [x for x in a if x.remaining_pessimistic_h is not None and x.remaining_pessimistic_h <= hours]
        return {
            "restore_in_h": hours,
            "buildings_breaching_before_restore": len(doomed),
            "residents_affected": sum(x.residents for x in doomed),
            "top": [(x.building_id, x.tier, x.remaining_pessimistic_h) for x in doomed[:10]],
        }

    def observe(self, building_id: str, temp_c: float, at: datetime | None = None) -> float:
        b = self._by_id[building_id]
        new = self.calib.update(b, self.forecast, [Observation(building_id, at or self.now, temp_c)])
        if self.calib_path:
            self.calib.save(self.calib_path)
        return new

    def geojson(self, role: str = "responder") -> dict:
        rows = redact(self.assessments(), role)
        feats = []
        for r in rows:
            if "lat" not in r:
                continue
            props = {k: v for k, v in r.items() if k not in ("lat", "lon")}
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}, "properties": props})
        return {"type": "FeatureCollection", "features": feats, "summary": self.summary()}
