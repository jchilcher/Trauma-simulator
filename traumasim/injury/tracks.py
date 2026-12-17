"""Wound-track marching through the capsule spatial index (rest pose, reference height).

Simplified Fackler-style wound profile: Newton drag in tissue; yaw, expansion and
fragmentation change presented area; permanent cavity from presented area; temporary
cavity radius from local energy deposition per unit length.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from traumasim.anatomy.geometry import seg_dist2, inside, surface_normal
from traumasim.anatomy.loader import grid_of

TISSUE_RANK = {"bone": 6, "brain": 5, "organ_inelastic": 4, "lung": 3, "muscle": 2, "cartilage": 2,
               "bowel": 2, "organ_elastic": 2, "eye": 2}


@dataclass(slots=True)
class Hit:
    sid: str = ""
    e_perm: float = 0.0
    temp_frac: float = 0.0
    min_axis_dist: float = 1.0
    perm: bool = False
    depth: float = 0.0
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    track_len: float = 0.0
    temp_r_m: float = 0.0   # temporary-cavity radius at closest approach
    seg_r_m: float = 0.0    # local half-thickness of the body part there


@dataclass(slots=True)
class Track:
    hit_body: bool = False
    ex: float = 0.0
    ey: float = 0.0
    ez: float = 0.0
    enx: float = 0.0
    eny: float = 0.0
    enz: float = 1.0
    entry_segment: str = ""
    exited: bool = False
    xx: float = 0.0
    xy: float = 0.0
    xz: float = 0.0
    xnx: float = 0.0
    xny: float = 0.0
    xnz: float = 1.0
    exit_segment: str = ""
    exit_r_m: float = 0.0
    entry_r_m: float = 0.0
    length: float = 0.0
    energy_j: float = 0.0
    hits: list[Hit] = field(default_factory=list)
    perm_volume_ml: float = 0.0
    retained: bool = False
    bone_events: list[str] = field(default_factory=list)
    secondary: list[list[float]] = field(default_factory=list)
    path: list[list[float]] = field(default_factory=list)


def hull_segment_at(data, x: float, y: float, z: float, extra: float) -> str:
    best = ""
    bestd = 1e9
    for h in data.hull:
        for c in h["capsules"]:
            d = math.sqrt(seg_dist2(x, y, z, c)) - c.r
            if d < bestd:
                bestd = d
                best = h["id"]
    if bestd <= extra:
        return best
    return ""


def in_hull(data, x: float, y: float, z: float) -> bool:
    for h in data.hull:
        for c in h["capsules"]:
            if inside(x, y, z, c, 0.0):
                return True
    return False


def hull_normal(data, seg_id: str, x: float, y: float, z: float) -> tuple[float, float, float]:
    best = None
    bestd = 1e9
    for h in data.hull:
        if h["id"] != seg_id:
            continue
        for c in h["capsules"]:
            d = seg_dist2(x, y, z, c)
            if d < bestd:
                bestd = d
                best = c
    if best is None:
        return (0.0, 0.0, 1.0)
    return surface_normal(x, y, z, best)


def hull_radius_at(data, x: float, y: float, z: float) -> float:
    """Radius of the hull capsule whose surface lies nearest the point: the local half-thickness
    of the body part containing it. A temporary cavity wider than this has nowhere to expand, so
    the tissue is torn rather than stretched (see apply_track)."""
    best = 1e9
    r = 0.0
    for h in data.hull:
        for c in h["capsules"]:
            d = math.sqrt(seg_dist2(x, y, z, c)) - c.r
            if d < best:
                best = d
                r = c.r
    return r


def find_entry(data, ox: float, oy: float, oz: float, dx: float, dy: float, dz: float,
               max_t: float) -> float:
    """Distance along ray to first hull point, or -1."""
    t = 0.0
    step = 0.005
    prev = 0.0
    found = False
    while t < max_t:
        if in_hull(data, ox + dx * t, oy + dy * t, oz + dz * t):
            found = True
            break
        prev = t
        t += step
    if not found:
        return -1.0
    lo = prev
    hi = t
    for _ in range(8):
        mid = 0.5 * (lo + hi)
        if in_hull(data, ox + dx * mid, oy + dy * mid, oz + dz * mid):
            hi = mid
        else:
            lo = mid
    return hi


def _tissue_at(data, defs, grid, x, y, z) -> str:
    best = "soft"
    rank = 0
    for i in grid.candidates(x, y, z):
        c = grid.caps[i]
        if inside(x, y, z, c, 0.0):
            t = defs[grid.owner[i]].get("tissue", "soft")
            r = TISSUE_RANK.get(t, 1)
            if r > rank:
                rank = r
                best = t
    return best


def march(data, ox: float, oy: float, oz: float, dx: float, dy: float, dz: float, proj: dict,
          wm: dict, rng, max_len: float, blade: bool) -> Track:
    tr = Track()
    n = math.sqrt(dx * dx + dy * dy + dz * dz)
    dx /= n
    dy /= n
    dz /= n
    t0 = find_entry(data, ox, oy, oz, dx, dy, dz, 3.0)
    if t0 < 0.0:
        return tr
    tr.hit_body = True
    ex = ox + dx * t0
    ey = oy + dy * t0
    ez = oz + dz * t0
    tr.ex, tr.ey, tr.ez = ex, ey, ez
    seg = hull_segment_at(data, ex, ey, ez, 0.01)
    tr.entry_segment = seg
    nx, ny, nz = hull_normal(data, seg, ex, ey, ez)
    tr.enx, tr.eny, tr.enz = nx, ny, nz
    defs = data.structure_defs
    grid = grid_of(data)
    tissues = wm["tissues"]
    ds = wm["step_m"]
    m = proj["mass_g"] / 1000.0
    v = proj["velocity_mps"]
    d0 = proj["diameter_mm"] / 1000.0
    area0 = math.pi * d0 * d0 / 4.0
    yaw_depth = proj.get("yaw_depth_cm", 99.0) / 100.0
    exp_depth = proj.get("expand_depth_cm", 0.0) / 100.0
    expand = proj.get("expand", 1.0)
    frag = proj.get("frag", 0.0)
    frag_v = proj.get("frag_v_mps", 99999.0)
    cd0 = proj.get("cd", 0.3)
    yawed = False
    expanded = False
    fragmented = False
    hits: dict[str, Hit] = {}
    order: list[str] = []
    depth = 0.0
    x, y, z = ex, ey, ez
    in_bone_sid = ""
    bone_e = 0.0
    tmax = wm["temp_cavity_max_m"]
    k_tc = wm["temp_cavity_k_m3_per_j"]
    perm_mult = wm["permanent_cavity_mult"]
    limit = max_len if max_len > 0.0 else wm["max_track_m"]
    r_perm = d0 * 0.5 * perm_mult
    tr.entry_r_m = r_perm
    deflected: list[str] = []
    while depth < limit:
        x = ex + dx * depth
        y = ey + dy * depth
        z = ez + dz * depth
        if depth > 0.01 and not in_hull(data, x, y, z):
            if v > wm["exit_min_velocity_mps"] or blade:
                tr.exited = True
                tr.xx, tr.xy, tr.xz = x, y, z
                sg = hull_segment_at(data, x, y, z, 0.02)
                tr.exit_segment = sg
                tr.xnx, tr.xny, tr.xnz = hull_normal(data, sg, x, y, z)
                tr.exit_r_m = r_perm * (wm["exit_size_mult"] if (yawed or expanded or fragmented) else 1.0)
            else:
                tr.retained = True
            break
        if not blade:
            if not yawed and depth >= yaw_depth:
                yawed = True
            if expand > 1.0 and not expanded and depth >= exp_depth:
                expanded = True
            if yawed and frag > 0.0 and not fragmented and v > frag_v and rng.uniform() < frag:
                fragmented = True
                m *= (1.0 - wm["frag_mass_loss"])
        area = area0
        if expanded:
            area *= expand * expand
        elif yawed:
            area *= wm["yawed_area_mult"]
        if fragmented:
            area *= wm["frag_area_mult"]
        cd = wm["yaw_cd"] if (yawed and not expanded) else cd0
        tis = _tissue_at(data, defs, grid, x, y, z)
        tp = tissues.get(tis, tissues["soft"])
        if blade:
            dE = 0.0
            v_new = v
            r_perm = d0 * 0.5
            r_t = r_perm
        else:
            k = tp["density"] * cd * area * tp["drag"] / (2.0 * m)
            v_new = v * math.exp(-k * ds)
            dE = 0.5 * m * (v * v - v_new * v_new)
            r_perm = math.sqrt(area / math.pi) * perm_mult
            r_t = r_perm
            if v > wm["temp_cavity_min_v_mps"]:
                r_t = math.sqrt(k_tc * dE / ds)
                if r_t > tmax:
                    r_t = tmax
                if r_t < r_perm:
                    r_t = r_perm
        tr.energy_j += dE
        tr.perm_volume_ml += math.pi * r_perm * r_perm * ds * 1e6
        # structures near the track. A temporary cavity cannot extend past the surface of the
        # part it is in, so its reach is capped at the local half-thickness -- without that an
        # arm wound cavitates the liver across the air gap between the arm and the trunk. The
        # uncapped radius is still what apply_track reads for confinement: it is the measure of
        # how much more room the cavity wanted than the part had.
        perm_list: list[str] = []
        seg_r = hull_radius_at(data, x, y, z)
        reach = r_t if (seg_r <= 0.0 or r_t < seg_r) else seg_r
        for i in grid.candidates(x, y, z):
            c = grid.caps[i]
            d2 = seg_dist2(x, y, z, c)
            rr = c.r + reach
            if d2 > rr * rr:
                continue
            sid = grid.owner[i]
            dist_axis = math.sqrt(d2)
            h = hits.get(sid)
            if h is None:
                h = Hit(sid)
                h.depth = depth
                h.x, h.y, h.z = x, y, z
                hits[sid] = h
                order.append(sid)
            if dist_axis < h.min_axis_dist:
                h.min_axis_dist = dist_axis
                h.seg_r_m = seg_r
                h.temp_r_m = r_t
            if dist_axis <= c.r + r_perm:
                h.perm = True
                h.track_len += ds
                if sid not in perm_list:
                    perm_list.append(sid)
            else:
                f = 1.0 - (dist_axis - c.r - r_perm) / max(1e-6, r_t - r_perm)
                if f > h.temp_frac:
                    h.temp_frac = f
        if perm_list:
            share = dE / len(perm_list)
            for sid in perm_list:
                hits[sid].e_perm += share
        # bone interaction: deflection and secondary fragments once per bone
        if tis == "bone":
            bone_sid = ""
            for sid in perm_list:
                if defs[sid]["kind"] == "bone":
                    bone_sid = sid
                    break
            if bone_sid != "":
                if bone_sid != in_bone_sid:
                    in_bone_sid = bone_sid
                    bone_e = 0.0
                bone_e += dE
        elif in_bone_sid != "":
            if in_bone_sid not in deflected and not blade:
                deflected.append(in_bone_sid)
                ang = math.radians(wm["bone_deflect_deg"]) * (bone_e / (bone_e + 30.0))
                a1 = rng.normal(0.0, ang)
                a2 = rng.normal(0.0, ang)
                # perturb direction in two orthogonal planes
                ux, uy, uz = (dy, -dx, 0.0) if abs(dz) > 0.5 else (0.0, dz, -dy)
                un = math.sqrt(ux * ux + uy * uy + uz * uz) or 1.0
                ux, uy, uz = ux / un, uy / un, uz / un
                wx = dy * uz - dz * uy
                wy = dz * ux - dx * uz
                wz = dx * uy - dy * ux
                ndx = dx + a1 * ux + a2 * wx
                ndy = dy + a1 * uy + a2 * wy
                ndz = dz + a1 * uz + a2 * wz
                nn = math.sqrt(ndx * ndx + ndy * ndy + ndz * ndz)
                # restart the ray from the current point with new direction
                ex = x - ndx / nn * depth
                ey = y - ndy / nn * depth
                ez = z - ndz / nn * depth
                dx, dy, dz = ndx / nn, ndy / nn, ndz / nn
                tr.bone_events.append(in_bone_sid)
                if bone_e > wm["bone_comminuted_j"] and v > wm["bone_fragment_min_v_mps"]:
                    lo, hi = wm["bone_fragments"]
                    nf = lo + rng.randint(hi - lo + 1)
                    for _ in range(nf):
                        sx = dx + rng.normal(0.0, 0.5)
                        sy = dy + rng.normal(0.0, 0.5)
                        sz = dz + rng.normal(0.0, 0.5)
                        tr.secondary.append([x, y, z, sx, sy, sz])
            in_bone_sid = ""
        if len(tr.path) == 0 or depth - tr.path[-1][3] >= 0.02:
            tr.path.append([x, y, z, depth])
        v = v_new
        depth += ds
        if not blade and v < wm["stop_velocity_mps"]:
            tr.retained = True
            break
    if depth >= limit and not tr.exited:
        tr.retained = True
    tr.length = depth
    tr.path.append([x, y, z, depth])
    for sid in order:
        tr.hits.append(hits[sid])
    return tr
