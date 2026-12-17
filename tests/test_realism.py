"""Clinical-presentation regressions found by auditing canonical combat casualties.

Each test here locks in a defect that the reference scenarios did not catch, because they
build their pathology through the direct lesion API rather than through a real mechanism.
See AUDIT.md for the measurements these came from.
"""
import json

import pytest

from traumasim.io.web import Session

SOLDIER = {"template": "soldier", "id": 1}


def _session(seed=11, pose=0, injury=None):
    s = Session(seed=seed)
    prm = dict(SOLDIER)
    prm["pose"] = pose
    s.submit(json.dumps({"type": "spawn", "params": prm}))
    if injury is not None:
        s.submit(json.dumps({"type": "injure", "patient_id": 1, "params": injury}))
    return s


def _run(s, to, dt=2.0):
    while s.world.t < to:
        s.advance(dt)
    return json.loads(s.frame(1, "full"))


# --------------------------------------------------------------- autonomic response

def test_pain_causes_tachycardia_not_bradycardia():
    """Severe pain must raise the heart rate above the uninjured baseline.

    The baroreflex used to oppose the whole pressor response and overshoot, so a casualty
    in maximal pain presented with a slower pulse than an uninjured one. Central command
    resets the reflex and withdraws vagal tone instead.
    """
    base = _run(_session(), 600)["vitals"]["hr"]
    for injury in (
        {"mechanism": "stab", "blade": "knife", "depth_cm": 12, "at": "chest_L"},
        {"mechanism": "fall", "height_m": 6},
        {"mechanism": "burn", "tbsa": 0.40, "source": "flame", "duration_s": 10},
        {"mechanism": "gsw", "projectile": "556", "at": "upper_arm_L", "range_m": 50},
    ):
        s = _session(injury=injury)
        f = _run(s, 600)
        pain = s.world.patients.get(1).pain.perceived
        assert pain > 0.8, (injury, pain)
        assert f["vitals"]["hr"] > base + 15.0, (injury, f["vitals"]["hr"], base)


def test_uninjured_baseline_is_unchanged_by_the_stress_terms():
    """The defence-reaction terms must be silent with no pain, fear or cold."""
    supine = _run(_session(pose=0), 600)["vitals"]
    standing = _run(_session(pose=4), 600)["vitals"]
    assert 60.0 <= supine["hr"] <= 80.0, supine["hr"]
    assert 85.0 <= supine["map"] <= 105.0, supine["map"]
    # upright costs some stroke volume, so the rate rises but the pressure holds
    assert standing["hr"] > supine["hr"]
    assert 85.0 <= standing["map"] <= 110.0, standing["map"]


# ------------------------------------------------------------------------- bounds

@pytest.mark.parametrize("injury", [
    {"mechanism": "gsw", "projectile": "556", "at": "thigh_medial_L", "range_m": 50},
    {"mechanism": "gsw", "projectile": "762x39", "at": "groin_L", "range_m": 50},
    {"mechanism": "gsw", "projectile": "762x51", "at": "precordium", "range_m": 50},
])
def test_blood_pressure_never_goes_negative(injury):
    """An exsanguinated casualty reported a negative blood pressure: vessels collapse at
    zero transmural pressure, they do not hold a vacuum."""
    s = _session(pose=4, injury=injury)
    for _ in range(450):
        s.advance(2.0)
        cv = s.world.patients.get(1).cv
        assert cv.map >= 0.0, (injury, s.world.t, cv.map)
        assert cv.sbp >= 0.0, (injury, s.world.t, cv.sbp)
        assert cv.dbp >= 0.0, (injury, s.world.t, cv.dbp)


# --------------------------------------------------------------- wound-track geometry

@pytest.mark.parametrize("projectile", ["9mm", "556", "762x51"])
@pytest.mark.parametrize("aim", ["upper_arm_L", "upper_arm_R", "forearm_L", "thigh_L"])
def test_a_limb_shot_stays_in_the_limb(projectile, aim):
    """The primary arm aim point pointed along the medial-lateral axis, so a rifle round
    entered one arm, crossed the whole torso and left by the other: 61 structures hit,
    including the liver and the inferior vena cava. Limb aim points are anteroposterior;
    the transverse shot is still available as upper_arm_lateral_L/R."""
    s = _session(pose=4)
    r = json.loads(s.submit(json.dumps({
        "type": "injure", "patient_id": 1,
        "params": {"mechanism": "gsw", "projectile": projectile, "at": aim, "range_m": 50}})))
    assert r["status"] == 0, r
    text = " ".join(r["data"]["messages"]).lower()
    for organ in ("liver", "vena cava", "lobe", "spleen", "kidney", "heart", "aorta",
                  "trachea", "vagus"):
        assert organ not in text, (projectile, aim, organ, text)


def test_the_transverse_arm_shot_is_still_reachable():
    s = _session(pose=4)
    r = json.loads(s.submit(json.dumps({
        "type": "injure", "patient_id": 1,
        "params": {"mechanism": "gsw", "projectile": "762x51", "at": "upper_arm_lateral_L",
                   "range_m": 50}})))
    assert r["status"] == 0, r
    assert "lobe" in " ".join(r["data"]["messages"]).lower()


# ------------------------------------------------------- the command interface tells truth

def test_a_command_that_cannot_run_reports_failure():
    """submit() returned {"status": 0, "message": "queued"} for commands that then did
    nothing at all: an unknown aim point, and a treatment whose preconditions are unmet.
    Three runs of the audit were silently invalidated by this."""
    s = _session(pose=4)
    bad_aim = json.loads(s.submit(json.dumps({
        "type": "injure", "patient_id": 1,
        "params": {"mechanism": "gsw", "projectile": "9mm", "at": "arm_L", "range_m": 10}})))
    assert bad_aim["status"] != 0, bad_aim

    # an infusion with no vascular access cannot start
    no_line = json.loads(s.submit(json.dumps({
        "type": "treat", "patient_id": 1,
        "params": {"action": "infuse", "fluid": "prbc", "mode": "pressure",
                   "volume_ml": 1000, "rate_ml_min": 100, "force_success": 1}})))
    assert no_line["status"] != 0, no_line
    assert "vascular_access" in " ".join(no_line["data"]["messages"])


def test_a_command_that_runs_reports_what_it_did():
    s = _session(pose=4)
    r = json.loads(s.submit(json.dumps({
        "type": "injure", "patient_id": 1,
        "params": {"mechanism": "gsw", "projectile": "556", "at": "thigh_medial_L",
                   "range_m": 50}})))
    assert r["status"] == 0, r
    assert r["data"]["messages"], r
    assert "5.56" in " ".join(r["data"]["messages"])


# ---------------------------------------------------------------------- burn shock

def test_a_major_burn_goes_into_shock():
    """A 40% TBSA burn left the casualty with a normal heart rate and a normal blood
    pressure at two hours, having lost 630 mL: the lumped interstitium cannot hold the
    negative imbibition pressure of burned dermis, so plasma was never sequestered.
    Calibrated against Parkland."""
    s = _session(pose=4, injury={"mechanism": "burn", "tbsa": 0.40, "source": "flame",
                                 "duration_s": 10})
    p = s.world.patients.get(1)
    start = sum(p.cv.vol)
    _run(s, 7200, dt=5.0)
    lost = start - sum(p.cv.vol)
    assert lost > 600.0, lost                       # a real deficit by two hours
    assert p.fluids.burn_edema_ml > 900.0, p.fluids.burn_edema_ml
    assert p.fluids.urine_ml_h < 60.0, p.fluids.urine_ml_h   # oliguria
    assert p.blood.lactate > 1.5, p.blood.lactate
