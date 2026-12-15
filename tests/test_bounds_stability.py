"""Bounds (no NaN/inf, volumes >= 0, saturations 0..1, valid GCS) and T2 stability for
dt in {0.1, 0.5, 1, 2, 5} s (spec 16.1)."""
import dataclasses
import math

import pytest

from traumasim.api import new_world, cmd


def _floats(obj, path: str, out: list, depth: int = 0) -> None:
    if depth > 6:
        return
    if isinstance(obj, bool):
        return
    if isinstance(obj, float):
        out.append((path, obj))
        return
    if isinstance(obj, (list, tuple)):
        for i, x in enumerate(obj):
            _floats(x, "%s[%d]" % (path, i), out, depth + 1)
        return
    if isinstance(obj, dict):
        for k, x in obj.items():
            _floats(x, "%s[%s]" % (path, k), out, depth + 1)
        return
    if dataclasses.is_dataclass(obj):
        for f in dataclasses.fields(obj):
            _floats(getattr(obj, f.name), path + "." + f.name, out, depth + 1)


def check_bounds(p) -> list[str]:
    bad = []
    vals: list = []
    _floats(p, "p", vals)
    for path, v in vals:
        if not math.isfinite(v):
            bad.append("%s = %r" % (path, v))
    for k, v in enumerate(p.cv.vol):
        if v < 0.0:
            bad.append("cv.vol[%d] = %g" % (k, v))
    r = p.resp
    for name in ("sao2", "spo2"):
        x = getattr(r, name)
        if x < 0.0 or x > 1.0:
            bad.append("resp.%s = %g" % (name, x))
    if p.metabolic.svo2 < 0.0 or p.metabolic.svo2 > 1.0:
        bad.append("svo2 = %g" % p.metabolic.svo2)
    for i, x in enumerate(p.metabolic.region_o2):
        if x < 0.0 or x > 1.0:
            bad.append("region_o2[%d] = %g" % (i, x))
    n = p.neuro
    if not (1 <= n.gcs_e <= 4 and 1 <= n.gcs_v <= 5 and 1 <= n.gcs_m <= 6):
        bad.append("gcs %d/%d/%d" % (n.gcs_e, n.gcs_v, n.gcs_m))
    for name in ("lactate", "hb", "ica", "k", "glucose"):
        if getattr(p.blood, name) < 0.0:
            bad.append("blood.%s < 0" % name)
    return bad


def _hemorrhage_world(data, dt: float, seed: int = 3):
    w = new_world(seed, data=data, headless=True, headless_t2_dt=dt, t0_enabled=False, default_focus=0)
    w.submit(cmd("spawn", params={"template": "reference_male", "id": 1}))
    w.submit(cmd("spawn", params={"template": "reference_male", "id": 2}))
    w.submit(cmd("injure", 2, t=60.0, params={"mechanism": "lesion", "type": "controlled_bleed",
                                              "fraction": 0.35, "rate_ml_min": 60}))
    return w


def test_bounds_through_injury_and_death(data):
    w = new_world(21, data=data, headless=True, t0_enabled=False, default_focus=0)
    for i in range(1, 4):
        w.submit(cmd("spawn", params={"template": "adult", "id": i}))
    w.submit(cmd("injure", 1, t=5.0, params={"mechanism": "gsw", "projectile": "762x39", "at": "chest_L",
                                             "range_m": 30}))
    w.submit(cmd("injure", 2, t=5.0, params={"mechanism": "gsw", "projectile": "556", "at": "groin_R",
                                             "range_m": 30}))
    w.submit(cmd("injure", 3, t=5.0, params={"mechanism": "gsw", "projectile": "9mm", "at": "abdomen",
                                             "range_m": 5}))
    for _k in range(40):
        w.advance(45.0)
        for pid in (1, 2, 3):
            bad = check_bounds(w.patients[pid])
            assert not bad, (pid, w.t, bad[:5])


@pytest.mark.parametrize("dt", [0.1, 0.5, 1.0, 2.0, 5.0])
def test_t2_stable_across_dt(data, dt):
    w = _hemorrhage_world(data, dt)
    w.advance(0.01)
    hist = []
    for _k in range(40):
        w.advance(60.0)
        for pid in (1, 2):
            p = w.patients[pid]
            bad = check_bounds(p)
            assert not bad, (dt, pid, w.t, bad[:5])
        hist.append(w.patients[1].cv.map)
    rest = w.patients[1]
    # the resting patient stays at rest; no oscillation or drift
    assert 85.0 < rest.cv.map < 102.0
    assert max(hist[5:]) - min(hist[5:]) < 2.0
    # the bled patient ends in a compensated class III state
    bled = w.patients[2]
    assert bled.status == 0
    assert 95.0 < bled.cv.hr < 170.0
    assert 60.0 < bled.cv.sbp < 110.0


def test_t2_dt_agreement(data):
    """Coarse steps track the fine-step solution."""
    ref = None
    for dt in (0.1, 1.0, 5.0):
        w = _hemorrhage_world(data, dt)
        w.advance(2400.0)
        p = w.patients[2]
        v = (p.cv.map, p.cv.hr, p.cv.co, p.blood.lactate)
        if ref is None:
            ref = v
            continue
        assert abs(v[0] - ref[0]) / ref[0] < 0.06, (dt, v, ref)
        assert abs(v[1] - ref[1]) / ref[1] < 0.08, (dt, v, ref)
        assert abs(v[2] - ref[2]) / ref[2] < 0.08, (dt, v, ref)
        assert abs(v[3] - ref[3]) < 0.4, (dt, v, ref)
