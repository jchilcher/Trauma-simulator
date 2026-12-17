"""Blunt trauma, falls, crush, traumatic amputation, head kinematics (spec 12.3, 10.5)."""
from __future__ import annotations

import math

from traumasim.core.enums import Fracture
from traumasim.core.units import G
from traumasim.injury import damage as D
from traumasim.injury.tracks import hull_segment_at
from traumasim.anatomy.graph import mark

CORD_FOR_VERT = {"C1": "C1", "C2": "C2", "C3": "C3", "C4": "C5", "C5": "C6", "C6": "C7", "C7": "C8",
                 "T1": "T2", "T2": "T3", "T3": "T4", "T4": "T6", "T5": "T7", "T6": "T8", "T7": "T9",
                 "T8": "T11", "T9": "T12", "T10": "L1", "T11": "L3", "T12": "L5", "L1": "S2"}


def p_lognormal(f: float, f50: float, lnsd: float) -> float:
    if f <= 0.0:
        return 0.0
    z = math.log(f / f50) / lnsd
    if z > 20.0:
        return 1.0
    if z < -20.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-1.702 * z))


def bone_strength(p) -> float:
    a = p.demographics.age
    s = 1.0 - 0.008 * max(0.0, a - 40.0)
    if p.demographics.sex == 1:
        s *= 0.9
    return s


def head_kinematics(p, data, a_peak_g: float, pulse_ms: float, rot_rad_s2: float, side: int,
                    temporal: bool, injury_id: int, t: float, msgs: list[str]) -> None:
    hk = data.t("injury/blunt")["head_kinematics"]
    rng = p.rng.injury
    n = p.neuro
    tau = pulse_ms / 1000.0
    a_avg = a_peak_g * 2.0 / math.pi
    hic = tau * a_avg ** 2.5
    if tau > 0.015:
        hic = 0.015 * a_avg ** 2.5
    n.hic15 = max(n.hic15, hic)
    pc = max(_normcdf((a_peak_g - hk["concussion_g50"]) / hk["concussion_g_sd"]),
             _normcdf((rot_rad_s2 - hk["concussion_rot50"]) / hk["concussion_rot_sd"]))
    if rng.uniform() < pc:
        sev = min(1.0, 0.3 + 0.7 * pc * rng.range(0.5, 1.0))
        n.concussion = max(n.concussion, sev)
        n.loc_s = max(n.loc_s, sev * rng.range(20.0, 180.0))
        n.amnesia = True
        msgs.append("concussion (LOC ~%ds)" % int(n.loc_s))
    if rng.uniform() < _normcdf((rot_rad_s2 - hk["dai_rot50"]) / hk["dai_rot_sd"]):
        sev = rng.range(0.4, 0.9)
        n.dai = max(n.dai, sev)
        n.tbi_severity = max(n.tbi_severity, sev)
        n.autoreg_impair = max(n.autoreg_impair, 0.6 * sev)
        for i in range(len(n.regions)):
            n.regions[i].edema_ml += 4.0 * sev
        msgs.append("diffuse axonal injury")
    p_skull = _normcdf((hic - hk["skull_hic50"]) / hk["skull_hic_sd"])
    skull_fx = rng.uniform() < p_skull
    sidc = "L" if side == 0 else "R"
    if skull_fx:
        bone = ("temporal_" + sidc) if temporal else ("parietal_" + sidc)
        m = D.fracture_bone(p, data, bone, Fracture.SIMPLE, False, injury_id, -1, "blunt", t, rng)
        if m:
            msgs.append(m)
        if temporal and rng.uniform() < hk["epidural_given_temporal_fx"]:
            msgs.append(D.damage_vessel(p, data, "middle_meningeal_" + sidc, 0.5, False, injury_id, -1,
                                        0.05 if side == 0 else -0.05, 1.65, False, "blunt", t))
        if rng.uniform() < 0.15:
            p.flags["basilar_skull_fx"] = 1.0
            p.flags["basilar_skull_fx_t"] = t
            msgs.append("basilar skull fracture")
    if hic > hk["contusion_hic50"] * 0.6 and rng.uniform() < _normcdf((hic - hk["contusion_hic50"]) / 400.0):
        coup = 0 if side == 0 else 1
        D.damage_brain(p, data, coup, rng.range(0.15, 0.45), injury_id, False, t)
        D.damage_brain(p, data, 1 - coup, rng.range(0.05, 0.25), injury_id, False, t)
        n.regions[coup].excitability = max(n.regions[coup].excitability, 0.4)
        msgs.append("cortical contusion (coup/contrecoup)")
    if rng.uniform() < _normcdf((rot_rad_s2 - hk["subdural_rot50"]) / hk["subdural_rot_sd"]):
        sp = side if rng.uniform() < 0.6 else 1 - side
        g = data.t("injury/bleeding")["bridging_vein_g"] * rng.range(0.3, 1.0)
        D.add_intracranial_source(p, data, "bridging_veins_" + ("L" if sp == 0 else "R"), "subdural", sp, g,
                                  "venous", injury_id, t)
        msgs.append("acute subdural hematoma (bridging vein)")


def _normcdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def fracture_by_force(p, data, sid: str, f_kn: float, f50: float, lnsd: float, mode: str,
                      injury_id: int, t: float, msgs: list[str]) -> bool:
    rng = p.rng.injury
    f50e = f50 * bone_strength(p)
    pr = p_lognormal(f_kn, f50e, lnsd)
    if rng.uniform() >= pr:
        return False
    kind = Fracture.COMMINUTED if (mode in ("comminuted", "burst") and f_kn > f50e * 1.3) else Fracture.SIMPLE
    if mode == "burst":
        kind = Fracture.COMMINUTED if f_kn > f50e * 1.2 else Fracture.SIMPLE
    m = D.fracture_bone(p, data, sid, kind, False, injury_id, -1, "blunt", t, rng)
    if m:
        msgs.append(m)
    if mode == "burst" and sid.startswith("vert_"):
        lv = sid[5:]
        cord = CORD_FOR_VERT.get(lv, "")
        pc = 0.12 if kind == Fracture.SIMPLE else 0.35
        if lv.startswith("C"):
            pc *= 1.6
        if cord and rng.uniform() < pc:
            dmg = rng.range(0.3, 1.0)
            msgs.append(D.damage_cord(p, data, "cord_" + cord, dmg, injury_id, "blunt", t))
    return True


def rib_fractures(p, data, side: str, center_rib: int, n: int, double: bool, injury_id: int, t: float,
                  msgs: list[str]) -> None:
    rng = p.rng.injury
    if n <= 0:
        return
    start = center_rib - n // 2
    if start < 1:
        start = 1
    if start + n - 1 > 12:
        start = 13 - n
    names = []
    for k in range(start, start + n):
        if k < 1 or k > 12:
            continue
        sid = "rib%d_%s" % (k, side)
        D.fracture_bone(p, data, sid, Fracture.SIMPLE, False, injury_id, -1, "blunt", t, rng)
        names.append(str(k))
    si = 0 if side == "L" else 1
    lung = p.resp.lungs[si]
    if double and n >= data.t("injury/thoracic")["flail_min_ribs"]:
        lung.flail = True
        lung.contusion = min(1.0, lung.contusion + 0.25)
        msgs.append("flail segment %s (ribs %s)" % (side, ",".join(names)))
    else:
        msgs.append("rib fractures %s (ribs %s)" % (side, ",".join(names)))
    lung.contusion = min(1.0, lung.contusion + n * data.t("injury/thoracic")["lung_contusion_per_rib_fx"])
    if rng.uniform() < 0.08 * n:
        p.resp.pleura[si].leak_ml_per_breath = max(p.resp.pleura[si].leak_ml_per_breath, 8.0 * n)
        msgs.append("rib-fracture pneumothorax %s" % side)
    if rng.uniform() < 0.1 * n:
        comp = data.circ.index["trunk_bed"]
        D.add_bleed(p, data, "intercostal_arteries_" + side, comp, "pleural_" + side, 0.004 * n, "arterial", "no",
                    0.9, injury_id, -1, "chest", 1.3, 0.0, 0.3, 1.0, t)
        msgs.append("hemothorax source (intercostal) %s" % side)


def fall(p, data, params: dict, injury_id: int, t: float) -> tuple[int, list[str]]:
    bt = data.t("injury/blunt")
    rng = p.rng.injury
    h = float(params.get("height_m", 3.0))
    surface = str(params.get("surface", "concrete"))
    orient = str(params.get("orientation", "feet"))
    side = "L"
    if orient.startswith("side"):
        side = "R" if orient.endswith("R") else "L"
        orient = "side"
    if surface not in bt["surface_stop_m"] or orient not in bt["paths"] or h <= 0.0:
        return 2, ["bad fall parameters"]
    v = math.sqrt(2.0 * G * h)
    d_stop = bt["surface_stop_m"][surface] + bt["body_stop_m"][orient] * max(0.3, 1.0 + bt["body_stop_sd_frac"] * rng.normal())
    a = v * v / (2.0 * d_stop)
    f_total = p.demographics.mass_kg * a * bt["peak_factor"] / 1000.0
    msgs = ["fall %.1f m onto %s (%s first): impact %.1f m/s, peak %.0f g" % (h, surface, orient, v, a / G)]
    for path in bt["paths"][orient]:
        f = f_total * path["load_frac"]
        targets = [x.replace("{s}", side) for x in path["targets"]]
        mode = path["mode"]
        if mode == "ribs":
            n = int(max(0.0, (math.log(max(f, 1e-3) / path["f50_kn"]) / path["lnsd"] + rng.normal(0.0, 0.8)) * 2.5))
            if n > 0:
                sides = ["L", "R"] if orient == "back" else [side]
                for sd in sides:
                    rib_fractures(p, data, sd, 7, min(8, n), n >= 5 and rng.uniform() < 0.4, injury_id, t, msgs)
            continue
        if mode == "organ":
            for sid in targets:
                if rng.uniform() < p_lognormal(f, path["f50_kn"], path["lnsd"]):
                    m = D.damage_organ(p, data, sid, rng.range(0.2, 0.8), injury_id, -1, 0.1, 1.15, "blunt", t, rng, False)
                    if m:
                        msgs.append(m)
            continue
        if mode == "skull":
            a_head = f * 1000.0 / bt["head_kinematics"]["mass_kg"] / G
            pulse = bt["head_kinematics"]["pulse_ms"].get(surface, 8.0)
            rot = a_head * bt["head_kinematics"]["rot_per_linear"] * rng.range(0.5, 1.5)
            head_kinematics(p, data, a_head, pulse, rot, 0 if side == "L" else 1,
                            any("temporal" in x for x in targets), injury_id, t, msgs)
            continue
        if path.get("pick_one", False):
            sid = targets[rng.randint(len(targets))]
            fracture_by_force(p, data, sid, f, path["f50_kn"], path["lnsd"], mode, injury_id, t, msgs)
        else:
            for sid in targets:
                fracture_by_force(p, data, sid, f * rng.range(0.85, 1.15), path["f50_kn"], path["lnsd"], mode,
                                  injury_id, t, msgs)
    # whole-body deceleration effects
    g_peak = a * bt["peak_factor"] / G
    ai = bt["aortic_isthmus"]
    if orient != "feet" and rng.uniform() < _normcdf((g_peak - ai["decel_g50"]) / ai["sd"]) * 0.3:
        msgs.append(D.damage_vessel(p, data, "descending_thoracic_aorta", 0.3, False, injury_id, -1, 0.02, 1.35,
                                    False, "blunt", t))
    if orient in ("back", "side") and rng.uniform() < p_lognormal(f_total * 0.2, 4.0, 0.4):
        org = "spleen" if side == "L" else "liver"
        m = D.damage_organ(p, data, org, rng.range(0.2, 0.7), injury_id, -1, 0.1, 1.15, "blunt", t, rng, False)
        if m:
            msgs.append(m)
    # head strike secondary to fall (non-head-first)
    if orient != "head" and rng.uniform() < 0.15 * min(1.0, h / 4.0):
        a_head = rng.range(40.0, 160.0) * min(1.5, h / 4.0)
        head_kinematics(p, data, a_head, bt["head_kinematics"]["pulse_ms"].get(surface, 8.0),
                        a_head * bt["head_kinematics"]["rot_per_linear"] * rng.range(0.5, 1.5),
                        rng.randint(2), rng.uniform() < 0.3, injury_id, t, msgs)
    contuse_regions(p, orient, side, min(1.0, f_total / 20.0))
    p.coag.tissue_injury = min(1.0, p.coag.tissue_injury + min(0.5, f_total / 60.0))
    if p.coag.first_injury_t < 0.0:
        p.coag.first_injury_t = t
    p.flags["fall_g"] = g_peak
    return 0, msgs


def contuse_regions(p, orient: str, side: str, amount: float) -> None:
    regs = {"feet": ["skin_foot_L", "skin_foot_R"], "back": ["skin_upper_back", "skin_lower_back", "skin_scalp"],
            "side": ["skin_chest", "skin_thigh_" + side, "skin_upper_arm_" + side],
            "head": ["skin_scalp", "skin_face"]}.get(orient, [])
    for r in regs:
        s = p.body.structures.get(r)
        if s is not None:
            s.contusions = min(1.0, s.contusions + amount)
            mark(p, s)


def impact(p, data, params: dict, injury_id: int, t: float) -> tuple[int, list[str]]:
    from traumasim.injury.ballistics import resolve_aim
    from traumasim.injury.tracks import find_entry
    bt = data.t("injury/blunt")
    rng = p.rng.injury
    e = float(params.get("energy_j", 200.0))
    area = float(params.get("area_cm2", 50.0))
    from traumasim.injury.ballistics import _scatter_param
    o = resolve_aim(p, data, params.get("at", "chest_L"), params.get("dir"), params.get("origin"),
                    p.rng.injury, _scatter_param(params))
    t_in = find_entry(data, o[0], o[1], o[2], o[3], o[4], o[5], 3.0)
    if t_in < 0.0:
        return 0, ["impact missed"]
    x, y, z = o[0] + o[3] * t_in, o[1] + o[4] * t_in, o[2] + o[5] * t_in
    seg = hull_segment_at(data, x, y, z, 0.02)
    side = "L" if x >= 0.0 else "R"
    msgs = ["blunt impact %.0f J to %s" % (e, seg)]
    ri = bt["region_impact"]
    if seg == "chest":
        r = ri["chest"]
        k = r["stiffness_kn_m"] * 1000.0
        delta = math.sqrt(2.0 * e / k)
        comp = delta / r["depth_m"]
        nr = int(max(0.0, (comp - r["rib_comp50"] * 0.5) * r["rib_per_comp"] + rng.normal(0.0, 1.0)))
        rib_c = int(max(1, min(12, round((1.46 - y) / 0.028))))
        if nr > 0:
            rib_fractures(p, data, side, rib_c, min(nr, 9), comp > 0.3 and nr >= 3, injury_id, t, msgs)
        if comp > r["contusion_comp"]:
            si = 0 if side == "L" else 1
            p.resp.lungs[si].contusion = min(1.0, p.resp.lungs[si].contusion + (comp - r["contusion_comp"]) * 3.0)
            msgs.append("pulmonary contusion %s" % side)
        cc = bt["commotio"]
        precordial = abs(x - 0.02) < 0.06 and 1.20 < y < 1.33
        if precordial and cc["energy_lo_j"] <= e <= cc["energy_hi_j"] and area <= cc["area_max_cm2"]:
            if rng.uniform() < cc["p_vulnerable"]:
                p.flags["commotio_cordis"] = 1.0
                msgs.append("precordial impact during the vulnerable window (commotio cordis)")
        if precordial and comp > 0.3:
            p.cv.cardiac_contusion = min(1.0, p.cv.cardiac_contusion + (comp - 0.3) * 2.0)
    elif seg == "abdomen" or seg == "pelvis" and y > 0.98:
        r = ri["abdomen"]
        f = math.sqrt(2.0 * e * r["stiffness_kn_m"] * 1000.0) / 1000.0
        cand = ["liver", "kidney_R"] if side == "R" else ["spleen", "kidney_L"]
        cand.append("small_bowel")
        for org in cand:
            if rng.uniform() < p_lognormal(f, r["organ_f50_kn"], r["lnsd"]):
                m = D.damage_organ(p, data, org, rng.range(0.2, 0.8) * min(1.5, f / r["organ_f50_kn"]), injury_id,
                                   -1, x, y, "blunt", t, rng, False)
                if m:
                    msgs.append(m)
    elif seg == "head":
        r = ri["head"]
        f = math.sqrt(2.0 * e * r["stiffness_kn_m"] * 1000.0) / 1000.0
        a_head = f * 1000.0 / r["mass_kg"] / G
        temporal = abs(x) > 0.055 and 1.59 < y < 1.66
        head_kinematics(p, data, a_head, bt["head_kinematics"]["pulse_ms"]["impactor"],
                        a_head * bt["head_kinematics"]["rot_per_linear"] * rng.range(0.7, 1.4),
                        0 if side == "L" else 1, temporal, injury_id, t, msgs)
        if rng.uniform() < p_lognormal(f, r["skull_f50_kn"], r["lnsd"]):
            bone = ("temporal_" + side) if temporal else ("parietal_" + side)
            m = D.fracture_bone(p, data, bone, Fracture.SIMPLE, False, injury_id, -1, "blunt", t, rng)
            if m:
                msgs.append(m)
                if temporal and rng.uniform() < bt["head_kinematics"]["epidural_given_temporal_fx"]:
                    msgs.append(D.damage_vessel(p, data, "middle_meningeal_" + side, 0.5, False, injury_id, -1,
                                                x, y, False, "blunt", t))
        if "lacerate" in params or e > 150.0:
            w = D.new_wound(p, injury_id, x, y, z, 0.0, 0.0, 1.0, "scalp", "laceration", 30.0, "blunt", t)
            D.add_bleed(p, data, "skin_scalp#%d" % w.id, data.circ.index["brain_bed"], "external", 0.004,
                        "capillary", "yes", 0.5, injury_id, w.id, "scalp", y, 0.0, 0.0, 1.0, t)
    else:
        r = ri["pelvis"] if seg == "pelvis" else (ri["neck"] if seg == "neck" else ri["limb"])
        f = math.sqrt(2.0 * e * r["stiffness_kn_m"] * 1000.0) / 1000.0
        best = ""
        bd = 1e9
        for sid in data.structure_order:
            sd = data.structure_defs[sid]
            if sd["kind"] != "bone":
                continue
            for c in sd["capsules"]:
                from traumasim.anatomy.geometry import seg_dist2
                d2 = seg_dist2(x, y, z, c)
                if d2 < bd:
                    bd = d2
                    best = sid
        if best:
            fracture_by_force(p, data, best, f, r["f50_kn"], r["lnsd"], "comminuted", injury_id, t, msgs)
        if seg == "neck" and rng.uniform() < p_lognormal(f, 2.5, 0.4):
            m = D.damage_organ(p, data, "larynx", rng.range(0.3, 0.8), injury_id, -1, x, y, "blunt", t, rng, False)
            if m:
                msgs.append(m)
                p.resp.obs_hematoma = min(1.0, p.resp.obs_hematoma + 0.2)
    reg = D.skin_region_for(data, seg, x, y, z) if seg else ""
    if reg:
        s = p.body.structures.get("skin_" + reg)
        if s is not None:
            s.contusions = min(1.0, s.contusions + min(1.0, e / 300.0))
            mark(p, s)
    p.coag.tissue_injury = min(1.0, p.coag.tissue_injury + min(0.3, e / 2000.0))
    if p.coag.first_injury_t < 0.0:
        p.coag.first_injury_t = t
    return 0, msgs


def crush(p, data, params: dict, injury_id: int, t: float) -> tuple[int, list[str]]:
    limb = str(params.get("limb", "leg_L"))
    load = float(params.get("load_kg", 500.0))
    dur = float(params.get("duration_s", 7200.0))
    if limb not in ("leg_L", "leg_R", "arm_L", "arm_R"):
        return 2, ["bad crush limb"]
    lb = p.limbs[("arm_L", "arm_R", "leg_L", "leg_R").index(limb)]
    lb.crush_kg = load
    lb.crush_start_t = t
    lb.crush_end_t = t + dur
    lb.crushed = True
    msgs = ["%s crushed under %.0f kg (release at +%.0f min)" % (limb, load, dur / 60.0)]
    if load > 300.0:
        bone = "tibia_" + limb[-1] if limb.startswith("leg") else "radius_" + limb[-1]
        fracture_by_force(p, data, bone, load * 9.81 / 1000.0 * 2.0, 6.0, 0.4, "comminuted", injury_id, t, msgs)
    if p.coag.first_injury_t < 0.0:
        p.coag.first_injury_t = t
    return 0, msgs


def traumatic_amputation(p, data, limb: str, injury_id: int, t: float, rng) -> list[str]:
    side = limb[-1]
    msgs = []
    if limb.startswith("leg"):
        level_y = 0.5 + rng.range(-0.12, 0.1)
        vessel = "popliteal_artery_" + side if level_y < 0.56 else "superficial_femoral_artery_" + side
        bone = "tibia_" + side if level_y < 0.48 else "femur_" + side
        region = "leg_" + side if level_y < 0.48 else "thigh_" + side
    else:
        level_y = 1.05 + rng.range(-0.1, 0.1)
        vessel = "brachial_artery_" + side
        bone = "radius_" + side if level_y < 1.1 else "humerus_" + side
        region = "forearm_" + side if level_y < 1.1 else "upper_arm_" + side
    x = (0.1 if limb.startswith("leg") else 0.24) * (1.0 if side == "L" else -1.0)
    w = D.new_wound(p, injury_id, x, level_y, 0.05, 0.0, -1.0, 0.0, region, "amputation", 120.0, "blast", t)
    w.visible_bone = True
    msgs.append(D.damage_vessel(p, data, vessel, 1.0, True, injury_id, w.id, x, level_y, True, "blast", t))
    D.fracture_bone(p, data, bone, Fracture.COMMINUTED, True, injury_id, w.id, "blast", t, rng)
    p.flags["amputated_" + limb] = level_y
    for sid in data.structure_order:
        sd = data.structure_defs[sid]
        if sd.get("side") != side:
            continue
        s = p.body.structures.get(sid)
        if s is None or not sd["capsules"]:
            continue
        lb = D.limb_of(s.region)
        if lb != limb:
            continue
        ymax = max(max(c.ay, c.by) for c in sd["capsules"])
        if ymax < level_y:
            s.integrity = 0.0
            mark(p, s)
    msgs.append("traumatic amputation of %s at %.2f m" % (limb, level_y))
    p.coag.tissue_injury = min(1.0, p.coag.tissue_injury + 0.5)
    return msgs
