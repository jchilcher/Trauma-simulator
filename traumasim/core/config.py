from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Config:
    master_dt: float = 0.01
    t2_dt: float = 0.5
    t2_dt_max: float = 5.0
    t2_thermal_dt: float = 5.0
    t1_fast_dt: float = 0.1
    slow_dt: float = 1.0
    t0_cv_substeps: int = 2
    t0_resp_ticks: int = 2
    max_focus: int = 4
    default_focus: int = 1
    t0_enabled: bool = True
    headless: bool = False
    headless_t2_dt: float = 0.5
    explain: bool = True
    history: bool = True
    history_all: bool = False
    snapshot_interval_s: float = 60.0
    snapshots: bool = True
    promote_hysteresis_s: float = 2.0
    temp_unit: str = "C"
    demote_speed: float = 4.0
    t1_slow_speed: float = 10.0
