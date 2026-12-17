"""Signs layer (spec 14): frame = present(patient, world, detail).

A pure, read-only projection of patient state into a versioned PresentationFrame the UI and
the text REPL render. It derives nothing physiological and draws no RNG (so it never perturbs
the deterministic state hash); display noise such as SpO2 signal quality is read from state
fields the physiology already set. Detail levels: ``mini`` (roster), ``full`` (focused), and
``inspector`` (full plus internal variables). No I/O, no wall clock, no globals (spec 0).
"""
from __future__ import annotations

from traumasim.core.enums import LIMB_NAMES, LifeStatus
from traumasim.signs import labels as L
from traumasim.signs import captions as captions_mod

FRAME_VERSION = 2


def present(p, w, detail: str) -> dict:
    f = {
        "frame_version": FRAME_VERSION,
        "patient_id": p.id,
        "t": w.t,
        "tier": int(p.tier),
        "status": int(p.status),
        "status_label": L.status(int(p.status)),
        "vitals": _vitals(p),
        "triage": _triage(p),
    }
    if detail == "mini":
        return f
    f["pose"] = L.pose(p.pose)
    f["gcs"] = _gcs(p)
    f["avpu"] = L.avpu(p.neuro.avpu)
    f["consciousness"] = L.consciousness(p.neuro.level)
    f["pupils"] = _pupils(p)
    f["eyes"] = _eyes(p)
    f["motor"] = _motor(p)
    f["breathing"] = _breathing(p)
    f["skin"] = _skin(p)
    f["bleeding"] = _bleeding(p)
    f["wounds"] = _wounds(p)
    f["damage"] = _damage(p)
    f["devices"] = _devices(p)
    f["face"] = _face(p)
    f["behavior"] = _behavior(p)
    f["audio"] = _audio(p)
    f["captions"] = captions_mod.captions(p, w)
    f["findings"] = _findings(p)
    if detail == "inspector":
        f["internal"] = _internal(p)
    return f


# --------------------------------------------------------------------------- vitals
def _vitals(p) -> dict:
    cv = p.cv
    r = p.resp
    return {
        "hr": round(cv.hr, 1),
        "rhythm": L.rhythm(cv.rhythm),
        "sbp": round(cv.sbp, 1),
        "dbp": round(cv.dbp, 1),
        "map": round(cv.map, 1),
        "cvp": round(cv.cvp, 1),
        "spo2": round(r.spo2, 3),
        "spo2_quality": round(r.spo2_quality, 2),
        # a pulse oximeter needs a pulsatile peripheral signal: it drops out with no pulse (arrest,
        # unless CPR is generating flow) or when peripheral perfusion is too poor to track (profound
        # shock, a cold dead limb), rather than showing a stale number.
        "spo2_valid": bool(r.spo2_quality >= 0.08 and (cv.pumping or cv.cpr_active)),
        "rr": round(r.rr, 1),
        "etco2": round(r.etco2, 1),
        "core_temp": round(p.thermal.core_c, 2),
        "glucose": round(p.blood.glucose, 1),
    }


def _triage(p) -> str:
    # START-style colour from the gross state (display only, not a clinical triage tool)
    if p.status == LifeStatus.DEAD:
        return "black"
    if p.status >= LifeStatus.ARREST:
        return "red"
    r = p.resp
    cv = p.cv
    gcs = p.neuro.gcs_e + p.neuro.gcs_v + p.neuro.gcs_m
    if r.rr > 30 or r.rr < 6 or cv.sbp < 80 or r.spo2 < 0.85 or gcs <= 8:
        return "red"
    if cv.sbp < 95 or r.spo2 < 0.92 or gcs <= 13 or r.rr > 24:
        return "yellow"
    return "green"


# --------------------------------------------------------------------------- neuro
def _gcs(p) -> dict:
    n = p.neuro
    total = n.gcs_e + n.gcs_v + n.gcs_m
    return {
        "e": n.gcs_e, "v": n.gcs_v, "m": n.gcs_m, "total": total,
        "e_nt": n.gcs_e_nt, "v_t": n.gcs_v_t, "m_nt": n.gcs_m_nt,
    }


def _pupils(p) -> dict:
    n = p.neuro
    if not n.eyes:
        return {"left_mm": 4.0, "right_mm": 4.0, "asymmetry_mm": 0.0}
    le = n.eyes[0]
    re = n.eyes[1] if len(n.eyes) > 1 else le
    return {
        "left_mm": round(le.pupil_mm, 1),
        "right_mm": round(re.pupil_mm, 1),
        "asymmetry_mm": round(abs(le.pupil_mm - re.pupil_mm), 1),
        "left_reactive": le.light_reflex > 0.3,
        "right_reactive": re.light_reflex > 0.3,
    }


def _eyes(p) -> list:
    out = []
    for e in p.neuro.eyes:
        out.append({
            "pupil_mm": round(e.pupil_mm, 1),
            "light_reflex": round(e.light_reflex, 2),
            "consensual": e.consensual,
            "gaze_yaw_deg": round(e.gaze_yaw_deg, 1),
            "gaze_pitch_deg": round(e.gaze_pitch_deg, 1),
            "lid_aperture": round(e.lid_aperture, 2),
            "ptosis": round(e.ptosis, 2),
            "nystagmus_hz": round(e.nystagmus_freq_hz, 1),
        })
    return out


# --------------------------------------------------------------------------- motor
def _motor(p) -> dict:
    n = p.neuro
    limbs = {}
    for i, name in enumerate(LIMB_NAMES):
        resp = n.limb_resp[i] if i < len(n.limb_resp) else 6
        power = n.limb_power[i] if i < len(n.limb_power) else 1.0
        testable = n.limb_testable[i] if i < len(n.limb_testable) else True
        limbs[name] = {
            "response": L.limb_response(resp),
            "power": round(power, 2),
            "testable": testable,
        }
    posture = "none"
    if n.limb_resp:
        worst = min(n.limb_resp)
        if worst == 2:
            posture = "decerebrate"
        elif worst == 3:
            posture = "decorticate"
        elif max(n.limb_power) < 0.05:
            posture = "flaccid"
    au = p.autonomic
    tremor = {
        "shiver": round(p.thermal.shiver, 2),
        "adrenergic": round(au.tremor, 2),
        "myoclonus": round(n.myoclonus, 2),
        "seizure_jerk_hz": round(n.seizure_jerk_hz, 1),
    }
    return {
        "base_pose": L.pose(p.pose),
        "posture": posture,
        "limbs": limbs,
        "tremor": tremor,
        "seizure_phase": L.seizure(n.seizure),
    }


# --------------------------------------------------------------------------- breathing
def _breathing(p) -> dict:
    r = p.resp
    sides = []
    for lung in r.lungs:
        sides.append({
            "excursion": round(lung.excursion, 2),
            "breath_sounds": round(lung.breath_sounds, 2),
            "flail": lung.flail,
        })
    return {
        "pattern": L.resp_pattern(p.neuro.resp_pattern),
        "rr": round(r.rr, 1),
        "vt": round(r.vt, 0),
        "phase": round(r.breath_phase, 2),
        "protected": r.protected,
        "patency": round(r.patency, 2),
        "tracheal_deviation": round(r.tracheal_dev, 2),
        "sides": sides,
        "assisted": r.bvm_rate > 0.0,
        "apnea_s": round(r.apnea_s, 1),
    }


# --------------------------------------------------------------------------- skin
def _skin(p) -> dict:
    out = {}
    for sk in p.skin:
        out[sk.region] = {
            "color": L.skin_color(sk.color),
            "temp": L.skin_temp(sk.temp_word),
            "moisture": L.skin_moisture(sk.moisture),
            "pallor": round(sk.pallor, 2),
            "cyanosis": round(sk.cyanosis, 2),
            "mottling": round(sk.mottling, 2),
            "flush": round(sk.flush, 2),
            "sweat": round(sk.sweat, 2),
            "wetness": round(sk.wetness, 2),
            "goosebumps": round(sk.goosebumps, 2),
            "crt_s": round(sk.crt_s, 1),
        }
    return out


# --------------------------------------------------------------------------- bleeding/wounds/devices
def _bleeding(p) -> list:
    out = []
    for b in p.bleeds:
        if not b.active or b.rate_ml_s <= 0.0:
            continue
        pulse_phase = b.character == "arterial" and b.destination == "external"
        out.append({
            "wound_id": b.wound_id,
            "region": b.region,
            "rate_ml_min": round(b.rate_ml_s * 60.0, 1),
            "character": b.character,
            "destination": b.destination,
            "pulsatile": pulse_phase,
            "controlled": b.applied_pressure > 0.5 or b.packing > 0.5 or b.occlusion > 0.9,
        })
    return out


def _wounds(p) -> list:
    out = []
    for wd in p.wounds:
        out.append({
            "id": wd.id,
            "injury_id": wd.injury_id,
            "region": wd.region,
            "kind": wd.kind,
            "mechanism": wd.mechanism,
            "size_mm": round(wd.size_mm, 1),
            # entry/exit point and outward surface normal in the rig frame, so the renderer can
            # seat the wound where the track actually pierces the skin and draw the track between
            # an injury's entry and exit rather than a dot at the region centre.
            "pos": [round(wd.px, 4), round(wd.py, 4), round(wd.pz, 4)],
            "normal": [round(wd.nx, 4), round(wd.ny, 4), round(wd.nz, 4)],
            "structures_hit": list(wd.structures_hit),
            "dressing": wd.dressing_state,
            "visible_bone": wd.visible_bone,
        })
    return out


def _damage(p) -> list:
    """Injured internal structures for the x-ray overlay (display-only): fractures, organ-injury
    grades, vessel transection and soft-tissue disruption, each with a 0..1 severity, so the 3D
    view can highlight exactly where the damage is."""
    out = []
    body = getattr(p, "body", None)
    if body is None:
        return out
    for s in body.structures.values():
        frac = getattr(s, "fracture", 0) or 0
        grade = getattr(s, "grade", 0) or 0
        trans = bool(getattr(s, "transected", False))
        integ = getattr(s, "integrity", 1.0)
        if integ >= 0.999 and not frac and not grade and not trans:
            continue
        dtype = ""
        sev = 0.0
        if frac:
            dtype = "open_fracture" if getattr(s, "open", False) else "fracture"
            sev = min(1.0, 0.45 + 0.18 * frac)
        if grade:
            if not dtype:
                dtype = "organ"
            sev = max(sev, min(1.0, grade / 5.0))
        if trans:
            dtype = "transection"
            sev = 1.0
        if not dtype:
            dtype = "contusion"
            sev = min(1.0, 1.0 - integ)
        if sev <= 0.02:
            continue
        out.append({"id": s.id, "kind": s.kind, "type": dtype, "severity": round(sev, 2)})
    return out


def _devices(p) -> list:
    out = []
    for d in p.devices:
        if d.removed_t >= 0.0:
            continue
        out.append({
            "kind": d.kind,
            "target": d.target,
            "status": int(d.status),
            "outcome": d.outcome,
        })
    return out


# --------------------------------------------------------------------------- face/behavior/audio
def _face(p) -> dict:
    n = p.neuro
    pain = p.pain.perceived
    cons = n.consciousness
    grimace = pain * cons
    return {
        "grimace": round(grimace, 2),
        "eyes_closed": round((1.0 - n.arousal) if n.arousal < 1.0 else 0.0, 2),
        "nausea": round(n.nausea, 2),
        "slack_jaw": round(1.0 - cons, 2),
        "lip_cyanosis": round(_lip_cyanosis(p), 2),
    }


def _lip_cyanosis(p) -> float:
    for sk in p.skin:
        if sk.region in ("head", "face"):
            return sk.cyanosis
    return max((sk.cyanosis for sk in p.skin), default=0.0)


def _behavior(p) -> dict:
    n = p.neuro
    cons = n.consciousness
    pain = p.pain.perceived
    return {
        "agitation": round(n.agitation, 2),
        "guarding": round(pain * cons, 2),
        "restless": round(min(1.0, (n.agitation + p.autonomic.symp * 0.5)) * cons, 2),
        "combative": round(n.agitation * cons if cons > 0.5 else 0.0, 2),
    }


def _audio(p) -> dict:
    r = p.resp
    n = p.neuro
    layers = {}
    # airway obstruction sounds
    if not r.protected:
        if r.obs_tongue > 0.2:
            layers["snoring"] = round(r.obs_tongue, 2)
        if r.obs_blood > 0.2 or r.obs_vomit > 0.2:
            layers["gurgling"] = round(max(r.obs_blood, r.obs_vomit), 2)
        if r.obs_edema > 0.2:
            layers["stridor"] = round(r.obs_edema, 2)
    verbal = n.gcs_v
    if verbal >= 4 and p.pain.perceived > 0.4:
        layers["moaning"] = round(p.pain.perceived, 2)
    return {"layers": layers}


# --------------------------------------------------------------------------- findings / internal
def _findings(p) -> list:
    """Short human-readable observations, derived from gross state."""
    out = []
    cv = p.cv
    r = p.resp
    n = p.neuro
    if r.tracheal_dev > 0.3:
        out.append("tracheal deviation")
    for i, lung in enumerate(r.lungs):
        if lung.breath_sounds < 0.3:
            out.append("absent breath sounds %s" % ("left" if i == 0 else "right"))
    if cv.cvp > 14.0:
        out.append("distended neck veins")
    sk_sweat = max((sk.sweat for sk in p.skin), default=0.0)
    sk_pale = max((sk.pallor for sk in p.skin), default=0.0)
    if sk_sweat > 0.4 and sk_pale > 0.4:
        out.append("cool, pale, diaphoretic")
    if n.cushing > 0.4:
        out.append("Cushing response")
    if p.flags.get("periorbital_ecchymosis", 0.0) > 0.3:
        out.append("periorbital ecchymosis")
    return out


def _internal(p) -> dict:
    return {
        "blood_ph": round(p.blood.ph, 3),
        "lactate": round(p.blood.lactate, 2),
        "base_deficit": round(p.blood.base_deficit, 1),
        "hb": round(p.blood.hb, 1),
        "hct": round(p.blood.hct, 3),
        "ica": round(p.blood.ica, 2),
        "k": round(p.blood.k, 2),
        "inr": round(p.coag.inr, 2),
        "icp": round(p.neuro.icp, 1),
        "cpp": round(p.neuro.cpp, 1),
        "pao2": round(p.resp.pao2, 1),
        "paco2": round(p.resp.paco2, 1),
        "co": round(p.cv.co, 2),
        "sv": round(p.cv.sv, 1),
        "contractility": round(p.cv.contractility, 2),
        "o2_debt": round(p.metabolic.o2_debt, 1),
    }
