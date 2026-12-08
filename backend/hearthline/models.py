"""Data model: buildings, residents, forecasts.

Privacy note: a Resident carries only the *flags* needed to estimate risk
(no names, no health records). See privacy.py for role-based redaction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

# Thermal archetypes. u = effective heat-loss coefficient per m2 of floor area
# (W/m2K, includes infiltration); c = effective thermal mass (J/m2K).
# Time constant tau = c/u: leaky_flat ~11h, old_masonry ~43h, mobile_home ~4h.
# These are *priors*; calibration.py refines them per building from field reports.
ARCHETYPES: dict[str, dict[str, float]] = {
    "mobile_home": {"u": 3.0, "c": 40_000},
    "leaky_flat": {"u": 2.4, "c": 100_000},
    "timber_house": {"u": 1.8, "c": 90_000},
    "old_masonry": {"u": 1.6, "c": 250_000},
    "modern_insulated": {"u": 0.7, "c": 200_000},
}

INTERNAL_GAIN_PER_PERSON_W = 90.0


@dataclass(frozen=True)
class Resident:
    age: int
    mobility_limited: bool = False
    medical_device_needs_power: bool = False
    lives_alone: bool = False
    has_working_comms: bool = True
    has_backup_heat: bool = False


@dataclass
class Building:
    id: str
    lat: float
    lon: float
    floor_area_m2: float
    archetype: str
    residents: list[Resident] = field(default_factory=list)
    outage_start: datetime | None = None  # None = heating/power still on

    @property
    def ua_w_per_k(self) -> float:
        return self.floor_area_m2 * ARCHETYPES[self.archetype]["u"]

    @property
    def thermal_mass_j_per_k(self) -> float:
        return self.floor_area_m2 * ARCHETYPES[self.archetype]["c"]

    @property
    def internal_gain_w(self) -> float:
        return INTERNAL_GAIN_PER_PERSON_W * len(self.residents)

    @property
    def tau_hours(self) -> float:
        return self.thermal_mass_j_per_k / self.ua_w_per_k / 3600.0


@dataclass
class Forecast:
    """Hourly outdoor temperature (C) and wind (m/s) starting at `start`."""

    start: datetime
    temps_c: list[float]
    winds_ms: list[float]

    @staticmethod
    def _interp(series: list[float], h: float) -> float:
        if h <= 0:
            return series[0]
        i = int(h)
        if i >= len(series) - 1:
            return series[-1]
        f = h - i
        return series[i] * (1 - f) + series[i + 1] * f

    def at(self, t: datetime) -> tuple[float, float]:
        h = (t - self.start).total_seconds() / 3600.0
        return self._interp(self.temps_c, h), self._interp(self.winds_ms, h)


@dataclass
class Team:
    id: str
    lat: float
    lon: float
    speed_kmh: float = 30.0  # storm-degraded road speed


@dataclass
class WarmingCenter:
    id: str
    lat: float
    lon: float
    capacity: int = 150


def hours_between(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600.0


def add_hours(t: datetime, h: float) -> datetime:
    return t + timedelta(hours=h)
