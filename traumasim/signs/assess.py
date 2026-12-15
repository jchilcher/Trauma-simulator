"""Assessment (spec 14.1, 15.3): examine a patient and read observations off current state.

Pure observation: each kind returns human-readable finding lines plus the handling intensity a
noxious exam imparts (palpation, a pressure stimulus for GCS, a log-roll). The caller (the
apply layer) applies that handling through the handling model, so the physiological side
effect of being examined (pain, clot disturbance, fracture/cord with a log-roll) is real. No
RNG, no I/O (spec 0).
"""
from __future__ import annotations

from traumasim.core.enums import LIMB_NAMES, RHYTHM_NAMES
from traumasim.signs import labels as L

KINDS = ("vitals", "pulses", "cap_refill", "gcs", "penlight", "breath_sounds",
         "palpation", "oculocephalic", "log_roll")

# peripheral skin regions used for capillary refill, worst (slowest) first by scan
_PERIPHERAL = ("hand_L", "hand_R", "foot_L", "foot_R", "arm_L", "arm_R", "leg_L", "leg_R")


def observe(p, w, kind: str, params: dict) -> tuple[list, float, bool]:
    """Return (lines, handling_intensity, is_move)."""
    at = w.data.t("signs/assess")
    if kind == "vitals" or kind == "":
        return _vitals(p), 0.0, False
    if kind == "pulses":
        return _pulses(p, at), 0.0, False
    if kind == "cap_refill":
        return _cap_refill(p, at), 0.0, False
    if kind == "gcs":
        return _gcs(p), at["handling"]["gcs_pressure"], False
    if kind in ("penlight", "pupils"):
        return _pupils(p), 0.0, False
    if kind == "breath_sounds":
        return _breath(p, at), 0.0, False
    if kind == "palpation":
        return _palpation(p), at["handling"]["palpation"], False
    if kind == "oculocephalic":
        return _oculocephalic(p), 0.0, False
    if kind == "log_roll":
        return _log_roll(p), at["handling"]["log_roll"], True
    return ["unknown assessment '%s' (try: %s)" % (kind, ", ".join(KINDS))], 0.0, False


def _vitals(p) -> list:
    cv, r = p.cv, p.resp
    g = p.neuro.gcs_e + p.neuro.gcs_v + p.neuro.gcs_m
    return ["HR %.0f (%s), BP %.0f/%.0f, MAP %.0f, SpO2 %.0f%%, RR %.0f, EtCO2 %.0f, T %.1f, GCS %d" % (
        cv.hr, L.rhythm(cv.rhythm), cv.sbp, cv.dbp, cv.map, r.spo2 * 100.0, r.rr, r.etco2,
        p.thermal.core_c, g)]


def _pulses(p, at) -> list:
    sbp = p.cv.sbp
    thr = at["pulse_sbp_mmhg"]
    margin = at["pulse_weak_margin_mmhg"]
    perfusing = int(p.cv.rhythm) not in (3, 4, 5, 6)  # pulseless VT, VF, PEA, asystole
    out = []
    for site in ("carotid", "femoral", "radial"):
        t = thr[site]
        if not perfusing or sbp < t:
            q = "absent"
        elif sbp < t + margin:
            q = "weak"
        else:
            q = "present"
        out.append("%s pulse: %s" % (site, q))
    rhythm = RHYTHM_NAMES[int(p.cv.rhythm)] if int(p.cv.rhythm) < len(RHYTHM_NAMES) else "?"
    out.append("rate %.0f, rhythm %s" % (p.cv.hr if perfusing else 0.0, rhythm))
    return out


def _cap_refill(p, at) -> list:
    worst = 0.0
    where = ""
    for sk in p.skin:
        if sk.region in _PERIPHERAL and sk.crt_s > worst:
            worst = sk.crt_s
            where = sk.region
    if worst <= 0.0:
        return ["capillary refill: not assessable"]
    word = "normal" if worst <= at["crt_normal_s"] else ("delayed" if worst <= at["crt_delayed_s"] else "very delayed")
    return ["capillary refill %.1f s (%s%s)" % (worst, word, (" at " + where) if where else "")]


def _gcs(p) -> list:
    n = p.neuro
    total = n.gcs_e + n.gcs_v + n.gcs_m
    e = "NT" if n.gcs_e_nt else str(n.gcs_e)
    v = ("T" if n.gcs_v_t else str(n.gcs_v))
    m = "NT" if n.gcs_m_nt else str(n.gcs_m)
    return ["GCS %d (E%s V%s M%s), %s, AVPU %s" % (
        total, e, v, m, L.consciousness(n.level), L.avpu(n.avpu))]


def _pupils(p) -> list:
    n = p.neuro
    if not n.eyes:
        return ["pupils: not assessable"]
    out = []
    for i, e in enumerate(n.eyes):
        side = "left" if i == 0 else "right"
        react = "reactive" if e.light_reflex > 0.3 else ("sluggish" if e.light_reflex > 0.1 else "fixed")
        out.append("%s pupil %.1f mm, %s%s" % (
            side, e.pupil_mm, react, "" if e.consensual else ", no consensual"))
    return out


def _breath(p, at) -> list:
    r = p.resp
    out = []
    for i, lung in enumerate(r.lungs):
        side = "left" if i == 0 else "right"
        if lung.breath_sounds < at["breath_absent"]:
            q = "absent"
        elif lung.breath_sounds < at["breath_diminished"]:
            q = "diminished"
        else:
            q = "clear"
        extra = ""
        if lung.contusion > 0.3 or lung.aspiration > 0.3:
            extra = ", crackles"
        out.append("%s breath sounds: %s%s" % (side, q, extra))
    if r.tracheal_dev > 0.3:
        out.append("trachea deviated")
    return out


def _palpation(p) -> list:
    out = []
    if p.pain.top_region:
        out.append("tenderness over %s" % p.pain.top_region.replace("_", " "))
    crepitus = []
    deformity = []
    for sid in sorted(p.body.touched_ids):
        s = p.body.structures.get(sid)
        if s is None or s.kind != "bone":
            continue
        if getattr(s, "fracture", 0) > 0:
            if s.open or getattr(s, "displacement_mm", 0.0) > 5.0:
                deformity.append(s.name)
            crepitus.append(s.name)
    for i, lung in enumerate(p.resp.lungs):
        if lung.rib_fx > 0:
            crepitus.append("ribs " + ("left" if i == 0 else "right"))
    if crepitus:
        out.append("crepitus: " + ", ".join(crepitus[:4]))
    if deformity:
        out.append("deformity: " + ", ".join(deformity[:4]))
    if not out:
        out.append("no tenderness, crepitus or deformity")
    return out


def _oculocephalic(p) -> list:
    n = p.neuro
    if n.arousal > 0.5:
        return ["oculocephalic: patient awake, not tested"]
    if not n.eyes:
        return ["oculocephalic: not assessable"]
    intact = n.eyes[0].conjugate and n.eyes[0].light_reflex > 0.1
    return ["oculocephalic (doll's eyes): %s" % ("intact" if intact else "absent (brainstem)")]


def _log_roll(p) -> list:
    out = ["log-roll performed"]
    back = []
    for wd in p.wounds:
        if wd.region.endswith("_post") or "back" in wd.region or "spine" in wd.region:
            back.append("%s wound at %s" % (wd.kind, wd.region))
    if back:
        out.extend(back)
    else:
        out.append("no posterior wounds found")
    if p.flags.get("unstable_spine", 0.0) > 0.5 and p.flags.get("smr", 0.0) < 0.5:
        out.append("WARNING: rolled without spinal motion restriction")
    return out
