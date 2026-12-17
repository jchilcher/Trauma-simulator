"""Blood-volume accounting is exact (spec 16.1): in body + all losses - all infusions
- transcapillary refill + urine stays equal to the starting volume to 1e-6 mL."""
import pytest

from traumasim.api import new_world, cmd


def ledger(p) -> float:
    b = p.blood
    s = 0.0
    for v in p.cv.vol:
        s += v
    return s + b.lost_external_ml + b.lost_internal_ml + b.urine_ml - b.infused_ml - b.refill_ml


def _world(data, focus: bool):
    w = new_world(7, data=data, headless=True, t0_enabled=False, default_focus=1 if focus else 0)
    w.submit(cmd("spawn", params={"template": "reference_male", "id": 1}))
    w.advance(0.01)
    return w


def _injure_and_treat(w):
    w.submit(cmd("treat", 1, params={"action": "iv_access", "target": "arm_R", "force_success": 1}))
    w.submit(cmd("injure", 1, t=20.0, params={"mechanism": "gsw", "projectile": "556",
                                              "at": "thigh_medial_L", "range_m": 20}))
    w.submit(cmd("injure", 1, t=30.0, params={"mechanism": "lesion", "type": "hemothorax", "side": "R",
                                              "g": 0.01}))
    w.submit(cmd("injure", 1, t=40.0, params={"mechanism": "lesion", "type": "organ", "organ": "spleen",
                                              "grade": 3}))
    w.submit(cmd("treat", 1, t=150.0, params={"action": "tourniquet", "target": "leg_L", "force_success": 1}))
    w.submit(cmd("treat", 1, t=200.0, params={"action": "infuse", "fluid": "lr", "mode": "pressure",
                                              "volume_ml": 1000, "force_success": 1}))
    w.submit(cmd("treat", 1, t=210.0, params={"action": "infuse", "fluid": "hts3", "mode": "gravity",
                                              "volume_ml": 250, "force_success": 1}))
    w.submit(cmd("treat", 1, t=400.0, params={"action": "infuse", "fluid": "whole_blood", "mode": "pressure",
                                              "volume_ml": 500, "force_success": 1}))
    w.submit(cmd("treat", 1, t=1200.0, params={"action": "infuse", "fluid": "mannitol", "mode": "gravity",
                                               "volume_ml": 250, "force_success": 1}))


@pytest.mark.parametrize("focus", [False, True])
def test_volume_ledger_exact(data, focus):
    w = _world(data, focus)
    p = w.patients[1]
    v0 = ledger(p)
    _injure_and_treat(w)
    worst = 0.0
    for _k in range(120):
        w.advance(15.0)
        d = abs(ledger(p) - v0)
        if d > worst:
            worst = d
    b = p.blood
    assert b.lost_external_ml > 100.0
    assert b.lost_internal_ml > 50.0
    assert b.infused_ml > 1500.0
    assert b.urine_ml > 0.0
    assert worst < 1e-6


def test_volume_ledger_controlled_bleed(data):
    w = _world(data, False)
    p = w.patients[1]
    v0 = ledger(p)
    w.submit(cmd("injure", 1, params={"mechanism": "lesion", "type": "controlled_bleed",
                                      "fraction": 0.3, "rate_ml_min": 80}))
    w.advance(1800.0)
    assert abs(p.blood.lost_external_ml - 0.3 * p.blood.initial_ml) < 1e-6
    assert abs(ledger(p) - v0) < 1e-6
