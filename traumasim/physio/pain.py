"""Nociception and perceived pain (spec 11.3).

Raw nociceptive drive is summed from injured structures (fractures, wounds, burns, organ
and muscle-compartment injury) and from limb ischemia. Each source is gated by the spinal
level that carries it: a complete cord lesion above the source abolishes its pain
(cranial sources, dermatome -1, bypass the cord). Perceived pain is that drive scaled by
the level of consciousness, amplified by anxiety and movement/handling, and reduced by
analgesia and dissociation. Pain expression (grimace, guarding, vocalisation) needs facial
nerve function and some arousal, and is lost under paralysis or deep coma.

No RNG, I/O or wall-clock; recomputed each slow step. Sources are read from the body graph
(only `touched` structures are scanned) and the limb list, so cost scales with injuries.
"""
from __future__ import annotations

import math

from traumasim.core.enums import Fracture
from traumasim.injury.damage import region_base


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def _dermatome(pt: dict, region: str) -> int:
    rb = region_base(region)
    d = pt["region_dermatome"]
    if rb in d:
        return d[rb]
    return -1


def _cord_gate(p, idx: int) -> float:
    """Fraction of nociception from dermatome `idx` that reaches the brain."""
    if idx < 0:
        return 1.0
    cum = p.neuro.cord_cum
    if not cum:
        return 1.0
    if idx > 29:
        idx = 29
    return cum[idx]


def _compress(x: float, per: dict) -> float:
    """Map unbounded nociceptive drive onto the bounded 0-1 perceived scale.

    Drive spans more than three decades (0.05 for an abrasion, 1.1 for a stab, 4.5 for a
    rifle round through the chest, 120 for a 40% burn), so a hard clamp at 1.0 made five of
    ten canonical injuries report identical maximal pain: nothing separated a painful wound
    from an agonising one, and an opioid had to chew through 4.6x of headroom before the
    number moved at all, which is no titration target. Below the knee the scale is linear
    (minor injuries are unchanged); above it, drive is compressed logarithmically -- the
    Weber-Fechner form -- so ordering survives all the way to the top of the range."""
    t = per["perceived_knee"]
    if x <= t:
        return x if x > 0.0 else 0.0
    c = per["perceived_log_c"]
    xmax = per["perceived_drive_max"]
    if x >= xmax:
        return 1.0
    span = math.log(1.0 + (xmax - t) / c)
    return t + (1.0 - t) * math.log(1.0 + (x - t) / c) / span


def step(p, w, dt: float) -> None:
    pt = w.data.t("physiology/pain")
    pain = p.pain
    by = pain.by_region
    by.clear()
    fr = pt["fracture"]
    wn = pt["wound"]
    bn = pt["burn"]
    org = pt["organ"]
    comp = pt["compartment"]
    longset = pt["long_bones"]
    total = 0.0
    top_v = 0.0
    top_r = ""
    hand = p.handling
    move_frac = pt["fracture"]["movement_gain"] * hand
    # structural sources: scan only injured ("touched") structures
    # sorted so the sum order is identical for a live and a restored patient
    structs = p.body.structures
    for sid in sorted(p.body.touched_ids):
        s = structs.get(sid)
        if s is None:
            continue
        kind = s.kind
        raw = 0.0
        if kind == "bone":
            if s.fracture >= Fracture.SIMPLE:
                base = fr["comminuted"] if s.fracture >= Fracture.COMMINUTED else fr["simple"]
                if s.open:
                    base += fr["open_add"]
                base += fr["displacement_per_mm"] * s.displacement_mm
                for ln in longset:
                    if ln in s.id:
                        base *= fr["long_bone_mult"]
                        break
                if "pelvis" in s.id or "sacr" in s.id:
                    base *= fr["pelvis_mult"]
                elif s.group.startswith("spine") or s.id.startswith("vert"):
                    base *= fr["spine_mult"]
                raw = base * (1.0 + move_frac)
        elif kind == "skin":
            if s.burn_depth >= 1:
                area = s.tbsa_frac * s.burn_frac * 100.0
                if s.burn_depth == 1:
                    braw = bn["superficial_per_tbsa"] * area
                elif s.burn_depth == 2:
                    braw = (bn["partial_per_tbsa"] if s.burn_omega < 1.0 else bn["deep_partial_per_tbsa"]) * area
                else:
                    braw = bn["full_margin_per_tbsa"] * area
                # cooling a fresh burn quiets the nociceptors (dressing/running water)
                raw += braw * (1.0 - p.flags.get("burn_cooling", 0.0))
            if s.contusions > 0.0:
                raw += wn["laceration"] * 0.4 * s.contusions * (1.0 + 0.5 * move_frac)
            if s.abrasion > 0.0:
                raw += wn["abrasion_per_frac"] * s.abrasion
        elif kind == "organ":
            if s.injury_grade > 0:
                raw = org["per_grade"] * s.injury_grade
        elif kind == "muscle_compartment":
            cpp = p.cv.dbp - s.pressure_mmhg
            if cpp < comp["onset_mmhg"]:
                raw += comp["max"] * _clamp01((comp["onset_mmhg"] - cpp) / comp["scale_mmhg"])
            raw += comp["necrosis_gain"] * s.necrosis
            raw *= 1.0 + 0.5 * move_frac
        if raw <= 0.0:
            continue
        g = _cord_gate(p, _dermatome(pt, s.region))
        raw *= g
        total += raw
        rb = region_base(s.region) if s.region else sid
        v = by.get(rb, 0.0) + raw
        by[rb] = v
        if v > top_v:
            top_v = v
            top_r = rb
    # open wounds (lacerations, avulsions, amputations) by size
    for wd in p.wounds:
        base = wn.get(wd.kind, wn["laceration"])
        base += wn["per_mm"] * wd.size_mm
        if wd.mechanism == "crush":
            base += wn["crush"]
        base *= 1.0 + 0.5 * move_frac
        g = _cord_gate(p, _dermatome(pt, wd.region))
        base *= g
        total += base
        rb = region_base(wd.region) if wd.region else "wound"
        v = by.get(rb, 0.0) + base
        by[rb] = v
        if v > top_v:
            top_v = v
            top_r = rb
    # limb muscle ischemia (ischemic rest pain, abolished once the limb is anaesthetic)
    isc = pt["ischemia"]
    names = ("arm_L", "arm_R", "leg_L", "leg_R")
    for li in range(len(p.limbs)):
        lb = p.limbs[li]
        if lb.ischemia_min > isc["onset_min"] and lb.nerve > 0.2:
            v = isc["max"] * _clamp01((lb.ischemia_min - isc["onset_min"]) / isc["scale_min"]) * lb.nerve
            g = _cord_gate(p, _dermatome(pt, names[li]))
            v *= g
            total += v
            rb = names[li]
            cur = by.get(rb, 0.0) + v
            by[rb] = cur
            if cur > top_v:
                top_v = cur
                top_r = rb
    # rib fractures: pleuritic pain already drives splinting; count it here too
    rib = p.resp.lungs[0].rib_fx + p.resp.lungs[1].rib_fx if p.resp.lungs else 0
    if rib > 0:
        v = pt["visceral"]["pleuritic_per_rib"] * rib
        total += v
        by["chest"] = by.get("chest", 0.0) + v
        if by["chest"] > top_v:
            top_v = by["chest"]
            top_r = "chest"
    pain.input = total
    pain.top_region = top_r
    # perception: consciousness gate, anxiety amplification, analgesia and dissociation
    per = pt["perception"]
    n = p.neuro
    gate = _clamp01((n.arousal - per["arousal_gate_low"]) / (per["arousal_gate_full"] - per["arousal_gate_low"]))
    gate *= (1.0 - per["awareness_weight"]) + per["awareness_weight"] * n.awareness
    fx = p.pharm.effects
    analg = fx.get("analgesia", 0.0)
    dissoc = fx.get("dissociation", 0.0)
    # Analgesia, dissociation and anxiety act on the signal, so they scale the drive; the
    # consciousness gate acts on perception, so it scales the result.
    drive = total * per["input_to_perceived"]
    drive *= 1.0 - analg
    if dissoc > 0.0:
        drive *= per["dissociation_floor"] + (1.0 - per["dissociation_floor"]) * (1.0 - dissoc)
    drive *= 1.0 + per["anxiety_gain"] * p.autonomic.anxiety
    # Nociception is the signal arriving at the brainstem: it drives the sympathetic
    # response whether or not the casualty is awake enough to report it, which is why an
    # anaesthetised patient still becomes tachycardic at incision and why opioids, not
    # hypnotics, blunt that. Perceived pain is nociception that reaches a conscious brain.
    noci = _compress(drive, per)
    if noci > per["perceived_max"]:
        noci = per["perceived_max"]
    tgt = noci * gate
    a = 1.0 - math.exp(-dt / per["tau_s"])
    pain.nociception = pain.nociception + (noci - pain.nociception) * a
    pain.prev_perceived = pain.perceived
    pain.perceived = pain.perceived + (tgt - pain.perceived) * a
    pain.analgesia = analg
    pain.movement = move_frac
    # expression: grimace and vocalisation; needs facial nerve and arousal, lost if paralysed
    ex = pt["expression"]
    cn7 = 1.0
    face = p.body.structures.get("cn7_L")
    if face is not None:
        cn7 = face.conduction
    par = fx.get("paralysis", 0.0)
    if n.arousal < ex["arousal_min"] or par >= ex["paralysis_block"] or cn7 < ex["face_cn7_min"]:
        expr = 0.0
    else:
        expr = pain.perceived * _clamp01((n.arousal - ex["arousal_min"]) / 0.4) * cn7
    pain.expression = _clamp01(expr) * ex["max"]
