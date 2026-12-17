"""Penetrating injuries: gunshot, fragment, shotgun, stab (spec 12.1)."""
from __future__ import annotations

import math

from traumasim.core.enums import Fracture
from traumasim.injury import damage as D
from traumasim.injury.tracks import march, Track
from traumasim.injury.tracks import hull_normal, hull_segment_at

REF_H = 1.75


def _scatter_param(params: dict):
    """Explicit scatter_m in the command, else None (the aim point's own radius)."""
    v = params.get("scatter_m")
    return None if v is None else float(v)


def resolve_projectile(data, name: str) -> tuple[str, dict]:
    pt = data.t("injury/projectiles")
    key = pt["aliases"].get(name.lower(), name.lower())
    if key in pt["projectiles"]:
        return key, pt["projectiles"][key]
    return "", {}


def _scatter_origin(ox: float, oy: float, oz: float, dx: float, dy: float, dz: float,
                    radius: float, rng) -> tuple[float, float, float]:
    """Move the point of impact to a uniform point in a disc of `radius` about the aim
    point, in the plane normal to the shot. An aim point names a body region, not a square
    centimetre of skin, and neither a rifle nor the person holding it places successive
    rounds on the same spot."""
    if radius <= 0.0 or rng is None:
        return (ox, oy, oz)
    # orthonormal basis of the plane normal to d: cross d with its own smallest axis
    ax, ay, az = abs(dx), abs(dy), abs(dz)
    if ax <= ay and ax <= az:
        ux, uy, uz = 0.0, -dz, dy
    elif ay <= az:
        ux, uy, uz = -dz, 0.0, dx
    else:
        ux, uy, uz = -dy, dx, 0.0
    un = math.sqrt(ux * ux + uy * uy + uz * uz) or 1.0
    ux, uy, uz = ux / un, uy / un, uz / un
    vx, vy, vz = dy * uz - dz * uy, dz * ux - dx * uz, dx * uy - dy * ux
    vn = math.sqrt(vx * vx + vy * vy + vz * vz) or 1.0
    vx, vy, vz = vx / vn, vy / vn, vz / vn
    r = radius * math.sqrt(rng.uniform())
    th = 2.0 * math.pi * rng.uniform()
    c, sn = math.cos(th), math.sin(th)
    return (ox + r * (c * ux + sn * vx), oy + r * (c * uy + sn * vy), oz + r * (c * uz + sn * vz))


def resolve_aim(p, data, at, direction, origin, rng=None,
                scatter=None) -> tuple[float, float, float, float, float, float]:
    """Returns origin (outside body) and unit direction in the reference rest-pose frame.

    A named aim point is scattered within its own radius (meta.scatter_m, or the point's
    own scatter_m) so that repeated shots at one region do not retrace an identical track;
    pass scatter=0 to pin the geometry, which is what the reference scenarios do."""
    scale = p.demographics.height_m / REF_H
    if isinstance(at, str):
        apt = data.t("anatomy/aim_points")
        ap = apt["points"]
        key = at
        if key not in ap and key.startswith("skin_"):
            key = key[5:]
        if key not in ap:
            return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        o = ap[key]["origin"]
        d = ap[key]["dir"]
        rad = scatter if scatter is not None else ap[key].get("scatter_m", apt["meta"]["scatter_m"])
        if direction is not None:
            d = direction
            # aim through the aim point's surface: back off along -dir from the projected point
            tx, ty, tz = _surface_point(data, o, ap[key]["dir"])
            n = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2) or 1.0
            dx, dy, dz = d[0] / n, d[1] / n, d[2] / n
            tx, ty, tz = _scatter_origin(tx, ty, tz, dx, dy, dz, rad, rng)
            return (tx - dx * 0.6, ty - dy * 0.6, tz - dz * 0.6, dx, dy, dz)
        n = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2) or 1.0
        ox, oy, oz = _scatter_origin(o[0], o[1], o[2], d[0] / n, d[1] / n, d[2] / n, rad, rng)
        return (ox, oy, oz, d[0], d[1], d[2])
    x, y, z = at[0] / scale, at[1] / scale, at[2] / scale
    if origin is not None:
        ox, oy, oz = origin[0] / scale, origin[1] / scale, origin[2] / scale
        dx, dy, dz = x - ox, y - oy, z - oz
        n = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        return (ox, oy, oz, dx / n, dy / n, dz / n)
    if direction is not None:
        d = direction
        n = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2) or 1.0
        dx, dy, dz = d[0] / n, d[1] / n, d[2] / n
        return (x - dx * 0.5, y - dy * 0.5, z - dz * 0.5, dx, dy, dz)
    seg = hull_segment_at(data, x, y, z, 0.5)
    nx, ny, nz = hull_normal(data, seg, x, y, z)
    return (x + nx * 0.5, y + ny * 0.5, z + nz * 0.5, -nx, -ny, -nz)


def _surface_point(data, o, d) -> tuple[float, float, float]:
    from traumasim.injury.tracks import find_entry
    n = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2) or 1.0
    dx, dy, dz = d[0] / n, d[1] / n, d[2] / n
    t = find_entry(data, o[0], o[1], o[2], dx, dy, dz, 3.0)
    if t < 0:
        t = 0.5
    return (o[0] + dx * t, o[1] + dy * t, o[2] + dz * t)


def apply_track(p, data, tr: Track, mech: str, injury_id: int, t: float, rng, blade: bool,
                label: str) -> list[str]:
    msgs: list[str] = []
    if not tr.hit_body:
        return msgs
    wm = data.t("injury/wound_model")
    tissues = wm["tissues"]
    defs = data.structure_defs
    reg_in = D.skin_region_for(data, tr.entry_segment, tr.ex, tr.ey, tr.ez)
    kind_in = "laceration" if blade else "entry"
    w_in = D.new_wound(p, injury_id, tr.ex, tr.ey, tr.ez, tr.enx, tr.eny, tr.enz,
                       _sided(reg_in, tr.entry_segment), kind_in, max(3.0, tr.entry_r_m * 2000.0), mech, t)
    w_out = None
    if tr.exited and not blade:
        reg_out = D.skin_region_for(data, tr.exit_segment, tr.xx, tr.xy, tr.xz)
        w_out = D.new_wound(p, injury_id, tr.xx, tr.xy, tr.xz, tr.xnx, tr.xny, tr.xnz,
                            _sided(reg_out, tr.exit_segment), "exit", max(4.0, tr.exit_r_m * 2000.0), mech, t)
    hit_names: list[str] = []
    lung_sides: list[int] = []
    for h in tr.hits:
        sd = defs.get(h.sid)
        if sd is None:
            continue
        kind = sd["kind"]
        tp = tissues.get(sd.get("tissue", "soft"), tissues["soft"])
        if blade:
            dmg_p = wm["stab_damage"] if h.perm else 0.0
            dmg_t = 0.0
        else:
            dmg_p = min(1.0, h.e_perm / tp["perm_j_full"]) if h.perm else 0.0
            # A temporary cavity stretches tissue that has room to move and tears tissue that has
            # none. Elasticity alone cannot express that, because the same cavity is a survivable
            # stretch in a thigh and a disruption in a neck: what differs is how much of the part's
            # cross-section the cavity fills. Above the knee fraction of the local half-thickness
            # the cavity stops being a stretch, which is why a slug through a neck destroys the cord
            # and the carotid sheath together instead of threading between them.
            conf = 0.0
            if h.seg_r_m > 0.0:
                cfrac = h.temp_r_m / h.seg_r_m
                knee = wm["confined_cavity_knee"]
                if cfrac > knee:
                    conf = (cfrac - knee) / (1.0 - knee)
                    if conf > 1.0:
                        conf = 1.0
            tcd = wm["temp_cavity_damage"] * (1.0 - tp["elastic"])
            dmg_t = h.temp_frac * (tcd + (1.0 - tcd) * conf)
        dmg = dmg_p if dmg_p > dmg_t else dmg_t
        if dmg < 0.02 and kind != "bone":
            continue
        wid = _nearest_wound(w_in, w_out, h)
        msg = ""
        if kind == "vessel":
            rv = sd["diameter_mm"] / 2000.0
            if h.perm:
                rp = tr.entry_r_m if blade else max(tr.entry_r_m, 0.6 * tr.exit_r_m)
                lumen = (rp + rv - h.min_axis_dist) / (2.0 * rv)
                lumen = 0.1 if lumen < 0.1 else (1.0 if lumen > 1.0 else lumen)
                transected = lumen >= 0.95 or (dmg_p > 0.9 and rng.uniform() < 0.3)
                msg = D.damage_vessel(p, data, h.sid, lumen, transected, injury_id, wid, h.x, h.y, True, mech, t)
            elif dmg_t > 0.25:
                s = p.body.structures.get(h.sid)
                if s is not None:
                    s.occlusion = min(1.0, s.occlusion + 0.5 * dmg_t)
                    D.record(p, s, t, injury_id, mech, dmg_t * 0.3, "intimal injury")
        elif kind == "bone":
            if h.perm:
                e = h.e_perm
                if blade:
                    fx = Fracture.INCOMPLETE
                elif e >= wm["bone_comminuted_j"]:
                    fx = Fracture.COMMINUTED
                elif e >= wm["bone_simple_j"]:
                    fx = Fracture.SIMPLE
                else:
                    fx = Fracture.INCOMPLETE
                msg = D.fracture_bone(p, data, h.sid, fx, not blade, injury_id, wid, mech, t, rng)
                if fx == Fracture.COMMINUTED:
                    for w in p.wounds:
                        if w.id == wid:
                            w.visible_bone = True
                            w.kind = "open_fracture" if w.kind == "exit" else w.kind
        elif kind == "organ":
            od = organ_damage(wm, tp, h, blade)
            msg = D.damage_organ(p, data, h.sid, od, injury_id, wid, h.x, h.y, mech, t, rng, True)
            if sd.get("organ_type") == "lung":
                lung_sides.append(0 if sd["side"] == "L" else 1)
        elif kind == "nerve":
            msg = D.damage_nerve(p, h.sid, 1.0 if h.perm else dmg_t * 0.6, injury_id, mech, t)
        elif kind == "spinal_segment":
            msg = D.damage_cord(p, data, h.sid, 1.0 if (h.perm and dmg_p > 0.3) else dmg, injury_id, mech, t)
        elif kind == "brain_region":
            msg = D.damage_brain(p, data, int(sd["region_index"]), dmg, injury_id, True, t)
        elif kind == "eye":
            e = p.neuro.eyes[int(sd["eye_index"])]
            e.injured = max(e.injured, dmg)
            e.subconjunctival_hemorrhage = max(e.subconjunctival_hemorrhage, dmg)
            msg = sd["name"] + " injury"
        elif kind == "muscle_compartment":
            vol = h.track_len * math.pi * tr.entry_r_m * tr.entry_r_m * 1e6
            D.damage_muscle(p, data, h.sid, dmg, vol, injury_id, wid, h.y, True, mech, t)
        elif kind == "ligament":
            s = p.body.structures.get(h.sid)
            if s is not None:
                s.grade = max(s.grade, 1 + int(dmg * 2.0))
                s.stability = min(s.stability, 1.0 - 0.3 * s.grade)
                D.record(p, s, t, injury_id, mech, dmg, "grade %d" % s.grade)
        if msg:
            hit_names.append(msg)
    # chest wall breach -> open pneumothorax / air entry
    th = data.t("injury/thoracic")
    for w in (w_in, w_out):
        if w is None:
            continue
        if w.kind not in ("entry", "exit"):
            # an open rib fracture is plugged by the bone end and the soft tissue around
            # it; it is not a patent pleural communication
            continue
        seg = tr.entry_segment if w is w_in else tr.exit_segment
        if seg == "chest" or (seg == "abdomen" and w.py > 1.18):
            side = 0 if w.px >= 0.0 else 1
            deep = side in lung_sides or tr.length > 0.06
            if deep:
                area = (w.size_mm * 2.0) if blade else math.pi * (w.size_mm * 0.5) ** 2
                pl = p.resp.pleura[side]
                # Only the part of the wound the chest wall cannot close stays patent: a
                # projectile tract is a long oblique tunnel through muscle, ribs and
                # fascia that collapses behind the round. Treating the whole skin wound
                # as an open pipe vented every pneumothorax, so no penetrating injury
                # could ever tension -- the one defect that made a gunshot to the chest
                # survivable where the injected lesion was not.
                patent = area - th["chest_wall_seal_mm2"]
                if patent > 0.0:
                    pl.open_hole_mm2 = max(pl.open_hole_mm2, patent)
                    hit_names.append("open (sucking) chest wound")
                elif pl.leak_ml_per_breath > 0.0:
                    # the collapsed tract admits air on inspiration and will not let it
                    # back out: the flutter valve of a traumatic tension pneumothorax
                    pl.one_way = True
                if pl.leak_ml_per_breath < 5.0:
                    pl.leak_ml_per_breath = 5.0
    # superficial capillary bleeding at wounds
    bt = data.t("injury/bleeding")
    for w in (w_in, w_out):
        if w is None:
            continue
        lb = D.limb_of(w.region)
        comp = data.circ.index.get((lb if lb else "trunk") + "_bed", 0)
        g = min(bt["capillary_g_max"], 0.0004 * w.size_mm)
        D.add_bleed(p, data, "skin_" + w.region + "#%d" % w.id, comp, "external", g, "capillary", "yes", 0.3,
                    injury_id, w.id, w.region, w.py, 0.0, 0.0, 1.0, t)
    p.coag.tissue_injury = min(1.0, p.coag.tissue_injury + tr.perm_volume_ml / 400.0 + 0.02 * len(hit_names))
    wtxt = "entry %s" % w_in.region
    if w_out is not None:
        wtxt += ", exit %s" % w_out.region
    elif not blade:
        wtxt += ", retained"
    msgs.append("%s: %s (%s)" % (label, wtxt, "; ".join(hit_names) if hit_names else "soft tissue only"))
    for w in (w_in, w_out):
        if w is not None:
            w.structures_hit = [h.sid for h in tr.hits if h.perm]
    return msgs


def organ_damage(wm: dict, tp: dict, h, blade: bool) -> float:
    """Organ injury severity 0..1 from track: crush (permanent) plus temporary cavity stretch."""
    od = wm["organ_perm_base"] if h.perm else 0.0
    if not blade:
        od += wm["organ_energy_weight"] * min(1.0, h.e_perm / wm["organ_energy_full_j"])
        od += h.temp_frac * wm["temp_cavity_damage"] * (1.0 - tp["elastic"])
    elif h.perm:
        od += wm["organ_stab_extra"] * min(1.0, h.track_len / 0.05)
    return od


def _sided(region: str, seg: str) -> str:
    if region.endswith("_L") or region.endswith("_R"):
        return region
    return region


def _nearest_wound(w_in, w_out, h) -> int:
    if w_out is None:
        return w_in.id
    d1 = (w_in.px - h.x) ** 2 + (w_in.py - h.y) ** 2 + (w_in.pz - h.z) ** 2
    d2 = (w_out.px - h.x) ** 2 + (w_out.py - h.y) ** 2 + (w_out.pz - h.z) ** 2
    return w_in.id if d1 <= d2 else w_out.id


def gunshot(p, data, params: dict, injury_id: int, t: float) -> tuple[int, list[str]]:
    rng = p.rng.injury
    key, proj = resolve_projectile(data, str(params.get("projectile", params.get("caliber", "9mm"))))
    if not proj:
        return 2, ["unknown projectile"]
    o = resolve_aim(p, data, params.get("at", "chest_L"), params.get("dir"), params.get("origin"),
                    rng, _scatter_param(params))
    if o[3] == 0.0 and o[4] == 0.0 and o[5] == 0.0:
        return 2, ["unknown aim point"]
    wm = data.t("injury/wound_model")
    proj = dict(proj)
    rng_m = float(params.get("range_m", 5.0))
    if "velocity_mps" in params:
        proj["velocity_mps"] = float(params["velocity_mps"])
    else:
        proj["velocity_mps"] = proj["velocity_mps"] * math.exp(-rng_m / (600.0 if proj["class"] == "rifle" else 250.0))
    msgs: list[str] = []
    n = int(proj.get("pellets", 1))
    for i in range(n):
        dx, dy, dz = o[3], o[4], o[5]
        ox, oy, oz = o[0], o[1], o[2]
        if n > 1:
            spread = proj.get("spread_rad_per_m", 0.02) * rng_m
            dx += rng.normal(0.0, spread)
            dy += rng.normal(0.0, spread)
            dz += rng.normal(0.0, spread)
        tr = march(data, ox, oy, oz, dx, dy, dz, proj, wm, rng, 0.0, False)
        if not tr.hit_body:
            if n == 1:
                msgs.append("missed")
            continue
        msgs.extend(apply_track(p, data, tr, "gsw", injury_id, t, rng, False, proj["name"]))
        for sec in tr.secondary:
            bf = data.t("injury/projectiles")["projectiles"]["bone_fragment"]
            st = march(data, sec[0] - sec[3] * 0.0, sec[1], sec[2], sec[3], sec[4], sec[5], bf, wm, rng, 0.08, False)
            _apply_internal(p, data, st, injury_id, t, rng)
    return 0, msgs


def _apply_internal(p, data, tr: Track, injury_id: int, t: float, rng) -> None:
    """Secondary missiles that start inside the body: damage only, no skin wounds."""
    if not tr.hit_body:
        return
    wm = data.t("injury/wound_model")
    tissues = wm["tissues"]
    for h in tr.hits:
        if not h.perm:
            continue
        sd = data.structure_defs.get(h.sid)
        if sd is None:
            continue
        tp = tissues.get(sd.get("tissue", "soft"), tissues["soft"])
        dmg = min(1.0, h.e_perm / tp["perm_j_full"])
        if sd["kind"] == "vessel" and dmg > 0.2:
            D.damage_vessel(p, data, h.sid, 0.3, False, injury_id, -1, h.x, h.y, False, "bone_fragment", t)
        elif sd["kind"] == "nerve":
            D.damage_nerve(p, h.sid, dmg * 0.5, injury_id, "bone_fragment", t)
        elif sd["kind"] == "organ" and dmg > 0.2:
            D.damage_organ(p, data, h.sid, dmg * 0.5, injury_id, -1, h.x, h.y, "bone_fragment", t, rng, True)


def stab(p, data, params: dict, injury_id: int, t: float) -> tuple[int, list[str]]:
    rng = p.rng.injury
    bt = data.t("injury/projectiles")["blades"]
    name = str(params.get("blade", "knife"))
    if name not in bt:
        return 2, ["unknown blade"]
    bl = bt[name]
    o = resolve_aim(p, data, params.get("at", "abdomen"), params.get("dir"), params.get("origin"),
                    rng, _scatter_param(params))
    if o[3] == 0.0 and o[4] == 0.0 and o[5] == 0.0:
        return 2, ["unknown aim point"]
    depth = float(params.get("depth_cm", bl["length_cm"])) / 100.0
    if depth > bl["length_cm"] / 100.0:
        depth = bl["length_cm"] / 100.0
    proj = {"mass_g": 100.0, "velocity_mps": 5.0, "diameter_mm": bl["width_mm"] * 0.5, "cd": 0.0}
    wm = data.t("injury/wound_model")
    tr = march(data, o[0], o[1], o[2], o[3], o[4], o[5], proj, wm, rng, depth, True)
    if not tr.hit_body:
        return 0, ["missed"]
    tr.entry_r_m = bl["width_mm"] / 2000.0
    return 0, apply_track(p, data, tr, "stab", injury_id, t, rng, True, bl["name"])


def fragment_hit(p, data, frag_key: str, velocity: float, ox: float, oy: float, oz: float,
                 dx: float, dy: float, dz: float, injury_id: int, t: float) -> list[str]:
    proj = dict(data.t("injury/projectiles")["projectiles"][frag_key])
    proj["velocity_mps"] = velocity
    wm = data.t("injury/wound_model")
    tr = march(data, ox, oy, oz, dx, dy, dz, proj, wm, p.rng.injury, 0.0, False)
    return apply_track(p, data, tr, "fragment", injury_id, t, p.rng.injury, False, proj["name"])
