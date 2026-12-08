"""Lumped-capacitance (1R1C) thermal model with exact exponential stepping.

dT/dt = (T_out - T_in)/(R*C) + Q/C   with R = 1/UA, wind raising UA via infiltration.
Within each step T_out, wind and Q are held constant, so the update is the
closed-form solution: T <- T_eq + (T - T_eq) * exp(-dt/tau). It is unconditionally
stable and matches the analytic curve when the weather is constant (see tests).
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from .models import Building, Forecast

WIND_K = 0.04  # +4% heat loss per m/s of wind (infiltration)


def cool(
    b: Building,
    t0_temp: float,
    start: datetime,
    forecast: Forecast,
    horizon_h: float,
    ua_scale: float = 1.0,
    extra_heat_w: float = 0.0,
    dt_h: float = 0.25,
) -> list[tuple[float, float]]:
    """Return [(hours_since_start, indoor_temp_c)] with heating OFF."""
    ua0 = b.ua_w_per_k * ua_scale
    gain = b.internal_gain_w + extra_heat_w
    temp = t0_temp
    traj = [(0.0, temp)]
    steps = max(1, int(round(horizon_h / dt_h)))
    for i in range(steps):
        mid = start + timedelta(hours=(i + 0.5) * dt_h)
        out, wind = forecast.at(mid)
        ua = ua0 * (1.0 + WIND_K * wind)
        tau_h = b.thermal_mass_j_per_k / ua / 3600.0
        t_eq = out + gain / ua
        temp = t_eq + (temp - t_eq) * math.exp(-dt_h / tau_h)
        traj.append(((i + 1) * dt_h, temp))
    return traj


def time_to_threshold(traj: list[tuple[float, float]], threshold: float) -> float | None:
    """Hours (since traj start) until temp <= threshold, linearly interpolated. None if never."""
    if traj[0][1] <= threshold:
        return 0.0
    for (h0, t0), (h1, t1) in zip(traj, traj[1:]):
        if t1 <= threshold:
            frac = (t0 - threshold) / (t0 - t1) if t0 != t1 else 0.0
            return h0 + frac * (h1 - h0)
    return None


def temp_at(traj: list[tuple[float, float]], h: float) -> float:
    if h <= traj[0][0]:
        return traj[0][1]
    for (h0, t0), (h1, t1) in zip(traj, traj[1:]):
        if h <= h1:
            f = (h - h0) / (h1 - h0)
            return t0 + f * (t1 - t0)
    return traj[-1][1]
