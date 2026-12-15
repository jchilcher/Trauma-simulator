"""Fixed-step clock. Sim time is derived from an integer tick count (no drift)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Clock:
    tick: int = 0
    master_dt: float = 0.01
    speed: float = 1.0
    paused: bool = False
    effective_speed: float = 1.0

    @property
    def t(self) -> float:
        return self.tick * self.master_dt

    def ticks_for(self, dt: float) -> int:
        n = int(dt / self.master_dt + 0.5)
        return n if n > 0 else 0
