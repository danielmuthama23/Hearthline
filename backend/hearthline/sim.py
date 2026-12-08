"""Synthetic winter-storm city + a fair head-to-head against reactive dispatch.

Honesty rules baked in:
  * The simulator holds a HIDDEN true heat-loss scale per building (lognormal, ~20% spread).
    Hearthline only sees archetype priors, so its predictions are genuinely uncertain.
  * Reactive crews start at t=0 (outage start); Hearthline crews only start at `now`.
  * Both strategies use identical crews, speeds and visit durations.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .calibration import SETPOINT_C
from .dispatch import VISIT_H, haversine_km, plan_dispatch
from .models import Building, Forecast, Resident, Team, WarmingCenter
from .risk import BACKUP_HEAT_W, assess_all, building_threshold_c, silence_index  # noqa: F401
from .thermal import cool, time_to_threshold
from .weather import synthetic_storm

CENTER = (44.9778, -93.2650)
DEFAULT_OUTAGE = datetime(2026, 12, 7, 2, 0, tzinfo=timezone.utc)


@dataclass
class City:
    buildings: list[Building]
    teams: list[Team]
    centers: list[WarmingCenter]
    truth_scale: dict[str, float]
    outage_start: datetime


def _resident(rng: random.Random, elderly: bool, alone: bool) -> Resident:
    if elderly:
        age = rng.randint(70, 94)
    elif rng.random() < 0.05:
        age = rng.randint(0, 2)
    else:
        age = rng.randint(3, 64)
    old = age >= 65
    return Resident(
        age=age,
        mobility_limited=rng.random() < (0.30 if old else 0.04),
        medical_device_needs_power=rng.random() < (0.10 if old else 0.02),
        lives_alone=alone,
        has_working_comms=rng.random() < (0.70 if old else 0.90),
        has_backup_heat=rng.random() < (0.04 if old else 0.10),
    )


def generate_city(n: int = 400, seed: int = 7, outage_start: datetime = DEFAULT_OUTAGE) -> City:
    rng = random.Random(seed)
    names = ["mobile_home", "leaky_flat", "timber_house", "old_masonry", "modern_insulated"]
    base_w = [0.08, 0.30, 0.25, 0.22, 0.15]
    elderly_w = [0.12, 0.40, 0.20, 0.23, 0.05]
    buildings: list[Building] = []
    truth: dict[str, float] = {}
    for i in range(n):
        elderly_alone = rng.random() < 0.14
        if elderly_alone:
            residents = [_resident(rng, True, True)]
            arch = rng.choices(names, elderly_w)[0]
        else:
            size = rng.choice([1, 2, 2, 3, 4])
            elderly_hh = rng.random() < 0.12
            residents = [_resident(rng, elderly_hh and k == 0, size == 1) for k in range(size)]
            arch = rng.choices(names, base_w)[0]
        area = rng.uniform(35, 80) if arch == "leaky_flat" else rng.uniform(40, 90) if arch == "mobile_home" else rng.uniform(70, 180)
        bid = f"B-{i:04d}"
        buildings.append(
            Building(
                id=bid,
                lat=CENTER[0] + rng.gauss(0, 0.045),
                lon=CENTER[1] + rng.gauss(0, 0.06),
                floor_area_m2=round(area, 1),
                archetype=arch,
                residents=residents,
                outage_start=None,
            )
        )
        truth[bid] = rng.lognormvariate(0, 0.2)
    # Rolling grid failure: four zones lose power at different times (storm front moving in).
    for b in buildings:
        zone = int(b.lat > CENTER[0]) * 2 + int(b.lon > CENTER[1])
        if rng.random() < 0.92:
            b.outage_start = outage_start + timedelta(hours=[0.0, 1.0, 2.0, 3.0][zone])
    depots = [(44.95, -93.30), (45.01, -93.22), (44.97, -93.19)]
    teams = [Team(f"T{k + 1}", *depots[k % 3]) for k in range(5)]
    centers = [WarmingCenter("WC-North", 45.03, -93.27), WarmingCenter("WC-South", 44.92, -93.25)]
    return City(buildings, teams, centers, truth, outage_start)


def _true_cross(city: City, forecast: Forecast, b: Building, thr: float, horizon_abs: float) -> float | None:
    """True threshold-crossing time in hours since city.outage_start (absolute), using hidden physics."""
    off = (b.outage_start - city.outage_start).total_seconds() / 3600.0
    if horizon_abs - off <= 0:
        return None
    extra = BACKUP_HEAT_W if any(r.has_backup_heat for r in b.residents) else 0.0
    traj = cool(b, SETPOINT_C, b.outage_start, forecast, horizon_abs - off + 1, city.truth_scale[b.id], extra)
    t = time_to_threshold(traj, thr)
    return None if t is None else t + off


def evaluate(city: City, forecast: Forecast, visits_h: dict[str, float], horizon_end_h: float) -> dict:
    at_risk = reached = hi_total = hi_reached = 0
    exposure = hv_exposure = 0.0
    for b in city.buildings:
        if b.outage_start is None or not b.residents:
            continue
        thr = building_threshold_c(b)
        cross = _true_cross(city, forecast, b, thr, horizon_end_h + 1)
        if cross is None or cross > horizon_end_h:
            continue
        at_risk += 1
        high = any(r.age >= 75 or r.medical_device_needs_power for r in b.residents)
        hi_total += high
        v = visits_h.get(b.id)
        if v is not None and v <= cross:
            reached += 1
            hi_reached += high
        else:
            end = v if (v is not None and v <= horizon_end_h) else horizon_end_h
            ph = max(0.0, end - cross) * len(b.residents)
            exposure += ph
            if high:
                hv_exposure += ph
    return {
        "buildings_that_truly_breach": at_risk,
        "reached_before_breach": reached,
        "high_vulnerability_total": hi_total,
        "high_vulnerability_reached_in_time": hi_reached,
        "person_hours_below_threshold": round(exposure, 1),
        "high_vulnerability_person_hours": round(hv_exposure, 1),
    }


def crew_sweep(crew_counts=(5, 10, 20), seeds=(7, 8, 9), n: int = 400, elapsed_h: float = 4.0) -> list[dict]:
    """Honest sensitivity analysis: does the advantage hold as crew capacity changes?"""
    depots = [(44.95, -93.30), (45.01, -93.22), (44.97, -93.19)]
    rows = []
    for crews in crew_counts:
        for seed in seeds:
            city = generate_city(n, seed)
            city.teams = [Team(f"T{k + 1}", *depots[k % 3]) for k in range(crews)]
            fc = synthetic_storm(city.outage_start - timedelta(hours=2))
            now = city.outage_start + timedelta(hours=elapsed_h)
            end = elapsed_h + 24.0
            ass = assess_all(city.buildings, now, fc)
            plan = plan_dispatch(ass, city.teams, now, city.centers, ass)
            hl = {k: (v - city.outage_start).total_seconds() / 3600 for k, v in plan.visit_times().items()}
            a, r = evaluate(city, fc, hl, end), evaluate(city, fc, reactive_visits(city, fc, end, seed), end)
            rows.append({"crews": crews, "seed": seed, "hl": a, "rx": r})
    return rows


def reactive_visits(city: City, forecast: Forecast, horizon_end_h: float, seed: int = 1) -> dict[str, float]:
    """Baseline: people call when it feels cold (<16C) after a human delay; crews work FIFO."""
    rng = random.Random(seed)
    calls: list[tuple[float, Building]] = []
    for b in city.buildings:
        if b.outage_start is None or not b.residents:
            continue
        can_call = any(r.has_working_comms for r in b.residents)
        if rng.random() > (0.85 if can_call else 0.10):
            continue
        cold = _true_cross(city, forecast, b, 16.0, horizon_end_h + 1)
        if cold is None:
            continue
        delay = rng.lognormvariate(math.log(2.0), 0.6) * (1.5 if any(r.age >= 65 for r in b.residents) else 1.0)
        if cold + delay <= horizon_end_h:
            calls.append((cold + delay, b))
    calls.sort(key=lambda c: c[0])
    free = {t.id: [t.lat, t.lon, 0.0] for t in city.teams}
    speed = {t.id: t.speed_kmh for t in city.teams}
    visits: dict[str, float] = {}
    while calls:
        tid = min(free, key=lambda k: free[k][2])
        lat, lon, t = free[tid]
        if t > horizon_end_h:
            break
        ct, b = calls.pop(0)
        arrive = max(t, ct) + haversine_km(lat, lon, b.lat, b.lon) / speed[tid]
        if arrive > horizon_end_h:
            free[tid][2] = horizon_end_h + 1
            continue
        visits[b.id] = arrive
        free[tid] = [b.lat, b.lon, arrive + VISIT_H]
    return visits


def run_comparison(n: int = 400, seed: int = 7, elapsed_h: float = 4.0, horizon_after_h: float = 24.0) -> dict:
    city = generate_city(n, seed)
    forecast = synthetic_storm(city.outage_start - timedelta(hours=2))
    now = city.outage_start + timedelta(hours=elapsed_h)
    horizon_end = elapsed_h + horizon_after_h

    ass = assess_all(city.buildings, now, forecast)
    plan = plan_dispatch(ass, city.teams, now, city.centers, ass)
    hl_visits = {bid: (t - city.outage_start).total_seconds() / 3600 for bid, t in plan.visit_times().items()}
    rx_visits = reactive_visits(city, forecast, horizon_end, seed)
    return {
        "city": {"buildings": n, "in_outage": sum(b.outage_start is not None for b in city.buildings), "crews": len(city.teams)},
        "hearthline": evaluate(city, forecast, hl_visits, horizon_end) | {"visits_made": len(hl_visits), "escalations": len(plan.escalations)},
        "reactive": evaluate(city, forecast, rx_visits, horizon_end) | {"visits_made": len(rx_visits)},
    }
