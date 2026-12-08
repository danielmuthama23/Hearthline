"""Forecast source: Open-Meteo (free, no key) with an offline synthetic-storm fallback."""
from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from .models import Forecast


def fetch_open_meteo(lat: float, lon: float, hours: int = 96, timeout: float = 8.0) -> Forecast:
    q = urllib.parse.urlencode(
        {
            "latitude": lat, "longitude": lon,
            "hourly": "temperature_2m,wind_speed_10m",
            "wind_speed_unit": "ms", "forecast_days": max(1, math.ceil(hours / 24)),
            "timezone": "UTC",
        }
    )
    with urllib.request.urlopen(f"https://api.open-meteo.com/v1/forecast?{q}", timeout=timeout) as r:
        d = json.load(r)["hourly"]
    start = datetime.fromisoformat(d["time"][0])
    return Forecast(start, [float(x) for x in d["temperature_2m"]], [float(x) for x in d["wind_speed_10m"]])


def synthetic_storm(start: datetime, hours: int = 120, base_c: float = -3.0, low_c: float = -13.0) -> Forecast:
    """A cold-snap profile: temperature falls to `low_c` around hour 30, wind peaks early."""
    temps, winds = [], []
    for h in range(hours):
        dip = (base_c - low_c) * math.exp(-((h - 30) ** 2) / (2 * 14**2))
        diurnal = 2.0 * math.sin(2 * math.pi * (h - 9) / 24)
        temps.append(base_c - dip + diurnal)
        winds.append(max(1.0, 3.0 + 4.0 * math.exp(-((h - 12) ** 2) / (2 * 10**2))))
    return Forecast(start, temps, winds)


def get_forecast(lat: float, lon: float, start: datetime, live: bool = False) -> Forecast:
    if live:
        try:
            return fetch_open_meteo(lat, lon)
        except Exception:
            pass
    return synthetic_storm(start)
