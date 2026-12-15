"""Full intervention kit (spec 13): each intervention moves the physiology it should.

These are direction-of-effect tests, not calibration: they prove the kit is wired to real
state (no stubs), complementing the reference scenarios that pin the magnitudes.
"""
from traumasim import api
from traumasim.core.enums import ActionStatus, Rhythm


def _w(focus=False, t0=False):
    w = api.new_world(1, headless=True, t0_enabled=t0, default_focus=0)
    w.submit(api.cmd("spawn", t=0.0, params={"id": 1, "template": "reference_male"}))
    if focus:
        w.submit(api.cmd("focus", 1, t=0.0))
    w.advance(0.01)
    return w, w.patients[1]


def _femoral(w, t=5.0):
    w.submit(api.cmd("injure", 1, t=t, params={
        "mechanism": "lesion", "type": "vessel",
        "vessel": "superficial_femoral_artery_L", "lumen": 0.7}))


def _lost(p):
    return sum(b.total_ml for b in p.bleeds)


# ---- hemorrhage ------------------------------------------------------------------------

def test_wound_packing_reduces_loss_and_clots():
    w, p = _w(); _femoral(w)
    w.submit(api.cmd("treat", 1, t=60.0, params={
        "action": "wound_packing", "target": "leg_L", "packing": "hemostatic", "force_success": True}))
    w.advance(420.0)
    packed_loss = _lost(p)
    packed_clot = max(b.clot_strength for b in p.bleeds)
    w2, p2 = _w(); _femoral(w2)
    w2.advance(420.0)
    assert packed_clot > 0.2
    assert packed_loss < _lost(p2)
    assert any(b.packing > 0.5 and b.hemostatic_agent > 0.5 for b in p.bleeds)


def test_direct_pressure_persists_and_lifts_on_removal():
    w, p = _w(); _femoral(w)
    w.submit(api.cmd("treat", 1, t=60.0, params={
        "action": "direct_pressure", "target": "leg_L", "force_success": True}))
    w.advance(120.0)
    assert max(b.applied_pressure for b in p.bleeds) > 0.5
    w.submit(api.cmd("remove_device", 1, t=0.0, params={"kind": "direct_pressure", "target": "leg_L"}))
    w.advance(2.0)
    assert max(b.applied_pressure for b in p.bleeds) == 0.0


def test_pelvic_binder_sets_flag():
    w, p = _w()
    w.submit(api.cmd("treat", 1, t=1.0, params={"action": "pelvic_binder", "force_success": True}))
    w.advance(90.0)
    assert p.flags.get("pelvic_binder", 0.0) > 0.5


# ---- airway ----------------------------------------------------------------------------

def test_manual_maneuvers_hold_airway_open():
    for action, lo in (("jaw_thrust", 0.95), ("head_tilt_chin_lift", 0.85), ("npa", 0.8)):
        w, p = _w()
        w.submit(api.cmd("treat", 1, t=0.0, params={"action": action, "force_success": True}))
        w.advance(30.0)
        assert p.resp.airway_maneuver >= lo, (action, p.resp.airway_maneuver)


def test_intubation_protects_and_marks_tube():
    w, p = _w()
    p.resp.obs_blood = 0.4
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "intubation", "force_success": True}))
    w.advance(90.0)
    assert p.resp.protected and p.resp.adjunct == "ett" and p.resp.tube_ok
    assert p.resp.patency > 0.9  # protected airway bypasses pharyngeal obstruction
    assert p.neuro.gcs_v_t  # verbal GCS marked not-testable while intubated


def test_failed_intubation_is_esophageal():
    w, p = _w()
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "intubation", "force_success": False}))
    w.advance(90.0)
    assert p.resp.protected and not p.resp.tube_ok  # tube in, no ventilation


def test_cricothyrotomy_bypasses_upper_obstruction():
    w, p = _w()
    p.resp.obs_trauma = 0.8
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "cricothyrotomy", "force_success": True}))
    w.advance(130.0)
    assert p.resp.protected and p.resp.adjunct == "cric" and p.resp.patency > 0.9


def test_suction_clears_airway_fluid():
    w, p = _w()
    p.resp.obs_blood = 0.6
    w.advance(1.0)
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "suction", "force_success": True}))
    w.advance(20.0)
    assert p.resp.obs_blood < 0.05


def test_opa_gags_with_intact_reflexes():
    w, p = _w()  # healthy patient: reflexes intact
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "opa", "force_success": True}))
    w.advance(20.0)
    assert p.resp.obs_vomit > 0.3  # gagged and vomited
    assert p.resp.adjunct == ""    # OPA rejected


# ---- breathing -------------------------------------------------------------------------

def _tension(w, side="R", leak=60.0, init=400.0):
    w.submit(api.cmd("injure", 1, t=2.0, params={
        "mechanism": "lesion", "type": "pneumothorax", "side": side,
        "tension": True, "leak_ml_per_breath": leak, "initial_ml": init}))


def test_oxygen_raises_fio2_and_spo2():
    w, p = _w()
    _tension(w)  # pneumothorax to drop SpO2
    w.advance(240.0)
    spo2_air = p.resp.spo2
    w2, p2 = _w()
    _tension(w2)
    w2.submit(api.cmd("treat", 1, t=120.0, params={
        "action": "oxygen", "device": "non_rebreather", "force_success": True}))
    w2.advance(240.0)
    assert abs(p2.resp.fio2 - 0.85) < 1e-6
    assert p2.resp.spo2 > spo2_air + 0.02


def test_chest_tube_drains_air_and_blood():
    w, p = _w()
    _tension(w)
    p.resp.pleura[1].blood_ml = 400.0
    w.advance(200.0)
    air0 = p.resp.pleura[1].air_ml
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "chest_tube", "side": "right", "force_success": True}))
    w.advance(300.0)
    pl = p.resp.pleura[1]
    assert pl.air_ml < air0
    assert pl.blood_ml < 400.0
    assert pl.drain_out_ml > 0.0
    assert pl.pressure < 5.0  # tension relieved


def test_vented_seal_vents_nonvented_tensions():
    # open chest wound with an ongoing lung air leak
    def setup():
        w, p = _w()
        pl = p.resp.pleura[1]
        pl.open_hole_mm2 = 400.0
        pl.leak_ml_per_breath = 40.0
        pl.one_way = True
        return w, p
    wv, pv = setup()
    wv.submit(api.cmd("treat", 1, t=5.0, params={
        "action": "chest_seal", "side": "right", "type": "vented", "force_success": True}))
    wv.advance(300.0)
    wn, pn = setup()
    wn.submit(api.cmd("treat", 1, t=5.0, params={
        "action": "chest_seal", "side": "right", "type": "non_vented", "force_success": True}))
    wn.advance(300.0)
    # the non-vented seal traps the leak and builds tension; the vented seal does not
    assert pn.resp.pleura[1].pressure > pv.resp.pleura[1].pressure + 3.0
    assert pn.resp.p_it > pv.resp.p_it


def test_bvm_ventilates_apnea():
    w, p = _w()
    p.resp.drive = 0.0          # apneic
    p.neuro.arousal = 0.0
    w.advance(30.0)
    spo2_apnea = p.resp.spo2
    w2, p2 = _w()
    p2.resp.drive = 0.0
    p2.neuro.arousal = 0.0
    w2.submit(api.cmd("treat", 1, t=1.0, params={"action": "bvm", "force_success": True}))
    w2.advance(30.0)
    assert p2.resp.bvm_rate > 0.0
    assert p2.resp.spo2 > spo2_apnea


# ---- cardiac arrest / circulation ------------------------------------------------------

def _arrest_vf(w, p):
    p.cv.rhythm = Rhythm.VF
    p.cv.pumping = False


def test_cpr_generates_output_in_arrest():
    w, p = _w()
    _arrest_vf(w, p)
    w.advance(4.0)
    map_no_cpr = p.cv.map
    w2, p2 = _w()
    _arrest_vf(w2, p2)
    w2.submit(api.cmd("treat", 1, t=0.0, params={"action": "cpr", "force_success": True}))
    w2.advance(8.0)
    assert p2.cv.cpr_active and p2.cv.cpr_quality > 0.5
    assert p2.cv.map > map_no_cpr + 5.0


def test_defibrillation_converts_shockable():
    w, p = _w()
    _arrest_vf(w, p)
    p.cv.myocardial_injury = 0.1
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "defibrillation", "force_success": True}))
    w.advance(12.0)
    assert p.cv.shocks >= 1
    assert p.cv.rhythm == Rhythm.SINUS


def test_defibrillation_no_shock_on_nonshockable():
    w, p = _w()
    p.cv.rhythm = Rhythm.ASYSTOLE
    p.cv.pumping = False
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "defibrillation", "force_success": True}))
    w.advance(12.0)
    assert p.cv.rhythm == Rhythm.ASYSTOLE  # AED advises no shock


def test_pericardiocentesis_relieves_tamponade():
    w, p = _w(focus=True, t0=True)
    w.submit(api.cmd("injure", 1, t=5.0, params={"mechanism": "lesion", "type": "tamponade", "g": 0.05}))
    w.advance(50.0)
    peri_before = p.cv.p_peri
    assert peri_before > 5.0
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "pericardiocentesis", "force_success": True}))
    w.advance(90.0)
    assert p.cv.p_peri < peri_before - 3.0


# ---- head injury -----------------------------------------------------------------------

def test_head_elevation_lowers_icp():
    def tbi():
        w, p = _w()
        w.submit(api.cmd("injure", 1, t=2.0, params={
            "mechanism": "lesion", "type": "epidural", "side": "R", "lumen": 0.7}))
        return w, p
    w, p = tbi(); w.advance(600.0)
    icp_flat = p.neuro.icp
    w2, p2 = tbi()
    w2.submit(api.cmd("treat", 1, t=5.0, params={"action": "head_elevation", "force_success": True}))
    w2.advance(600.0)
    assert p2.neuro.head_elevated
    assert p2.neuro.icp < icp_flat


def test_cervical_collar_and_loosen():
    w, p = _w()
    w.submit(api.cmd("treat", 1, t=1.0, params={"action": "cervical_collar", "force_success": True}))
    w.advance(30.0)
    assert p.flags.get("c_collar", 0.0) > 0.5
    assert p.neuro.venous_obstruction > 0.2
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "collar_loosen", "force_success": True}))
    w.advance(30.0)
    assert p.neuro.venous_obstruction < 0.05


# ---- musculoskeletal -------------------------------------------------------------------

def test_splint_stabilizes_fracture():
    w, p = _w()
    w.submit(api.cmd("injure", 1, t=2.0, params={
        "mechanism": "lesion", "type": "fracture", "bone": "femur_L", "kind": "comminuted"}))
    w.advance(5.0)
    femur = p.body.structures["femur_L"]
    assert femur.fracture > 0 and not femur.stable  # comminuted femur is unstable
    w.submit(api.cmd("treat", 1, t=0.0, params={"action": "splint", "target": "leg_L", "force_success": True}))
    w.advance(60.0)
    assert femur.stable and femur.splinted
    assert p.flags.get("splinted_leg_L", 0.0) > 0.5


# ---- burns -----------------------------------------------------------------------------

def _burn(w, t=2.0, tbsa=0.3):
    w.submit(api.cmd("injure", 1, t=t, params={
        "mechanism": "burn", "agent": "flame", "tbsa": tbsa, "surface_temp_c": 120.0, "duration_s": 5.0}))


def test_burn_dressing_cuts_evaporative_loss():
    w, p = _w(); _burn(w)
    w.advance(1800.0)
    evap_open = p.fluids.evap_total_ml
    w2, p2 = _w(); _burn(w2)
    w2.submit(api.cmd("treat", 1, t=60.0, params={"action": "burn_dressing", "force_success": True}))
    w2.advance(1800.0)
    assert p2.flags.get("burn_dressed", 0.0) > 0.5
    assert p2.fluids.evap_total_ml < evap_open


def test_burn_cooling_relieves_pain():
    w, p = _w(); _burn(w)
    w.advance(120.0)
    pain_open = p.pain.input
    w2, p2 = _w(); _burn(w2)
    w2.submit(api.cmd("treat", 1, t=30.0, params={"action": "burn_cooling", "force_success": True}))
    w2.advance(120.0)
    assert p2.flags.get("burn_cooling", 0.0) > 0.3
    assert p2.pain.input < pain_open
