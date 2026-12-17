"""Micro-benchmark (spec 15.5): microseconds per patient-step by tier and subsystem (L3).

Subsystem times come from wrapping the physiology entry points for the duration of the
run; the wrappers add a little overhead, so the per-step totals are measured in a
separate, unwrapped pass.
"""
from __future__ import annotations

import time

from traumasim import api
from traumasim.physio import step as physio_step

SUBSYSTEMS = (
    ("interventions", "iv_engine", ("progress", "apply_persistent")),
    ("hemorrhage", "hemorrhage", ("prepare", "finish", "pericardial_drain", "update_pericardium")),
    ("fluids", "fluids", ("run_infusions", "step")),
    ("blood", "blood", ("clear_citrate", "ionized_calcium", "derive", "remove_whole")),
    ("circulation", "circulation", ("update_autoregulation", "step")),
    ("respiration", "resp", ("step",)),
    ("gas", "gas", ("step",)),
    ("metabolism", "metabolic", ("step",)),
    ("rhythm", "rhythm", ("step",)),
    ("neuro", "neuro", ("step",)),
    ("autonomic", "autonomic", ("step",)),
    ("coagulation", "coag", ("step",)),
    ("events", "events", ("step",)),
)


def _world(n: int, focus: bool):
    w = api.new_world(1, headless=True, t0_enabled=False, default_focus=0, max_focus=n)
    for i in range(1, n + 1):
        w.submit(api.cmd("spawn", params={"template": "adult", "id": i}))
        if focus:
            w.submit(api.cmd("focus", i))
    w.advance(0.01)
    # a third of the patients are bleeding so every subsystem has work to do
    for i in range(1, n + 1, 3):
        w.submit(api.cmd("injure", i, params={"mechanism": "lesion", "type": "controlled_bleed",
                                              "fraction": 0.3, "rate_ml_min": 40}))
    # commands keep a patient in T1 for 30 s; settle before timing
    w.advance(35.0)
    return w


def _wrap(mod, name: str, acc: dict, key: str):
    f = getattr(mod, name)

    def timed(*a, **k):
        t0 = time.perf_counter()
        r = f(*a, **k)
        acc[key] += time.perf_counter() - t0
        return r
    setattr(mod, name, timed)
    return f


def measure(n: int, seconds: float, tier: str, by_subsystem: bool) -> dict:
    w = _world(n, tier == "T1")
    acc = {k: 0.0 for k, _m, _f in SUBSYSTEMS}
    calls = [0]
    inner = physio_step.step_patient

    def counted(*a, **k):
        calls[0] += 1
        return inner(*a, **k)
    saved = [(physio_step, "step_patient", inner)]
    physio_step.step_patient = counted
    if by_subsystem:
        for key, modname, fns in SUBSYSTEMS:
            mod = getattr(physio_step, modname)
            for fn in fns:
                saved.append((mod, fn, _wrap(mod, fn, acc, key)))
    try:
        t0 = time.perf_counter()
        w.advance(seconds)
        wall = time.perf_counter() - t0
    finally:
        for mod, fn, f in reversed(saved):
            setattr(mod, fn, f)
    steps = calls[0]
    out = {"tier": tier, "patients": n, "sim_s": seconds, "wall_s": wall,
           "us_per_patient_step": wall / steps * 1e6 if steps else 0.0,
           "realtime_x": seconds / wall if wall > 0.0 else 0.0}
    if by_subsystem:
        out["subsystems_us"] = {k: acc[k] / steps * 1e6 for k in acc}
    return out


def run_bench(patients: int = 50, seconds: float = 60.0) -> int:
    print("TraumaSim bench: %d patients, %.0f s simulated per tier" % (patients, seconds))
    for tier in ("T2", "T1"):
        n = patients if tier == "T2" else min(patients, 4)
        r = measure(n, seconds, tier, False)
        print("%s  %3d patients  %8.1f us/patient-step  %7.1fx real time" % (
            tier, n, r["us_per_patient_step"], r["realtime_x"]))
        s = measure(n, seconds, tier, True)["subsystems_us"]
        for k in sorted(s, key=lambda x: -s[x]):
            print("      %-14s %8.1f us" % (k, s[k]))
    return 0
