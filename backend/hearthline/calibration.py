"""Closed-loop calibration: every welfare check makes the model smarter.

A responder reports an indoor reading (Slack modal, or a GitHub issue comment
like `/temp 13.5`). We refit that building's heat-loss scale by grid search and
shrink its uncertainty, so the *next* outage's predictions are tighter.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .models import Building, Forecast
from .thermal import cool, temp_at

DEFAULT_PESSIMISM = 1.25  # prior: assume building may leak 25% more than archetype says
OBSERVED_PESSIMISM = 1.08  # after a real reading we trust the model more
SETPOINT_C = 20.0

_TEMP_RE = re.compile(r"/temp\s+(-?\d+(?:\.\d+)?)", re.IGNORECASE)


@dataclass
class Observation:
    building_id: str
    at: datetime
    temp_c: float


@dataclass
class Calibration:
    scales: dict[str, float] = field(default_factory=dict)
    n_obs: dict[str, int] = field(default_factory=dict)

    def scale_for(self, building_id: str) -> tuple[float, float]:
        """(central ua_scale, pessimism multiplier)."""
        if building_id in self.scales:
            return self.scales[building_id], OBSERVED_PESSIMISM
        return 1.0, DEFAULT_PESSIMISM

    def update(self, b: Building, forecast: Forecast, obs: list[Observation]) -> float:
        """Grid-search the UA scale that best explains the readings. Returns new scale."""
        if not obs or b.outage_start is None:
            return self.scales.get(b.id, 1.0)
        horizon = max((o.at - b.outage_start).total_seconds() / 3600.0 for o in obs) + 1
        best_s, best_err = 1.0, float("inf")
        s = 0.4
        while s <= 2.5001:
            traj = cool(b, SETPOINT_C, b.outage_start, forecast, horizon, ua_scale=s)
            err = sum(
                (temp_at(traj, (o.at - b.outage_start).total_seconds() / 3600.0) - o.temp_c) ** 2
                for o in obs
            )
            if err < best_err:
                best_s, best_err = s, err
            s += 0.05
        self.scales[b.id] = round(best_s, 3)
        self.n_obs[b.id] = self.n_obs.get(b.id, 0) + len(obs)
        return self.scales[b.id]

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps({"scales": self.scales, "n_obs": self.n_obs}, indent=2))

    @classmethod
    def load(cls, path: str | Path) -> "Calibration":
        p = Path(path)
        if not p.exists():
            return cls()
        d = json.loads(p.read_text())
        return cls(d.get("scales", {}), d.get("n_obs", {}))


def parse_temp_comment(body: str) -> float | None:
    """Extract `/temp 13.5` from a GitHub/Slack comment."""
    m = _TEMP_RE.search(body or "")
    return float(m.group(1)) if m else None
