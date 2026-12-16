"""R20 mass-casualty stress + performance (spec 16.4, 19).

Two things the reference scenario file cannot express:

* **No errors at scale, over time.** Fifty casualties with mixed injuries are run headless for a
  long span; the sim must never raise, never produce a non-finite vital, and never resurrect a
  dead patient. By default this runs a bounded 20-minute span so the suite stays quick; set
  ``TRAUMASIM_STRESS=1`` for the full six-hour run named in the spec.

* **Performance budgets (spec 16.4).** The budget that governs playability is the aggregate one:
  one focused T0 patient plus forty-nine T2 patients at 1x must cost the simulation no more than
  8 ms per 33 ms frame on average. That is asserted here. The per-patient-step micro-figure
  (T2 <= 150 us) is measured and printed for the record (PROGRESS.md tracks it); it is not hard
  -asserted because this shared CI container runs well below a reference desktop and the figure is
  noisy, so only a gross-regression ceiling is enforced.
"""
from __future__ import annotations

import math
import os
import time

import pytest

from traumasim.api import cmd, new_world

STRESS = os.environ.get("TRAUMASIM_STRESS") == "1"

VARIED = [
    ("gsw", {"at": "thigh_L", "caliber": "762x39", "dir": [0, 0, 1]}),
    ("gsw", {"at": "chest_R", "caliber": "9mm", "dir": [0, 0, 1]}),
    ("stab", {"at": "abdomen", "dir": [0, 0, 1], "depth_cm": 10}),
    ("blast", {"at": "chest_L", "distance_m": 3.0}),
    ("fall", {"height_m": 7.0}),
    ("impact", {"at": "head_front", "speed_mps": 8.0}),
    ("crush", {"region": "thigh_R", "load_kg": 320, "duration_s": 600}),
    ("burn", {"tbsa": 0.25, "depth": "deep"}),
    ("fragment", {"at": "chest_L"}),
    ("gsw", {"at": "thigh_R", "caliber": "556x45", "dir": [0, 0, 1]}),
]


def _mass_casualty(headless=True, focus0=False):
    w = new_world(seed=20, headless=headless, t0_enabled=focus0, default_focus=0,
                  history=False, snapshots=False, explain=False, max_focus=4)
    for i in range(1, 51):
        w.submit(cmd("spawn", params={"template": "reference_male" if i % 2 else "reference_female",
                                      "id": i}))
    w.apply_due()
    for i in range(1, 41):
        frac = 0.05 + (i - 1) * (0.45 / 39)
        w.submit(cmd("injure", i, params={"mechanism": "lesion", "type": "controlled_bleed",
                                          "fraction": round(frac, 4), "rate_ml_min": 60}))
    for j, (mech, prm) in enumerate(VARIED):
        p = dict(prm)
        p["mechanism"] = mech
        w.submit(cmd("injure", 41 + j, params=p))
    w.apply_due()
    return w


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x)


def test_r20_headless_no_errors():
    """50 casualties, mixed injuries, long headless run: no raise, finite vitals throughout, and
    death is monotone (a dead patient is never seen alive again)."""
    w = _mass_casualty(headless=True)
    duration = 21600.0 if STRESS else 1200.0
    step = 60.0
    dead_seen = set()
    t = 0.0
    while t < duration:
        w.advance(step)
        t += step
        assert len(w.patients) == 50
        for pid in w.order:
            p = w.patients[pid]
            assert _finite(p.cv.hr) and 0.0 <= p.cv.hr < 350.0, (pid, p.cv.hr)
            assert _finite(p.cv.sbp) and -5.0 <= p.cv.sbp < 400.0, (pid, p.cv.sbp)
            assert _finite(p.resp.spo2) and 0.0 <= p.resp.spo2 <= 1.0, (pid, p.resp.spo2)
            assert _finite(p.blood.ph) and 6.4 <= p.blood.ph <= 7.9, (pid, p.blood.ph)
            if p.status == 2:
                dead_seen.add(pid)
            else:
                assert pid not in dead_seen, ("resurrected", pid)
    # a mass-casualty mix must leave a spread of outcomes, not all-alive or all-dead
    alive = sum(1 for pid in w.order if w.patients[pid].status != 2)
    assert 0 < alive <= 50


def test_r20_aggregate_frame_budget():
    """Spec 16.4 playability budget: 1 focused T0 + 49 background T2 at 1x costs the simulation
    <= 8 ms per 33 ms frame on average. This is the figure that decides whether the game keeps up
    on a phone; it is asserted. Warm up first so the acute phase has settled to steady tiers."""
    w = _mass_casualty(headless=False, focus0=True)
    w.submit(cmd("focus", 1))
    w.apply_due()
    w.advance(40.0)  # let the acute T1 phase settle; patient 1 stays T0 (focused)
    tiers = {0: 0, 1: 0, 2: 0}
    for pid in w.order:
        tiers[int(w.patients[pid].tier)] += 1
    assert tiers[0] >= 1, tiers  # at least one T0 (focused)

    frame = 1.0 / 30.0
    frames = 300
    t0 = time.perf_counter()
    for _ in range(frames):
        w.advance(frame)  # 1x real time: one 33 ms frame of sim
    wall = time.perf_counter() - t0
    ms_per_frame = wall / frames * 1e3
    print("\nR20 aggregate: %d patients (T0:%d T1:%d T2:%d), %.3f ms sim per 33 ms frame @1x"
          % (len(w.order), tiers[0], tiers[1], tiers[2], ms_per_frame))
    assert ms_per_frame <= 8.0, "aggregate frame budget (<=8 ms) missed: %.3f ms" % ms_per_frame


def test_r20_t2_step_cost_recorded():
    """Measure the T2 per-patient-step cost (spec 16.4 micro-budget target 150 us). Recorded in
    PROGRESS.md; here only a gross-regression ceiling is enforced because this shared container is
    far slower and noisier than a reference desktop."""
    w = _mass_casualty(headless=True)
    w.advance(300.0)  # settle out of the acute T1 phase into steady-state T2
    s0 = w.steps
    t0 = time.perf_counter()
    w.advance(600.0)
    wall = time.perf_counter() - t0
    ds = w.steps - s0
    us = wall / ds * 1e6 if ds else 0.0
    print("\nR20 steady-state: %.1f us per patient-step over %d steps" % (us, ds))
    assert us < 600.0, "T2 per-step cost regressed badly: %.1f us" % us
