"""Deadline-aware dispatch.

Greedy value-density assignment: at each step pick the (team, building) pair with
the highest priority per hour of crew time, but only if the team can arrive BEFORE
the building's pessimistic deadline. Buildings nobody can reach in time are not
silently dropped: they are escalated to remote contact, neighbor mesh, or a
warming-center transport request, with the nearest warm refuge attached.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .models import Team, WarmingCenter
from .risk import Assessment

VISIT_H = 20 / 60.0
MIN_WINDOW_H = 0.5


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


@dataclass
class Stop:
    building_id: str
    eta: datetime
    deadline: datetime
    slack_h: float
    tier: str


@dataclass
class Route:
    team_id: str
    stops: list[Stop] = field(default_factory=list)


@dataclass
class Escalation:
    building_id: str
    tier: str
    reason: str
    nearest_refuge: str | None
    refuge_km: float | None


@dataclass
class DispatchPlan:
    routes: list[Route]
    escalations: list[Escalation]

    def visit_times(self) -> dict[str, datetime]:
        return {s.building_id: s.eta for r in self.routes for s in r.stops}


def plan_dispatch(
    assessments: list[Assessment],
    teams: list[Team],
    now: datetime,
    centers: list[WarmingCenter] | None = None,
    all_assessments: list[Assessment] | None = None,
    plan_horizon_h: float = 24.0,
) -> DispatchPlan:
    targets = {a.building_id: a for a in assessments if a.tier != "STABLE"}
    state = {t.id: [t.lat, t.lon, now] for t in teams}
    speed = {t.id: t.speed_kmh for t in teams}
    routes = {t.id: Route(t.id) for t in teams}

    def deadline_of(a: Assessment) -> datetime:
        rem = a.remaining_pessimistic_h if a.remaining_pessimistic_h is not None else 48.0
        return now + timedelta(hours=max(rem, MIN_WINDOW_H))

    plan_end = now + timedelta(hours=plan_horizon_h)

    def assign(enforce_deadline: bool) -> None:
        while targets:
            best = None
            for tid, (lat, lon, free_at) in state.items():
                for a in targets.values():
                    km = haversine_km(lat, lon, a.lat, a.lon)
                    travel_h = km / speed[tid]
                    arrive = free_at + timedelta(hours=travel_h)
                    dl = deadline_of(a)
                    if arrive > plan_end or (enforce_deadline and arrive > dl):
                        continue
                    score = a.priority / (travel_h + VISIT_H)
                    if best is None or score > best[0]:
                        best = (score, tid, a, arrive, dl)
            if best is None:
                return
            _, tid, a, arrive, dl = best
            routes[tid].stops.append(
                Stop(a.building_id, arrive, dl, round((dl - arrive).total_seconds() / 3600, 2), a.tier)
            )
            state[tid] = [a.lat, a.lon, arrive + timedelta(hours=VISIT_H)]
            del targets[a.building_id]

    # Phase 1: only visits that beat the pessimistic deadline (where lives are saved).
    assign(enforce_deadline=True)
    infeasible = dict(targets)
    # Phase 2: leftover crew time still goes to the rest, late (negative slack), to cut exposure.
    assign(enforce_deadline=False)
    targets = infeasible  # these also get remote-contact escalation below

    refuges = [(a.lat, a.lon, a.building_id) for a in (all_assessments or []) if a.tier == "STABLE"]
    escalations = []
    for a in sorted(targets.values(), key=lambda x: -x.priority):
        ref, ref_km = None, None
        if centers:
            c = min(centers, key=lambda c: haversine_km(a.lat, a.lon, c.lat, c.lon))
            ref, ref_km = c.id, haversine_km(a.lat, a.lon, c.lat, c.lon)
        if refuges:
            lat, lon, rid = min(refuges, key=lambda r: haversine_km(a.lat, a.lon, r[0], r[1]))
            km = haversine_km(a.lat, a.lon, lat, lon)
            if ref_km is None or km < min(ref_km, 0.5):
                ref, ref_km = f"neighbor:{rid}", km
        escalations.append(
            Escalation(
                a.building_id, a.tier,
                "no crew can arrive before pessimistic deadline: use remote contact / neighbor mesh / transport",
                ref, None if ref_km is None else round(ref_km, 2),
            )
        )
    return DispatchPlan([r for r in routes.values() if r.stops], escalations)
