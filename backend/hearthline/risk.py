"""Risk engine: from a thermal curve to 'who needs help next'.

Three ideas make this different from an incident map:
  1. Safe-response window  - hours until indoor temp crosses the *most sensitive
     resident's* threshold, using a PESSIMISTIC building (uncertainty-aware).
  2. Silence index         - probability the household will NOT be able to ask for help
     (no working phone, mobility limits, lives alone). Silent + vulnerable = first.
  3. Priority              - vulnerability x (0.5 + silence) / remaining window.
Thresholds are configurable planning parameters, not medical advice.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .calibration import SETPOINT_C, Calibration
from .models import Building, Forecast, Resident, hours_between
from .thermal import cool, temp_at, time_to_threshold

BACKUP_HEAT_W = 1500.0
CRITICAL_LT_H, URGENT_LT_H, WATCH_LT_H = 3.0, 8.0, 24.0


def resident_threshold_c(r: Resident) -> float:
    t = 10.0
    if r.age >= 65:
        t = 13.0
    if r.age <= 2:
        t = 15.0
    if r.medical_device_needs_power:
        t += 1.0
    return t


def building_threshold_c(b: Building) -> float:
    return max((resident_threshold_c(r) for r in b.residents), default=10.0)


def vulnerability_weight(b: Building) -> float:
    w = 1.0
    for r in b.residents:
        if r.age >= 75:
            w += 0.7
        elif r.age >= 65:
            w += 0.4
        if r.age <= 2:
            w += 0.9
        if r.medical_device_needs_power:
            w += 0.8
        if r.mobility_limited:
            w += 0.5
    return min(w, 6.0)


def silence_index(b: Building) -> float:
    """P(household cannot/will not call for help). Computed per resident, then the
    household is 'silent' only if nobody in it can call."""
    if not b.residents:
        return 0.0
    p_all_silent = 1.0
    for r in b.residents:
        p = 0.2
        if not r.has_working_comms:
            p += 0.55
        if r.mobility_limited:
            p += 0.1
        if r.lives_alone:
            p += 0.1
        p_all_silent *= min(p, 0.97)
    return p_all_silent


@dataclass
class Assessment:
    building_id: str
    lat: float
    lon: float
    tier: str
    temp_now_c: float
    threshold_c: float
    remaining_median_h: float | None
    remaining_pessimistic_h: float | None
    weight: float
    silence: float
    priority: float
    residents: int
    reasons: list[str] = field(default_factory=list)
    action: str = ""


def tier_for(rem_pess: float | None, breached: bool) -> str:
    if breached:
        return "BREACHED"
    if rem_pess is None:
        return "STABLE"
    if rem_pess < CRITICAL_LT_H:
        return "CRITICAL"
    if rem_pess < URGENT_LT_H:
        return "URGENT"
    if rem_pess < WATCH_LT_H:
        return "WATCH"
    return "STABLE"


ACTIONS = {
    "BREACHED": "Dispatch in-person welfare check NOW; bring blankets and transport to warming center.",
    "CRITICAL": "Dispatch in-person welfare check next; pre-alert warming-center transport.",
    "URGENT": "Schedule check within the window; send SMS/voice check and alert a neighbor contact.",
    "WATCH": "Automated SMS/voice check-in; keep on the rolling list.",
    "STABLE": "Monitor.",
}


def assess_building(
    b: Building,
    now: datetime,
    forecast: Forecast,
    calib: Calibration | None = None,
    power_restore_at: datetime | None = None,
) -> Assessment | None:
    if b.outage_start is None or not b.residents or b.outage_start > now:
        return None
    elapsed = hours_between(b.outage_start, now)
    thr = building_threshold_c(b)
    scale, pessimism = (calib or Calibration()).scale_for(b.id)
    extra = BACKUP_HEAT_W if any(r.has_backup_heat for r in b.residents) else 0.0
    horizon = elapsed + 72.0

    med = cool(b, SETPOINT_C, b.outage_start, forecast, horizon, scale, extra)
    pes = cool(b, SETPOINT_C, b.outage_start, forecast, horizon, scale * pessimism, extra)

    t_med_abs = time_to_threshold(med, thr)
    t_pes_abs = time_to_threshold(pes, thr)
    rem_med = None if t_med_abs is None else t_med_abs - elapsed
    rem_pes = None if t_pes_abs is None else t_pes_abs - elapsed
    breached = rem_pes is not None and rem_pes <= 0

    tier = tier_for(rem_pes, breached)
    w, s = vulnerability_weight(b), silence_index(b)
    denom = max(rem_pes if rem_pes is not None else 48.0, 0.5)
    priority = w * (0.5 + s) / denom

    reasons = []
    if rem_pes is not None:
        reasons.append(f"pessimistic safe window {max(rem_pes, 0):.1f}h (median {max(rem_med or 0, 0):.1f}h)")
    reasons.append(f"building time-constant {b.tau_hours:.0f}h ({b.archetype})")
    for r in b.residents:
        if r.age >= 75:
            reasons.append("resident aged 75+")
            break
    if any(r.medical_device_needs_power for r in b.residents):
        reasons.append("powered medical device")
    if s > 0.6:
        reasons.append(f"silence index {s:.2f}: unlikely to call for help")
    if b.residents and all(r.lives_alone for r in b.residents):
        reasons.append("lives alone")

    return Assessment(
        building_id=b.id, lat=b.lat, lon=b.lon, tier=tier,
        temp_now_c=round(temp_at(pes, elapsed), 1), threshold_c=thr,
        remaining_median_h=None if rem_med is None else round(rem_med, 2),
        remaining_pessimistic_h=None if rem_pes is None else round(rem_pes, 2),
        weight=round(w, 2), silence=round(s, 2), priority=round(priority, 3),
        residents=len(b.residents), reasons=reasons, action=ACTIONS[tier],
    )


def assess_all(
    buildings: list[Building], now: datetime, forecast: Forecast, calib: Calibration | None = None
) -> list[Assessment]:
    out = [a for b in buildings if (a := assess_building(b, now, forecast, calib))]
    out.sort(key=lambda a: a.priority, reverse=True)
    return out


def tier_counts(assessments: list[Assessment]) -> dict[str, int]:
    counts = {"BREACHED": 0, "CRITICAL": 0, "URGENT": 0, "WATCH": 0, "STABLE": 0}
    for a in assessments:
        counts[a.tier] += 1
    return counts
