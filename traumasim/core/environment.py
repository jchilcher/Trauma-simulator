from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Environment:
    ambient_c: float = 20.0
    humidity: float = 0.5
    wind_mps: float = 0.5
    precipitation: float = 0.0
    immersion: int = 0
    water_c: float = 15.0
    ground_type: int = 0
    ground_c: float = 15.0
    altitude_m: float = 0.0
    light_lux: float = 500.0
    enclosed: bool = False
    radiant_c: float = 20.0
