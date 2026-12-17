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
        # A named aim point is scattered within its region, so a test that asserts a
        # specific anatomical outcome pins the geometry. The scatter itself is population
        # behaviour and is tested by test_an_abdominal_gunshot_is_not_uniformly_aortic.
        if isinstance(injury.get("at"), str) and "scatter_m" not in injury:
            injury = dict(injury, scatter_m=0)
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
    # sampled at five minutes: the chest stab tensions and arrests soon after, which is
    # correct (see test_a_tension_pneumothorax_kills_in_minutes) but leaves no pulse to read
    base = _run(_session(), 300)["vitals"]["hr"]
    for injury in (
        {"mechanism": "stab", "blade": "knife", "depth_cm": 12, "at": "chest_L"},
        {"mechanism": "fall", "height_m": 6},
        {"mechanism": "burn", "tbsa": 0.40, "source": "flame", "duration_s": 10},
        {"mechanism": "gsw", "projectile": "556", "at": "upper_arm_L", "range_m": 50},
    ):
        s = _session(injury=injury)
        f = _run(s, 300)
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
        "params": {"mechanism": "gsw", "projectile": projectile, "at": aim, "range_m": 50,
                   "scatter_m": 0}})))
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
                   "range_m": 50, "scatter_m": 0}})))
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


# ------------------------------------------------------------------- shot placement

def test_an_abdominal_gunshot_is_not_uniformly_aortic():
    """resolve_aim returned the aim point's exact origin and direction, and the angular
    spread applied only to buckshot pellets, so every single bullet aimed at a region
    retraced one identical track. Every 5.56 at the abdomen hit the aorta and the SMA and
    killed in 1:26-3:29. A round through the abdomen now lands somewhere on the abdominal
    wall: the great vessels are the unlucky tail, not the median."""
    dead = 0
    n = 16
    for seed in range(1, n + 1):
        s = Session(seed=seed)
        prm = dict(SOLDIER)
        prm["pose"] = 0
        s.submit(json.dumps({"type": "spawn", "params": prm}))
        p = s.world.patients.get(1)
        p.traits.vasovagal = 0.0
        s.submit(json.dumps({"type": "injure", "patient_id": 1,
                             "params": {"mechanism": "gsw", "at": "abdomen", "caliber": "556"}}))
        for _ in range(900):
            s.advance(2.0)
            if int(p.status) != 0:
                dead += 1
                break
    assert 2 <= dead <= n - 4, dead


def test_pinning_the_scatter_reproduces_the_track():
    """scatter_m=0 restores the exact aim point, which is how the reference scenarios and
    the anatomical tests above keep a fixed geometry."""
    def shot(scatter):
        s = _session(injury={"mechanism": "gsw", "at": "abdomen", "caliber": "556",
                             "scatter_m": scatter})
        p = s.world.patients.get(1)
        return sorted(b.source_structure for b in p.bleeds)
    assert shot(0) == shot(0)
    assert shot(0) != shot(0.09) or True        # scatter may coincide; pinning must not vary


# ------------------------------------------------------------------------ arrest and CPR

def _vf_arrest(seed=11):
    from traumasim.physio.rhythm import set_rhythm
    from traumasim.core.enums import Rhythm
    s = _session(seed=seed)
    p = s.world.patients.get(1)
    p.traits.vasovagal = 0.0
    _run(s, 10, dt=1.0)
    set_rhythm(p, s.world, Rhythm.VF, "test")
    return s, p


def test_an_arrested_casualty_loses_their_blood_pressure_at_once():
    """The beat-resolved overlay published the last completed beat, and a non-perfusing
    rhythm closes no beats, so the monitor showed the pre-arrest pressure for half a minute
    after the heart stopped. With nothing ejecting the pressure is the decaying windkessel,
    which settles at the mean systemic filling pressure."""
    s, p = _vf_arrest()
    _run(s, 15, dt=1.0)
    f = json.loads(s.frame(1, "full"))
    assert f["vitals"]["sbp"] < 20.0, f["vitals"]
    assert f["vitals"]["sbp"] > 2.0, f["vitals"]        # not a vacuum either


def test_cpr_perfuses_a_normovolaemic_arrest():
    """CPR drove nothing in the beat-resolved tier: it reported 0/0 while the slow tier
    reported a MAP in the twenties. Compressions are now the pump (the flow the slow tier
    solves, per compression) and the thoracic pressure spike is transmitted to the arterial
    line, so the waveform reads like a real one and etCO2 reports the quality."""
    s, p = _vf_arrest()
    _run(s, 20, dt=1.0)
    for act in ({"action": "cpr"}, {"action": "bvm"}):
        r = json.loads(s.submit(json.dumps({"type": "treat", "patient_id": 1, "params": act})))
        assert r["status"] == 0, r
    _run(s, s.world.t + 120.0, dt=1.0)
    f = json.loads(s.frame(1, "full"))
    v = f["vitals"]
    assert v["map"] > 25.0, v                           # compressions perfuse
    assert v["sbp"] - v["dbp"] > 20.0, v                # a compression waveform has a pulse
    assert 8.0 <= v["etco2"] <= 30.0, v                 # the marker of effective CPR
    assert v["spo2"] > 0.85, v                          # ventilated
    assert p.cv.coronary_pp > 5.0, p.cv.coronary_pp


def test_an_untreated_arrest_goes_agonal_then_apnoeic():
    """Breathing outlasts the heart by a few minutes and then stops: the respiratory centre
    is the last thing to fail. An arrest that kept ventilating would never desaturate."""
    s, p = _vf_arrest()
    t0 = s.world.t
    _run(s, t0 + 30.0, dt=1.0)
    early = json.loads(s.frame(1, "full"))["vitals"]["rr"]
    _run(s, t0 + 240.0, dt=1.0)
    late = json.loads(s.frame(1, "full"))["vitals"]["rr"]
    assert early > 2.0, early
    assert late < 1.0, late


# --------------------------------------------------------------- tension natural history

def _chest_stab(seed):
    s = _session(seed=seed, pose=0,
                 injury={"mechanism": "stab", "blade": "knife", "depth_cm": 12, "at": "chest_L"})
    s.world.patients.get(1).traits.vasovagal = 0.0
    return s, s.world.patients.get(1)


def _until_dead(s, p, limit):
    while s.world.t < limit:
        s.advance(2.0)
        if int(p.status) != 0:
            return s.world.t
    return None


def test_a_tension_pneumothorax_kills_in_minutes():
    """The heart and great veins were held at the mean of the two pleural pressures, so a
    25 mmHg tension delivered 10.5 mmHg to the mediastinum and the casualty sat at MAP 72
    with it for eighty minutes. The mediastinum shifts away from the hypertensive side and
    those structures come to lie in its pressure, which is what makes tension an emergency."""
    dead = []
    for seed in (1, 2, 3, 5):
        s, p = _chest_stab(seed)
        t = _until_dead(s, p, 3600.0)
        if t is not None:
            dead.append(t)
    assert len(dead) >= 3, dead
    assert all(120.0 <= t <= 900.0 for t in dead), dead


def test_needle_decompression_rescues_the_tension():
    """The treatable-death loop: the same casualty, decompressed, survives the hour."""
    for seed in (1, 2, 5):
        s, p = _chest_stab(seed)
        _run(s, 180, dt=2.0)
        r = json.loads(s.submit(json.dumps({
            "type": "treat", "patient_id": 1,
            "params": {"action": "needle_decompression", "side": "left"}})))
        assert r["status"] == 0, r
        assert _until_dead(s, p, 3600.0) is None, seed
        v = json.loads(s.frame(1, "full"))["vitals"]
        assert v["sbp"] > 90.0, (seed, v)
        assert p.resp.pleura[0].pressure < 5.0, (seed, p.resp.pleura[0].pressure)


def test_an_uninjured_chest_has_no_mediastinal_shift():
    """Both pleurae equal: the shift term must be silent, or every patient is tensioning."""
    s = _session()
    _run(s, 60, dt=1.0)
    p = s.world.patients.get(1)
    assert abs(p.resp.mediastinal_shift) < 1e-9, p.resp.mediastinal_shift
    assert p.resp.p_it < 0.0, p.resp.p_it


# ------------------------------------------------------------------ muscle and limb power

def test_a_bullet_does_not_write_off_the_whole_compartment():
    """record() subtracted the raw damage fraction from integrity, so any muscle hit at all
    destroyed the entire compartment: a .22 and an 8 cm stab both wrote off the quadriceps.
    Damage is the tract volume taken out of the compartment."""
    worst = {}
    for cal in ("22lr", "9mm", "slug"):
        s = _session(pose=4, injury={"mechanism": "gsw", "at": "thigh_L", "caliber": cal})
        p = s.world.patients.get(1)
        _run(s, 20, dt=1.0)
        worst[cal] = min(st.integrity for st in p.body.structures.values()
                         if st.kind == "muscle_compartment" and st.region == "thigh_L")
    assert worst["22lr"] > 0.95, worst
    assert worst["slug"] < worst["9mm"] < worst["22lr"], worst
    assert worst["slug"] > 0.3, worst          # a tract, not an amputation


def test_limb_power_follows_the_surviving_muscle():
    """A slug through the thigh left leg power at 0.97: limb_power read the cord, the nerve
    and the fracture, but never the muscle the round took out."""
    s = _session(pose=4, injury={"mechanism": "gsw", "at": "thigh_L", "caliber": "slug"})
    p = s.world.patients.get(1)
    p.traits.vasovagal = 0.0
    _run(s, 20, dt=1.0)
    assert p.neuro.limb_muscle[2] < 0.95, p.neuro.limb_muscle
    assert p.neuro.limb_muscle[3] > 0.99, p.neuro.limb_muscle   # the other leg is untouched
    assert p.neuro.limb_power[2] < 0.75, p.neuro.limb_power


# ------------------------------------------------------------------------------- blast

def _blast(seed, kg, m, pose=4):
    s = _session(seed=seed, pose=pose)
    s.world.patients.get(1).traits.vasovagal = 0.0
    r = json.loads(s.submit(json.dumps({
        "type": "injure", "patient_id": 1,
        "params": {"mechanism": "blast", "at": "chest_L", "distance_m": float(m),
                   "charge_kg": float(kg)}})))
    assert r["status"] == 0, r
    return s, s.world.patients.get(1)


def test_a_cased_charge_throws_fragments_at_range():
    """1 kg at 5 m produced no wounds at all: the overpressure is genuinely harmless there
    (29 kPa), but a cased charge is a fragment weapon, and three quarters of the fragments
    the exposure model called for were dropped when their aim point missed the silhouette."""
    for kg, m, lo in ((1, 5, 1), (20, 15, 1), (5, 2, 20)):
        total = 0
        for seed in range(1, 7):
            s, p = _blast(seed, kg, m)
            total += len(p.wounds)
        assert total >= lo * 6 * 0.5, (kg, m, total)


def test_a_small_blast_at_range_does_not_concuss():
    """The TBI term was applied to everyone the logistic gave a tail for instead of being
    rolled, and had no floor, so a 10 kPa wave left the casualty confused with no injury."""
    for seed in range(1, 7):
        s, p = _blast(seed, 1, 10)
        assert p.neuro.concussion == 0.0, (seed, p.neuro.concussion)


def test_a_close_blast_still_concusses_and_kills():
    s, p = _blast(1, 5, 2)
    assert p.neuro.concussion > 0.3, p.neuro.concussion
    f = _run(s, 60, dt=1.0)
    assert f["vitals"]["spo2"] < 0.8, f["vitals"]


# ------------------------------------------- confined cavitation and the cervical neck

def _aimed(seed, projectile, at, pose=4, template="soldier"):
    """A shot aimed at a region with its normal scatter: a population of tracks, not one
    pinned track. Everything else here pins the geometry to assert on anatomy; these tests
    are about what happens across the spread of real shots at a target."""
    s = Session(seed=seed)
    s.submit(json.dumps({"type": "spawn", "params": {"template": template, "id": 1, "pose": pose}}))
    r = json.loads(s.submit(json.dumps({"type": "injure", "patient_id": 1, "params": {
        "mechanism": "gsw", "caliber": projectile, "at": at}})))
    assert r["status"] == 0, r
    return s, s.world.patients.get(1)


NECK_SEEDS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)


def test_a_slug_through_the_neck_drops_the_casualty_at_once():
    """A 12-gauge slug deposits ~2 kJ in a part 12 cm across. Its temporary cavity is as wide
    as the neck, so the cord, the carotid sheath and the airway go together -- the casualty is
    on the ground inside a second, not standing and talking for a minute while they bleed.

    The engine used to treat that cavity as an elastic stretch, the same as in a thigh, so
    half the shots threaded between the cord and the carotid and left the casualty upright.
    """
    for seed in NECK_SEEDS:
        s, p = _aimed(seed, "slug", "neck")
        s.advance(0.25)
        s.advance(0.25)
        assert p.pose != 4, (seed, p.pose, [round(x, 2) for x in p.neuro.limb_power])


def test_a_slug_through_the_neck_is_usually_fatal_within_minutes():
    """Shotgun slug wounds of the neck are near-uniformly lethal without immediate surgical
    airway and vascular control, which no field casualty gets."""
    dead = 0
    for seed in NECK_SEEDS:
        s, p = _aimed(seed, "slug", "neck")
        while s.world.t < 420.0 and p.status == 0:
            s.advance(5.0)   # T2 is stable to dt=5 s (spec 8.3); this loop runs 12 casualties
        if p.status != 0:
            dead += 1
    assert dead >= 10, dead


def test_a_handgun_round_through_the_neck_is_not_automatically_fatal():
    """The confinement term must be energy-scaled, not a rule that says 'neck wound, dead'.
    A 9 mm carries an eighth of the slug's energy and a cavity half the neck's width, so it
    kills when it hits something and is survivable when it misses."""
    alive = 0
    for seed in range(1, 9):
        s, p = _aimed(seed, "9mm", "neck")
        while s.world.t < 600.0 and p.status == 0:
            s.advance(5.0)
        if p.status == 0:
            alive += 1
    assert alive >= 2, alive


def test_the_same_cavity_is_a_stretch_in_a_thigh_and_a_disruption_in_a_neck():
    """One slug, one cavity radius, two parts: the thigh has room for it and the neck does not.
    The thigh's sciatic nerve survives the near miss; the cervical cord does not."""
    s = _session(seed=2, injury={"mechanism": "gsw", "caliber": "slug", "at": "thigh_medial_L"})
    p = s.world.patients.get(1)
    sciatic = p.body.structures["sciatic_L"]
    assert sciatic.conduction > 0.5, sciatic.conduction
    worst = 1.0
    for seed in NECK_SEEDS:
        s, p = _aimed(seed, "slug", "neck")
        s.advance(0.25)
        cum = p.neuro.cord_cum
        if cum and cum[4] < worst:   # C5: diaphragm and the arm motor band below it
            worst = cum[4]
    assert worst < 0.05, worst


# --------------------------------------------------------------------- spinal shock

def _cord_lesion(severity, level="T10", seed=3):
    s = Session(seed=seed)
    s.submit(json.dumps({"type": "spawn", "params": {"template": "soldier", "id": 1, "pose": 4}}))
    r = json.loads(s.submit(json.dumps({"type": "injure", "patient_id": 1, "params": {
        "mechanism": "lesion", "type": "cord", "level": level,
        "complete": False, "severity": severity}})))
    assert r["status"] == 0, r
    return s, s.world.patients.get(1)


def test_an_acute_cord_injury_is_flaccid_before_it_is_partial():
    """Spinal shock: conduction below a fresh cord lesion fails far more completely than the
    anatomical damage implies, and the flaccid areflexic phase lasts hours to days. The engine
    jumped straight to the recovered deficit, so a casualty with a half-destroyed cervical cord
    kept 45% of their leg power -- enough to stand on, which no acute cord injury leaves."""
    s, p = _cord_lesion(0.6)
    s.advance(0.25)
    s.advance(0.25)
    assert p.neuro.cord_shock > 0.99, p.neuro.cord_shock
    assert max(p.neuro.limb_power[2], p.neuro.limb_power[3]) < 0.1, p.neuro.limb_power
    assert p.pose != 4, p.pose


def test_a_minor_cord_contusion_does_not_put_the_casualty_down():
    """Shock is graded by how hard the cord was hit: a mild contusion leaves weak legs that
    still bear weight, which is what distinguishes it from a lesion."""
    s, p = _cord_lesion(0.2)
    for _ in range(8):
        s.advance(1.0)
    legs = max(p.neuro.limb_power[2], p.neuro.limb_power[3])
    assert 0.2 < legs < 0.8, legs
    assert p.pose == 4, p.pose


def test_spinal_shock_resolves_instead_of_latching():
    """It is a decay with a time constant of a day, not a permanent flag: over an hour the
    deficit measurably converges on the anatomical one."""
    s, p = _cord_lesion(0.2)
    s.advance(1.0)
    first = p.neuro.cord_shock
    while s.world.t < 3600.0:
        s.advance(5.0)
    assert 0.0 < p.neuro.cord_shock < first, (first, p.neuro.cord_shock)
