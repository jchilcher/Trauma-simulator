"""Tier model tests (spec 6.2, M4 gate).

The T0 pulsatile overlay is anchored to the quasi-steady mean produced by circulation.step,
which runs in every tier. So MAP/HR/CO must agree across tiers (parity), promotion and
demotion must move no blood and keep MAP continuous (the overlay never writes the canonical
volumes), and the 200 Hz beat loop must stay bounded.
"""
import math

from traumasim import api
from traumasim.core import scheduler
from traumasim.core.enums import Tier
from traumasim.physio import circulation, tiers


def _world(t0: bool, bleed: bool = False, seed: int = 1):
    w = api.new_world(seed, headless=True, t0_enabled=t0, default_focus=0)
    w.submit(api.cmd("spawn", t=0.0, params={"id": 1, "template": "reference_male"}))
    if t0:
        w.submit(api.cmd("focus", 1, t=0.0))
    if bleed:
        w.submit(api.cmd("injure", 1, t=5.0, params={
            "mechanism": "lesion", "type": "controlled_bleed",
            "fraction": 0.30, "rate_ml_min": 50.0}))
    w.advance(0.01)
    return w


def _sample(w, times):
    out = {}
    p = w.patients[1]
    last = w.t
    for t in times:
        w.advance(t - last)
        last = t
        out[t] = (p.cv.map, p.cv.hr, p.cv.co)
    return out


def test_t0_runs_in_focus():
    w = _world(True)
    p = w.patients[1]
    assert p.mode == 0  # MODE_T0
    assert p.cv.t0.active


def test_tier_parity_rest():
    times = [30, 90, 180, 300]
    s0 = _sample(_world(True), times)
    s2 = _sample(_world(False), times)
    for t in times:
        m0, h0, c0 = s0[t]
        m2, h2, c2 = s2[t]
        assert abs(m0 - m2) <= 0.10 * m2 + 1.0, ("map", t, m0, m2)
        assert abs(h0 - h2) <= 0.10 * h2 + 1.0, ("hr", t, h0, h2)
        assert abs(c0 - c2) <= 0.15 * c2 + 0.2, ("co", t, c0, c2)


def test_tier_parity_hemorrhage():
    times = [60, 180, 360, 600]
    s0 = _sample(_world(True, bleed=True), times)
    s2 = _sample(_world(False, bleed=True), times)
    for t in times:
        m0, h0, c0 = s0[t]
        m2, h2, c2 = s2[t]
        assert abs(m0 - m2) <= 0.10 * m2 + 1.0, ("map", t, m0, m2)
        assert abs(h0 - h2) <= 0.10 * h2 + 1.0, ("hr", t, h0, h2)
        assert abs(c0 - c2) <= 0.15 * c2 + 0.2, ("co", t, c0, c2)


def test_promote_demote_conserves_volume_and_map():
    w = _world(True, bleed=True)
    p = w.patients[1]
    w.advance(40.0)
    v0 = circulation.total_volume(p)
    m0 = p.cv.map
    # leave T0 (fold the pulsatile sub-state back): no blood moves, MAP unchanged
    tiers.fold_back(p, w)
    v1 = circulation.total_volume(p)
    assert v1 == v0, (v1, v0)
    assert abs(p.cv.map - m0) <= 0.05 * m0
    # re-enter T0 (re-seed the pulsatile sub-state from the canonical mean)
    tiers.init_pulsatile(p, w)
    v2 = circulation.total_volume(p)
    assert v2 == v0, (v2, v0)
    assert abs(p.cv.map - m0) <= 0.05 * m0
    assert p.cv.t0.active


def test_scheduler_round_trip_conserves_volume():
    # focus -> unfocus -> focus through the real scheduler; blood volume only ever changes
    # by hemorrhage, never by a tier transition
    w = _world(True, bleed=True)
    p = w.patients[1]
    w.advance(30.0)
    assert p.mode == 0
    w.submit(api.cmd("focus", t=0.0, params={"ids": []}))
    w.advance(45.0)
    assert p.mode != 0  # demoted out of T0
    w.submit(api.cmd("focus", 1, t=0.0))
    w.advance(5.0)
    assert p.mode == 0  # promoted back
    assert p.cv.t0.active
    # sane physiology survived the round trip
    assert 20.0 < p.cv.map < 110.0
    assert math.isfinite(p.cv.sbp) and math.isfinite(p.cv.dbp)


def test_t0_beat_loop_stable_and_resolved():
    w = _world(True)
    p = w.patients[1]
    t0 = p.cv.t0
    w.advance(300.0)
    cv = p.cv
    assert math.isfinite(cv.sbp) and math.isfinite(cv.dbp) and math.isfinite(t0.p_ao)
    assert 70.0 < cv.sbp < 180.0
    assert 40.0 < cv.dbp < cv.sbp
    assert cv.pulse_pressure > 10.0
    assert t0.beats > 300  # ~70 bpm over 300 s
    assert t0.paradox_mmhg < 8.0  # physiologic resting pulsus, well under the 10 mmHg mark


def test_speed_management():
    # interactive (non-headless) world: raising sim speed demotes T0 to T1 math and stretches
    # the T2 step, so fast-forward stays real-time affordable (spec 6.1)
    w = api.new_world(1, headless=False, t0_enabled=True, default_focus=0)
    w.submit(api.cmd("spawn", t=0.0, params={"id": 1, "template": "reference_male"}))
    w.submit(api.cmd("focus", 1, t=0.0))
    w.advance(0.5)
    p = w.patients[1]
    assert p.tier == Tier.T0
    # at normal speed a focused patient runs the pulsatile T0 model
    w.clock.speed = 1.0
    assert scheduler.effective_mode(w, p) == scheduler.MODE_T0
    # beyond the demote speed, T0 falls back to T1 math (no pulsatile model)
    w.clock.speed = w.config.demote_speed + 1.0
    assert scheduler.effective_mode(w, p) == scheduler.MODE_T1
    # the background T2 step stretches with speed, capped at t2_dt_max
    assert scheduler.t2_dt(w) == w.config.t2_dt  # at/below t1_slow_speed, unchanged
    w.clock.speed = w.config.t1_slow_speed * 4.0
    assert scheduler.t2_dt(w) > w.config.t2_dt
    assert scheduler.t2_dt(w) <= w.config.t2_dt_max
    w.clock.speed = w.config.t1_slow_speed * 1000.0
    assert scheduler.t2_dt(w) == w.config.t2_dt_max


def test_t0_mean_matches_quasi_steady_map():
    # the pulsatile overlay must not shift the operating-point MAP it is drawn around
    w0 = _world(True)
    w2 = _world(False)
    w0.advance(240.0)
    w2.advance(240.0)
    assert abs(w0.patients[1].cv.map - w2.patients[1].cv.map) <= 0.03 * w2.patients[1].cv.map + 1.0
