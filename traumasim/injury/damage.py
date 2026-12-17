"""Translate structure damage into physiological consequences: bleed sites, fractures,
pleural injuries, brain and cord damage, nerve conduction loss, wounds."""
from __future__ import annotations

import math

from traumasim.anatomy.graph import mark
from traumasim.anatomy.structures import DamageRecord
from traumasim.core.enums import Fracture, CordInjury
from traumasim.core.patient import BleedSite, Wound

BRAIN_SPACE = {0: 0, 1: 1, 2: 0, 3: 1, 4: 0, 5: 2, 6: 2, 7: 2, 8: 2, 9: 2, 10: 2}
LIMB_OF_REGION = {"arm": "arm", "upper_arm": "arm", "forearm": "arm", "hand": "arm", "shoulder": "arm",
                  "axilla": "arm", "elbow": "arm", "thigh": "leg", "leg": "leg", "foot": "leg",
                  "knee": "leg", "ankle": "leg", "groin": "leg", "hip": "leg"}


def side_of_x(x: float) -> str:
    return "L" if x >= 0.0 else "R"


def region_base(region: str) -> str:
    if region.endswith("_L") or region.endswith("_R"):
        return region[:-2]
    return region


def limb_of(region: str) -> str:
    base = region_base(region)
    lb = LIMB_OF_REGION.get(base, "")
    if lb == "":
        return ""
    side = region[-1] if region.endswith("_L") or region.endswith("_R") else ""
    if side == "":
        return ""
    return lb + "_" + side


def record(p, s, t: float, injury_id: int, mech: str, amount: float, note: str) -> None:
    s.damage.append(DamageRecord(t, injury_id, mech, amount, note))
    s.integrity = max(0.0, s.integrity - amount)
    mark(p, s)


def circ_index(data, comp: str, vtype: str) -> int:
    ci = data.circ
    if comp in ci.index:
        return ci.index[comp]
    suffix = "_bed" if vtype == "artery" else "_ven"
    if comp + suffix in ci.index:
        return ci.index[comp + suffix]
    return ci.index.get("trunk_bed", 0)


def add_bleed(p, data, src: str, comp_idx: int, dest: str, g: float, character: str,
              compressible: str, pfrac: float, injury_id: int, wound_id: int, region: str,
              pos_y: float, cap_ml: float, spasm: float, retract: float, t: float) -> BleedSite:
    # merge with an existing site from the same source and destination
    for b in p.bleeds:
        if b.source_structure == src and b.destination == dest and b.active:
            b.hole_conductance = max(b.hole_conductance, g)
            if cap_ml > 0.0:
                b.cap_ml = max(b.cap_ml, cap_ml)
            return b
    b = BleedSite()
    b.id = p.new_id()
    b.injury_id = injury_id
    b.source_structure = src
    b.compartment_from = comp_idx
    b.destination = dest
    b.hole_conductance = g
    b.character = character
    b.compressibility = compressible
    b.pressure_frac = pfrac
    b.spasm = spasm
    b.retract = retract
    b.cap_ml = cap_ml
    b.wound_id = wound_id
    b.region = region
    b.limb = limb_of(region)
    b.pos_y = pos_y
    b.t = t
    p.bleeds.append(b)
    if wound_id >= 0:
        for w in p.wounds:
            if w.id == wound_id and b.id not in w.bleed_site_ids:
                w.bleed_site_ids.append(b.id)
    if p.coag.first_injury_t < 0.0:
        p.coag.first_injury_t = t
    return b


def vessel_destination(data, sd: dict, x: float, external_ok: bool) -> str:
    bt = data.t("injury/bleeding")
    sid = sd["id"]
    base_id = sid[:-2] if sid.endswith("_L") or sid.endswith("_R") else sid
    if base_id in bt["intracranial_vessels"]:
        return "intracranial:" + bt["intracranial_vessels"][base_id] + ":" + ("0" if x >= 0 else "1")
    if base_id in bt["splanchnic_vessels_peritoneal"]:
        return "peritoneal"
    reg = region_base(sd.get("region", ""))
    dest = bt["region_destination"].get(reg, "external")
    if dest == "pleural":
        return "pleural_" + side_of_x(x)
    if dest == "external" and not external_ok:
        lb = limb_of(sd.get("region", ""))
        return "tissue:" + (lb if lb else reg)
    if dest == "intracranial":
        return "intracranial:iph:" + ("0" if x >= 0 else "1")
    return dest


def damage_vessel(p, data, sid: str, lumen: float, transected: bool, injury_id: int, wound_id: int,
                  x: float, y: float, external_ok: bool, mech: str, t: float) -> str:
    s = p.body.structures.get(sid)
    if s is None:
        return ""
    sd = data.structure_defs[sid]
    bt = data.t("injury/bleeding")
    s.lumen_damage = min(1.0, max(s.lumen_damage, lumen))
    if transected:
        s.transected = True
        s.lumen_damage = 1.0
    record(p, s, t, injury_id, mech, lumen, "transected" if transected else "laceration %d%%" % int(lumen * 100))
    d = s.diameter_mm
    area = math.pi * d * d / 4.0
    if s.transected:
        g = bt["vessel_g_per_mm2"] * area
        spasm = bt["transection_spasm"]
        retract = 2.0
    else:
        g = bt["vessel_g_per_mm2"] * area * min(1.0, s.lumen_damage * 1.5)
        spasm = bt["partial_laceration_spasm"]
        retract = 1.0
    if s.vtype == "vein":
        g *= bt["venous_g_mult"]
    comp = circ_index(data, s.compartment_id, s.vtype)
    dest = vessel_destination(data, sd, x, external_ok)
    char = "arterial" if s.vtype == "artery" else "venous"
    add_bleed(p, data, sid, comp, dest, g, char, s.compressible, s.pressure_frac, injury_id, wound_id,
              s.region, y, 0.0, spasm, retract, t)
    return "%s %s" % (s.name, "transected" if s.transected else "lacerated")


def fracture_bone(p, data, sid: str, kind: int, open_fx: bool, injury_id: int, wound_id: int,
                  mech: str, t: float, rng) -> str:
    s = p.body.structures.get(sid)
    if s is None:
        return ""
    bt = data.t("injury/bleeding")
    if kind <= s.fracture and not (open_fx and not s.open):
        return ""
    s.fracture = max(s.fracture, kind)
    s.open = s.open or open_fx
    s.stable = kind < Fracture.COMMINUTED and not s.group.startswith("spine")
    if s.group.startswith("spine"):
        s.stable = kind < Fracture.SIMPLE
    if kind >= Fracture.SIMPLE:
        s.displacement_mm = max(s.displacement_mm, rng.range(2.0, 15.0) * (1.5 if kind == Fracture.COMMINUTED else 1.0))
        s.angulation_deg = max(s.angulation_deg, rng.range(0.0, 25.0) * (1.5 if kind == Fracture.COMMINUTED else 1.0))
    record(p, s, t, injury_id, mech, 0.3 if kind == Fracture.INCOMPLETE else (0.6 if kind == Fracture.SIMPLE else 0.85),
           ["", "incomplete", "simple", "comminuted"][kind] + (" open" if open_fx else "") + " fracture")
    if s.bleed_capacity_ml > 0.0 and kind >= Fracture.SIMPLE:
        g = bt["fracture_g"]["comminuted" if kind == Fracture.COMMINUTED else "simple"]
        if open_fx:
            g *= bt["fracture_g"]["open_mult"]
        lb = limb_of(s.region)
        reg = region_base(s.region)
        dest = "tissue:" + (lb if lb else reg)
        if reg == "pelvis":
            dest = "pelvic"
        if reg == "chest" and s.group == "rib":
            dest = "tissue:chest"
        comp = data.circ.index.get((lb if lb else "trunk") + "_bed", data.circ.index.get("trunk_bed", 0))
        cap = s.bleed_capacity_ml
        if open_fx:
            dest_e = "external"
            add_bleed(p, data, sid, comp, dest_e, g * 0.5, "venous", "yes", 0.35, injury_id, wound_id,
                      s.region, 0.0, cap * 0.5, 0.0, 1.0, t)
        add_bleed(p, data, sid, comp, dest, g, "venous", "no", 0.35, injury_id, -1, s.region, 0.0, cap,
                  0.0, 1.0, t)
    if s.group == "rib":
        side = 0 if s.side == "L" else 1
        p.resp.lungs[side].rib_fx += 1
    if s.group.startswith("spine") and kind >= Fracture.SIMPLE:
        p.flags["unstable_spine"] = 1.0
        # A displaced or comminuted vertebra drives bone into the spinal canal and injures the cord
        # it encases (secondary mechanical cord injury), proportional to how far it has displaced
        # toward the canal; a comminuted burst adds retropulsed-fragment injury. Without this a
        # shattered cervical vertebra left the cord nearly intact, so a casualty with a blown-apart
        # neck kept full limb power and stayed on their feet.
        cord_sid = "cord_" + s.id[5:] if s.id.startswith("vert_") else ""
        if cord_sid and cord_sid in p.body.structures:
            vc = bt["vertebral_cord"]
            base = vc["comminuted_base"] if kind >= Fracture.COMMINUTED else vc["simple_base"]
            cd = base + vc["disp_gain"] * min(1.0, s.displacement_mm / vc["canal_mm"])
            if cd > 0.0:
                damage_cord(p, data, cord_sid, min(1.0, cd), injury_id, mech, t)
    if s.group == "skull" and kind >= Fracture.SIMPLE:
        p.flags["skull_fx"] = 1.0
    return "%s %s fracture" % (s.name, ["", "incomplete", "simple", "comminuted"][kind])


def organ_grade(dmg: float) -> int:
    g = 1 + int(dmg * 4.0 + 0.5)
    return 5 if g > 5 else (1 if g < 1 else g)


def damage_organ(p, data, sid: str, dmg: float, injury_id: int, wound_id: int, x: float, y: float,
                 mech: str, t: float, rng, penetrating: bool) -> str:
    s = p.body.structures.get(sid)
    if s is None or dmg <= 0.01:
        return ""
    bt = data.t("injury/bleeding")
    grade = organ_grade(dmg * s.vulnerability)
    if grade <= s.injury_grade:
        return ""
    s.injury_grade = grade
    record(p, s, t, injury_id, mech, min(1.0, dmg), "grade %d injury" % grade)
    ot = s.organ_type
    msg = "%s injury (grade %d)" % (s.name, grade)
    if ot == "lung":
        side = 0 if s.side == "L" else 1
        lung = p.resp.lungs[side]
        pl = p.resp.pleura[side]
        lung.contusion = min(1.0, lung.contusion + 0.15 * grade)
        leak = 10.0 * grade
        pl.leak_ml_per_breath = max(pl.leak_ml_per_breath, leak)
        if rng.uniform() < data.t("injury/thoracic")["tension_probability"] * (1.0 if penetrating else 0.6):
            pl.one_way = True
        comp = data.circ.index["pulm_art"]
        g = bt["organ_g_by_grade"]["lung"][grade]
        add_bleed(p, data, sid, comp, "pleural_" + s.side, g, "venous", "no", 1.0, injury_id, -1,
                  s.region, y, 0.0, 0.0, 1.0, t)
        return msg
    if ot == "heart":
        comp = data.circ.index["heart"]
        g = bt["organ_g_by_grade"]["heart"][grade]
        dest = "pericardial"
        if penetrating and grade >= 4 and rng.uniform() < 0.5:
            dest = "pleural_" + side_of_x(x)
        add_bleed(p, data, sid, comp, dest, g, "arterial", "no", 0.75, injury_id, -1, "chest", y, 0.0,
                  0.0, 1.0, t)
        p.cv.myocardial_injury = min(1.0, p.cv.myocardial_injury + 0.1 * grade)
        return msg
    if ot == "pericardium":
        p.flags["pericardial_hole"] = max(p.flags.get("pericardial_hole", 0.0), dmg)
        return ""
    if ot == "airway":
        p.resp.obs_blood = min(1.0, p.resp.obs_blood + 0.1 * grade)
        p.resp.obs_trauma = min(1.0, p.resp.obs_trauma + 0.08 * grade)
        if sid.startswith("main_bronchus"):
            # Scaled by grade, as the lung's own leak is. A flat 60 mL/breath gave a
            # grade-1 contusion reached only by the temporary cavity the same air leak as
            # a transected bronchus, so a paramedian chest wound tensioned to 24 mmHg and
            # killed in 3.5 min instead of the 10-40 min such a wound actually takes.
            side = 0 if s.side == "L" else 1
            leak = bt["main_bronchus_leak_per_grade"] * grade
            pl = p.resp.pleura[side]
            if leak > pl.leak_ml_per_breath:
                pl.leak_ml_per_breath = leak
        return msg
    if ot in ("muscle",) and sid == "diaphragm":
        p.flags["diaphragm_injury"] = 1.0
        return msg
    gtab = bt["organ_g_by_grade"].get(ot)
    if gtab is None:
        return msg
    g = gtab[grade]
    src = bt["organ_source"].get(ot, "trunk_bed")
    comp = data.circ.index.get(src, data.circ.index.get("trunk_bed", 0))
    dest = s.bleeds_into
    if dest.startswith("tissue:") or dest in ("peritoneal", "retroperitoneal", "pelvic", "pericardial"):
        pass
    elif dest.startswith("pleural"):
        pass
    else:
        dest = "peritoneal"
    char = bt["organ_character"].get(ot, "mixed")
    pfrac = 1.0 if src.endswith("_bed") else 1.0
    add_bleed(p, data, sid, comp, dest, g, char, "no", pfrac, injury_id, -1, s.region, y, 0.0, 0.0, 1.0, t)
    if ot == "kidney":
        p.flags["hematuria"] = 1.0
    if ot in ("bowel", "stomach"):
        p.flags["bowel_perforation"] = 1.0
    return msg


def damage_nerve(p, sid: str, loss: float, injury_id: int, mech: str, t: float) -> str:
    s = p.body.structures.get(sid)
    if s is None or loss <= 0.01:
        return ""
    s.conduction = max(0.0, s.conduction * (1.0 - min(1.0, loss)))
    record(p, s, t, injury_id, mech, loss, "conduction %d%%" % int(s.conduction * 100))
    p.neuro.cord_dirty = True
    if s.nerve_type == "sympathetic_chain":
        idx = 0 if s.side == "L" else 1
        p.neuro.horner[idx] = max(p.neuro.horner[idx], 1.0 - s.conduction)
    return "%s injury (conduction %d%%)" % (s.name, int(s.conduction * 100))


def damage_cord(p, data, sid: str, dmg: float, injury_id: int, mech: str, t: float) -> str:
    s = p.body.structures.get(sid)
    if s is None or dmg <= 0.01:
        return ""
    s.cord_integrity = max(0.0, s.cord_integrity - dmg)
    s.injury = CordInjury.COMPLETE if s.cord_integrity < 0.2 else CordInjury.INCOMPLETE
    s.edema = min(1.0, s.edema + 0.3 * dmg)
    # Spinal shock: an acute cord injury abolishes conduction below it far more completely than the
    # residual deficit, and the flaccid areflexic phase lasts hours to days before any of it comes
    # back (Ditunno 2004). Without it the engine jumped straight to the recovered deficit, so a
    # casualty with a half-destroyed cervical cord kept enough leg power to stand on.
    ct = data.t("physiology/cord")
    sh = dmg / ct["shock_full_dmg"]
    if sh > 1.0:
        sh = 1.0
    if sh > s.shock:
        s.shock = sh
    if s.shock > p.neuro.cord_shock:
        p.neuro.cord_shock = s.shock
    record(p, s, t, injury_id, mech, dmg, "cord %s" % ("complete" if s.injury == CordInjury.COMPLETE else "incomplete"))
    update_cord_summary(p)
    p.neuro.cord_dirty = True
    return "spinal cord %s injury (%s)" % (s.level, "complete" if s.injury == CordInjury.COMPLETE else "incomplete")


def update_cord_summary(p) -> None:
    n = p.neuro
    n.cord_level_complete = 99
    n.cord_level_any = 99
    for sid in p.body.structures:
        s = p.body.structures[sid]
        if s.kind != "spinal_segment":
            continue
        if s.injury == CordInjury.COMPLETE and s.level_index < n.cord_level_complete:
            n.cord_level_complete = s.level_index
        if s.injury != CordInjury.NONE and s.level_index < n.cord_level_any:
            n.cord_level_any = s.level_index


def damage_brain(p, data, idx: int, dmg: float, injury_id: int, penetrating: bool, t: float) -> str:
    r = p.neuro.regions[idx]
    r.damage_irreversible = min(1.0, r.damage_irreversible + 0.6 * dmg)
    r.contusion = min(1.0, r.contusion + dmg)
    r.edema_ml += 15.0 * dmg
    space = BRAIN_SPACE[idx]
    if penetrating:
        add_intracranial_source(p, data, "parenchymal_vessels_" + r.id, "iph", space,
                                data.t("injury/bleeding")["brain_parenchymal_g"] * dmg, "arterial", injury_id, t)
    p.neuro.tbi_severity = min(1.0, p.neuro.tbi_severity + 0.5 * dmg)
    p.neuro.autoreg_impair = min(1.0, p.neuro.autoreg_impair + 0.5 * dmg)
    return "brain injury: %s" % r.id.replace("brain_", "").replace("_", " ")


def add_intracranial_source(p, data, src: str, kind: str, space: int, g: float, character: str,
                            injury_id: int, t: float) -> BleedSite:
    """A bleeding source inside the skull that is not a named vessel (bridging veins,
    contused parenchyma). It drains the brain bed so the volume stays in the ledger."""
    comp = data.circ.index["brain_bed"]
    return add_bleed(p, data, src, comp, "intracranial:%s:%d" % (kind, space), g, character, "no", 1.0,
                     injury_id, -1, "head", 1.65, 0.0, 0.0, 1.0, t)


def damage_muscle(p, data, sid: str, dmg: float, vol_ml: float, injury_id: int, wound_id: int,
                  y: float, external_ok: bool, mech: str, t: float) -> None:
    s = p.body.structures.get(sid)
    if s is None or dmg <= 0.01:
        return
    # Muscle is destroyed by the volume the tract takes out of it, not wholesale: a bullet
    # through a thigh leaves a tunnel of dead muscle a few per cent of the compartment, and
    # the casualty limps. Recording the raw damage fraction wrote off the whole compartment
    # for any hit at all -- a .22 and a stab both destroyed the entire quadriceps.
    sd = data.structure_defs.get(sid, {})
    cap = float(sd.get("volume_ml", 0.0))
    bt0 = data.t("injury/bleeding")
    lost = vol_ml * bt0["muscle_devitalised_mult"]
    frac = lost / cap if cap > 0.0 else 1.0
    if frac > 1.0:
        frac = 1.0
    amount = dmg * frac
    if amount > 1.0:
        amount = 1.0
    if amount > 0.0:
        record(p, s, t, injury_id, mech, amount, "muscle damage")
    s.excess_volume_ml += 20.0 * dmg
    bt = data.t("injury/bleeding")
    g = min(bt["capillary_g_max"], bt["capillary_g_per_ml_tissue"] * vol_ml + 0.002 * dmg)
    lb = s.limb if s.limb else "trunk"
    comp = data.circ.index.get(lb + "_bed", data.circ.index.get("trunk_bed", 0))
    dest = "external" if external_ok else "tissue:" + lb
    add_bleed(p, data, sid, comp, dest, g, "capillary", "yes", 0.3, injury_id, wound_id, s.region, y, 0.0,
              0.0, 1.0, t)


def new_wound(p, injury_id: int, x: float, y: float, z: float, nx: float, ny: float, nz: float,
              region: str, kind: str, size_mm: float, mech: str, t: float) -> Wound:
    w = Wound()
    w.id = p.new_id()
    w.injury_id = injury_id
    w.px, w.py, w.pz = x, y, z
    w.nx, w.ny, w.nz = nx, ny, nz
    w.region = region
    w.kind = kind
    w.size_mm = size_mm
    w.mechanism = mech
    w.t = t
    p.wounds.append(w)
    return w


def skin_region_for(data, seg_id: str, x: float, y: float, z: float) -> str:
    for h in data.hull:
        if h["id"] != seg_id:
            continue
        c = h["capsules"][0]
        cz = 0.5 * (c.az + c.bz)
        if "bottom" in h and y < min(c.ay, c.by) - 0.02:
            return h["bottom"]
        if "split_y" in h and y > h["split_y"] + 0.05:
            return h.get("upper", h["front"])
        return h["front"] if z >= cz else h["back"]
    return "chest"
