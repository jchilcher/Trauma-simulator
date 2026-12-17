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
        # the sympathetic response follows nociception, not the consciously perceived pain:
        # the stab casualty is confused and the fall casualty drowsy, so the gated value is
        # lower for both while the signal reaching the brainstem is not
        pain = s.world.patients.get(1).pain.nociception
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


# ------------------------------------------------- thoracic pathology from real mechanisms

@pytest.mark.parametrize("projectile", ["9mm", "556", "762x51"])
def test_a_chest_gunshot_can_tension(projectile):
    """Every penetrating chest wound opened a chest-wall defect the width of the whole skin
    wound, which vented, so pleural pressure never rose above 1.4 mmHg while the injected
    lesion reached 19.9: tension pneumothorax was unreachable from any gunshot or stab, and
    the chest seal had nothing to act on. A projectile tract collapses behind the round."""
    best = 0.0
    for seed in range(7, 13):
        s = _session(seed=seed, pose=4,
                     injury={"mechanism": "gsw", "projectile": projectile, "at": "chest_L",
                             "range_m": 50})
        _run(s, 180)
        for pl in s.world.patients.get(1).resp.pleura:
            best = max(best, pl.pressure)
    assert best > 5.0, (projectile, best)


def test_a_large_fragment_wound_sucks_instead_of_tensioning():
    """A defect the chest wall cannot close stays open and vents, so it must NOT tension --
    that is the distinction between a sucking chest wound and a tension pneumothorax."""
    s = _session(pose=4, injury={"mechanism": "gsw", "projectile": "fragment_large",
                                 "at": "chest_L", "range_m": 5})
    _run(s, 180)
    hole = max(pl.open_hole_mm2 for pl in s.world.patients.get(1).resp.pleura)
    pres = max(pl.pressure for pl in s.world.patients.get(1).resp.pleura)
    assert hole > 0.0, hole
    assert pres < 5.0, pres


def test_an_open_rib_fracture_is_not_a_sucking_chest_wound():
    """The breach loop took whichever second wound the track produced, and for a rifle round
    that is an open rib fracture: a 27.7 mm "hole" (603 mm2) plugged by the bone end."""
    s = _session(pose=4, injury={"mechanism": "gsw", "projectile": "556", "at": "chest_L",
                                 "range_m": 50})
    f = _run(s, 10)
    assert any(wd["kind"] == "open_fracture" for wd in f["wounds"]), f["wounds"]
    hole = max(pl.open_hole_mm2 for pl in s.world.patients.get(1).resp.pleura)
    assert hole == 0.0, hole


# ------------------------------------------------------------- manual haemorrhage control

def _packing_case(actions, seed=11):
    s = _session(seed=seed, pose=4,
                 injury={"mechanism": "gsw", "projectile": "762x39", "at": "groin_L",
                         "range_m": 50})
    _run(s, 60)
    for a in actions:
        r = json.loads(s.submit(json.dumps({"type": "treat", "patient_id": 1, "params": a})))
        assert r["status"] == 0, r
    f = _run(s, 900)
    return f, s.world.patients.get(1)


def test_wound_packing_controls_a_junctional_haemorrhage():
    """packing, applied_pressure and hemostatic_agent were written by the interventions
    engine and never read by the haemorrhage model, so direct pressure, pressure dressings,
    wound packing and haemostatic gauze did nothing at all and only the tourniquet worked.
    Untreated this groin GSW arrests having lost 2.4 L."""
    untreated, pu = _packing_case([])
    assert untreated["status"] != 0, "the untreated control should die"

    treated, pt = _packing_case([
        {"action": "wound_packing", "target": "groin_L", "packing": "hemostatic",
         "force_success": 1},
        {"action": "pressure_dressing", "target": "groin_L", "force_success": 1},
    ])
    assert treated["status"] == 0, treated["status_label"]
    assert pt.blood.lost_external_ml < pu.blood.lost_external_ml - 500.0, (
        pt.blood.lost_external_ml, pu.blood.lost_external_ml)


def test_packing_is_less_complete_than_a_limb_tourniquet():
    """A junctional vessel cannot be compressed against bone the way a limb can, so packing
    must save the casualty while still costing more blood than a tourniquet would."""
    _, packed = _packing_case([
        {"action": "wound_packing", "target": "groin_L", "packing": "hemostatic",
         "force_success": 1}])
    s = _session(pose=4, injury={"mechanism": "gsw", "projectile": "556",
                                 "at": "thigh_medial_L", "range_m": 50})
    _run(s, 60)
    r = json.loads(s.submit(json.dumps({
        "type": "treat", "patient_id": 1,
        "params": {"action": "tourniquet", "target": "leg_L", "placement": "high_and_tight",
                   "tightness": "occlusive", "force_success": 1}})))
    assert r["status"] == 0, r
    f = _run(s, 900)
    tq = s.world.patients.get(1)
    assert f["status"] == 0
    assert tq.blood.lost_external_ml < packed.blood.lost_external_ml


def test_an_internal_bleed_cannot_be_packed():
    """Mechanical control must not reach a bleed that is not accessible from outside."""
    from traumasim.physio.hemorrhage import site_conductance
    from traumasim.core.patient import BleedSite
    mc = {"pressure": {"yes": 0.9, "junctional": 0.55, "no": 0.0},
          "packing": {"yes": 0.95, "junctional": 0.85, "no": 0.0}}
    b = BleedSite(hole_conductance=0.01, compressibility="no", applied_pressure=1.0,
                  packing=1.0)
    assert site_conductance(b, mc) == pytest.approx(site_conductance(b))


# ------------------------------------------------------------------------ pharmacology

@pytest.mark.parametrize("dose,expect_apnoea", [(0.1, False), (1.0, True)])
def test_opioids_depress_respiration(dose, expect_apnoea):
    s = _session()
    s.submit(json.dumps({"type": "treat", "patient_id": 1,
                         "params": {"action": "iv_access", "target": "arm_L",
                                    "force_success": 1, "duration_s": 1}}))
    _run(s, 30)
    r = json.loads(s.submit(json.dumps({
        "type": "give_drug", "patient_id": 1,
        "params": {"drug": "fentanyl", "dose_mg": dose, "route": "iv"}})))
    assert r["status"] == 0, r
    f = _run(s, 450)
    if expect_apnoea:
        assert f["vitals"]["rr"] <= 1.0, f["vitals"]
    else:
        assert f["vitals"]["rr"] >= 8.0, f["vitals"]
        assert f["vitals"]["spo2"] > 0.9, f["vitals"]


def test_a_bronchial_contusion_is_not_a_transected_bronchus():
    """A main-bronchus injury set a flat 60 mL/breath leak whatever its grade, so a
    grade-1 contusion reached only by the temporary cavity tensioned the chest as hard as
    a transection would: a paramedian chest wound hit 24 mmHg and killed in 3.5 min."""
    s = _session(pose=4, injury={"mechanism": "gsw", "projectile": "556", "at": "chest_L",
                                 "range_m": 50})
    _run(s, 120)
    p = s.world.patients.get(1)
    br = [sid for sid in p.body.structures if sid.startswith("main_bronchus")]
    hurt = [sid for sid in br if p.body.structures[sid].injury_grade > 0]
    if not hurt:
        pytest.skip("this seed produced no bronchial injury")
    grade = max(p.body.structures[sid].injury_grade for sid in hurt)
    leak = max(pl.leak_ml_per_breath for pl in p.resp.pleura)
    assert leak <= 20.0 * grade + 1e-6 or leak <= 10.0 * 4, (grade, leak)
    assert grade >= 4 or leak < 60.0, (grade, leak)


# ------------------------------------------------------------------ haemorrhage posture

def _thigh_slug(seed, pose, vasovagal=None):
    s = _session(seed=seed, pose=pose)
    p = s.world.patients.get(1)
    if vasovagal is not None:
        p.traits.vasovagal = vasovagal
    s.submit(json.dumps({"type": "injure", "patient_id": 1,
                         "params": {"mechanism": "gsw", "at": "thigh_medial_L",
                                    "caliber": "slug"}}))
    return s, p


def test_a_standing_leg_wound_bleeds_with_the_hydrostatic_column():
    """An external bleed's driving pressure was referenced to the heart, so a transected
    femoral artery in a standing casualty bled at resting femoral flow (~330 mL/min) and
    they stood for 3.5 min. Below the heart the column of blood adds ~70 mmHg at the
    thigh: standing, the same wound bleeds ~1 L/min, and lying flat roughly halves it."""
    peak = {}
    for pose in (4, 0):
        s, p = _thigh_slug(1, pose, vasovagal=0.0)
        best = 0.0
        while s.world.t < 20.0:
            s.advance(1.0)
            if p.pose != pose:
                break
            r = 60.0 * sum(b.rate_ml_s for b in p.bleeds if b.active)
            best = r if r > best else best
        peak[pose] = best
    assert peak[4] >= 800.0, peak
    assert peak[4] >= 1.6 * peak[0], peak


def test_a_standing_casualty_goes_down_within_a_minute_of_a_femoral_bleed():
    s, p = _thigh_slug(1, 4, vasovagal=0.0)
    v0 = p.blood.initial_ml
    while s.world.t < 90.0 and p.pose == 4:
        s.advance(1.0)
    assert p.pose != 4, "still standing at 90 s"
    assert s.world.t <= 75.0, s.world.t
    lost = p.blood.lost_external_ml
    assert 0.08 * v0 <= lost <= 0.25 * v0, (lost, v0)


@pytest.mark.parametrize("trait,faints", [(0.0, False), (1.0, True)])
def test_vasovagal_susceptibility_is_the_patients_trait(trait, faints):
    """The trigger rolled a flat 0.5 and never read the sampled trait, so half of all
    casualties fainted the moment they were hurt whatever their susceptibility."""
    s, p = _thigh_slug(1, 0, vasovagal=trait)
    _run(s, 4, dt=0.5)
    assert (p.autonomic.vv_end_t > 0.0) == faints


# ------------------------------------------------------------------------- pain scale

PAIN_LADDER = [
    ({"mechanism": "fall", "height_m": 1.0}, 0.00, 0.20),
    ({"mechanism": "stab", "at": "upper_arm_L", "depth_cm": 5}, 0.20, 0.50),
    ({"mechanism": "gsw", "at": "upper_arm_L", "caliber": "9mm"}, 0.78, 0.88),
    ({"mechanism": "burn", "tbsa": 0.05, "source": "flame", "duration_s": 10}, 0.88, 0.95),
    ({"mechanism": "burn", "tbsa": 0.40, "source": "flame", "duration_s": 10}, 0.95, 1.00),
]


def test_the_pain_scale_grades_instead_of_saturating():
    """Drive spans 0.05 to 120, and a hard clamp made a stab, a rifle round and a 40% burn
    all read exactly 1.00: nothing distinguished a painful wound from an agonising one."""
    seen = []
    for inj, lo, hi in PAIN_LADDER:
        s = _session(injury=inj)
        s.world.patients.get(1).traits.vasovagal = 0.0
        _run(s, 60, dt=1.0)
        v = s.world.patients.get(1).pain.perceived
        assert lo <= v <= hi, (inj, v, lo, hi)
        seen.append(v)
    assert seen == sorted(seen), seen
    assert seen[-1] - seen[2] > 0.1, seen        # headroom above a gunshot wound


@pytest.mark.parametrize("dose,lo,hi", [(0.0, 0.78, 0.88), (2.0, 0.70, 0.86),
                                        (5.0, 0.35, 0.65), (10.0, 0.0, 0.35)])
def test_morphine_titrates_against_pain(dose, lo, hi):
    """With the clamp, an opioid had to chew through several multiples of headroom before
    the reported pain moved at all, so analgesia had no titration target."""
    s = _session(injury={"mechanism": "gsw", "at": "upper_arm_L", "caliber": "9mm"})
    p = s.world.patients.get(1)
    p.traits.vasovagal = 0.0
    s.submit(json.dumps({"type": "treat", "patient_id": 1,
                         "params": {"action": "iv_access", "target": "arm_R",
                                    "force_success": 1, "duration_s": 1}}))
    _run(s, 30, dt=1.0)
    if dose > 0.0:
        r = json.loads(s.submit(json.dumps({
            "type": "give_drug", "patient_id": 1,
            "params": {"drug": "morphine", "dose_mg": dose, "route": "iv"}})))
        assert r["status"] == 0, r
    _run(s, 630, dt=2.0)
    assert lo <= p.pain.perceived <= hi, (dose, p.pain.perceived)
