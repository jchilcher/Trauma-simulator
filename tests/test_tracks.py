import pytest

from traumasim.api import new_world, cmd
from traumasim.injury.apply import injure
from traumasim.injury import ballistics as B
from traumasim.injury.tracks import march


def _patient(data, seed=1):
    w = new_world(seed, data=data)
    w.submit(cmd("spawn", params={"template": "reference_male"}))
    w.advance(0.01)
    return w, w.patients[1]


def _hits(data, at, proj="9mm"):
    w, p = _patient(data)
    key, pr = B.resolve_projectile(data, proj)
    o = B.resolve_aim(p, data, at, None, None)
    wm = data.t("injury/wound_model")
    tr = march(data, o[0], o[1], o[2], o[3], o[4], o[5], pr, wm, p.rng.injury, 0.0, False)
    return tr, {h.sid for h in tr.hits if h.perm}


@pytest.mark.parametrize("at,proj,expect", [
    ("chest_L", "9mm", {"lung_upper_lobe_L"}),
    ("chest_R", "9mm", {"lung_upper_lobe_R"}),
    ("groin_L", "9mm", {"common_femoral_artery_L"}),
    ("heart", "9mm", {"heart"}),
    ("abdomen_RUQ", "9mm", {"liver"}),
    ("abdomen_LUQ", "9mm", {"spleen"}),
    ("head", "762x39", {"brain_cortex_L"}),
    ("neck", "9mm", {"common_carotid_L"}),
    ("lower_back_R", "9mm", {"kidney_R"}),
])
def test_known_shots(data, at, proj, expect):
    tr, hit = _hits(data, at, proj)
    assert tr.hit_body
    assert expect <= hit, (at, sorted(hit))


def test_rifle_exits_and_fragment_retained(data):
    tr, _ = _hits(data, "chest_L", "556")
    assert tr.exited
    tr2, _ = _hits(data, "thigh_L", "fragment_small")
    assert tr2.retained


def test_miss(data):
    w, p = _patient(data)
    st, msgs = B.gunshot(p, data, {"projectile": "9mm", "at": [0.6, 1.0, 0.0], "dir": [0, 0, -1]}, 1, 0.0)
    assert msgs == ["missed"]


def test_stab_precordium_tamponade_source(data):
    w, p = _patient(data)
    B.stab(p, data, {"blade": "small_knife", "at": "precordium"}, 1, 0.0)
    assert any(b.destination == "pericardial" for b in p.bleeds)


def test_gsw_creates_wounds_and_bleeds(data):
    w, p = _patient(data)
    st, msgs = injure(w, p, {"mechanism": "gsw", "projectile": "9mm", "at": "groin_L", "scatter_m": 0})
    assert st == 0
    kinds = {wd.kind for wd in p.wounds}
    assert "entry" in kinds
    art = [b for b in p.bleeds if b.source_structure == "common_femoral_artery_L"]
    assert art and art[0].destination == "external" and art[0].character == "arterial"
    assert p.body.structures["common_femoral_artery_L"].touched


def test_lung_hit_causes_pleural_injury(data):
    w, p = _patient(data)
    injure(w, p, {"mechanism": "gsw", "projectile": "9mm", "at": "chest_L"})
    assert p.resp.pleura[0].leak_ml_per_breath > 0
    assert any(b.destination == "pleural_L" for b in p.bleeds)


def test_deterministic_injury(data):
    w1, p1 = _patient(data, 4)
    w2, p2 = _patient(data, 4)
    injure(w1, p1, {"mechanism": "blast", "kg": 2.0, "distance_m": 3.0})
    injure(w2, p2, {"mechanism": "blast", "kg": 2.0, "distance_m": 3.0})
    assert w1.state_hash() == w2.state_hash()
