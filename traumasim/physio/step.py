"""Per-patient update in the order of spec 6.3."""
from __future__ import annotations


def step_patient(p, w, mode: int, dt_fast: float, do_resp: bool, dt_resp: float,
                 do_slow: bool, dt_slow: float, do_thermal: bool, dt_thermal: float) -> None:
    p.last_step_t = w.t
