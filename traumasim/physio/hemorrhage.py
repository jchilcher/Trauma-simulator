"""Bleed sites (spec 8.7): effective conductances, destination back-pressures, and the
loss ledger after the circulation step.

prepare() runs in update step 2 (injury progression). It turns every active site into a
leak conductance on a circulation network node. The destination back-pressure is made
implicit by folding the destination's compliance into the conductance:
G' = G / (1 + G_dest * dt / C_dest). finish() runs right after the circulation solve
and moves each site's volume to its destination with the same pressures the solve used,
so the ledger matches the network exactly.
"""
from __future__ import annotations

import math

from traumasim.physio.circulation import Leaks, new_leaks

INF_C = 1e12


def _space_pc(p, w, dest: str) -> tuple[float, float]:
    """(pressure mmHg, compliance mL/mmHg) of a bleed destination."""
    if dest == "external":
        return 0.0, INF_C
    ht = w.data.t("circulation/hemorrhage")
    cv = p.cv
    if dest.startswith("pleural"):
        side = 0 if dest.endswith("L") else 1
        pl = p.resp.pleura[side]
        c = w.data.t("physiology/respiration")["chest_wall_c_ml_mmhg"]
        if pl.collapse < 0.95:
            c *= 3.0
        return pl.pressure, c
    if dest == "pericardial":
        cp = w.data.t("circulation/cardio")["pericardium"]
        v = cv.space.get("pericardial", 0.0)
        e = math.exp(v / cp["b_ml"])
        return cp["a_mmhg"] * (e - 1.0), cp["b_ml"] / (cp["a_mmhg"] * e)
    if dest.startswith("intracranial"):
        sp = 0
        if dest.endswith(":1"):
            sp = 1
        if p.neuro.icp_space:
            icp = p.neuro.icp_space[sp]
        else:
            icp = p.neuro.icp
        e = p.neuro.elastance if p.neuro.elastance > 0.0 else 0.11
        return icp, 1.0 / (e * (icp if icp > 2.0 else 2.0))
    if dest.startswith("tissue:"):
        lit = tissue_liters(p, dest[7:])
        v = cv.space.get(dest, 0.0)
        free = ht["tissue_free_ml_per_l_compartment"] * lit
        c = ht["tissue_c_ml_mmhg_per_l"] * lit
        base = ht["tissue_base_mmhg"]
        if v > free:
            return base + (v - free) / c, c
        return base, c * 4.0
    v = cv.space.get(dest, 0.0)
    free = ht.get(dest + "_free_ml", 500.0)
    c = ht.get(dest + "_c_ml_mmhg", 150.0)
    if dest == "pelvic" and p.flags.get("pelvic_binder", 0.0) > 0.0:
        c *= ht["pelvic_binder_c_mult"]
        free *= ht["pelvic_binder_c_mult"]
    base = ht["cavity_base_mmhg"]
    if v > free:
        return base + (v - free) / c, c
    return base, c * 4.0


def tissue_liters(p, name: str) -> float:
    """Muscle-compartment volume (L) of a limb or region, for tissue tamponade."""
    key = "_tl_" + name
    v = p.flags.get(key, -1.0)
    if v >= 0.0:
        return v
    tot = 0.0
    for sid in p.body.structures:
        s = p.body.structures[sid]
        if s.kind == "muscle_compartment" and (s.limb == name or s.region.startswith(name)):
            tot += s.volume_ml
    lit = tot / 1000.0 if tot > 0.0 else 3.0
    p.flags[key] = lit
    return lit


def site_conductance(b, mc: dict | None = None) -> float:
    g = b.hole_conductance * (1.0 - b.spasm) * (1.0 - b.occlusion) * (1.0 - b.clot_strength)
    if mc is not None and (b.applied_pressure > 0.0 or b.packing > 0.0):
        # Packing and held pressure raise the tissue pressure around the bleeding vessel
        # and narrow the tract mechanically. This is the larger half of manual haemorrhage
        # control: coag already lets them speed clot formation, but a clot cannot form
        # against arterial flow, so without the mechanical term direct pressure, pressure
        # dressings, wound packing and haemostatic gauze changed nothing at all and only
        # the tourniquet worked. How well it holds depends on whether the vessel can be
        # compressed against bone, which is what compressibility records.
        cls = b.compressibility
        occ = mc["pressure"].get(cls, 0.0) * b.applied_pressure
        pk = mc["packing"].get(cls, 0.0) * b.packing
        if pk > occ:
            occ = pk
        g *= 1.0 - occ
    if b.cap_ml > 0.0:
        f = 1.0 - b.total_ml / b.cap_ml
        if f < 0.0:
            f = 0.0
        g *= f
    return g if g > 0.0 else 0.0


def _node_of(p, ci, b) -> tuple[int, int, float]:
    """(node kind, region, pressure factor) for a site.

    node kinds: 0 art site, 1 bed, 2 vein, 3 aorta, 4 svc, 5 ivc_thor, 6 ivc_abd, 7 pulm_art,
    8 pulm_ven, 9 heart.
    """
    k = b.compartment_from
    kd = ci.kind_of[k]
    if kd == 0:
        return 9, -1, 1.0
    if kd == 1:
        return 7, -1, 1.0
    if kd == 2:
        return 8, -1, 1.0
    if kd == 3:
        return 3, -1, b.pressure_frac
    if kd == 4:
        return 4, -1, 1.0
    if kd == 5:
        return 5, -1, 1.0
    if kd == 6:
        return 6, -1, 1.0
    i = ci.region_of[k]
    cv = p.cv
    if cv.cuff_p[i] > 0.0 and b.pos_y > cv.cuff_y[i] and b.limb != "":
        # proximal to a tourniquet: fed from the central side
        if b.character == "arterial":
            return 3, -1, b.pressure_frac
        dr = ci.drain[i]
        return (4 if dr == ci.svc else 6), -1, 1.0
    if kd == 10:
        if b.character == "arterial":
            return 0, i, b.pressure_frac
        return 1, i, 1.0
    return 2, i, 1.0


def _src_pressure_prev(p, ci, node: int, reg: int, pf: float) -> float:
    cv = p.cv
    if node == 0:
        return cv.art_p[reg]
    if node == 1:
        return cv.bed_p[reg]
    if node == 2:
        return cv.ven_p[reg]
    if node == 3:
        return pf * cv.map
    if node == 4:
        return cv.p[ci.svc]
    if node == 5:
        return cv.p[ci.ivc_thor]
    if node == 6:
        return cv.p[ci.ivc_abd]
    if node == 7:
        return cv.ppa
    if node == 8:
        return cv.ppv
    return cv.map


def prepare(p, w, dt: float) -> Leaks:
    """Injury progression for bleeding: build node leak conductances for this step."""
    ci = w.data.circ
    nreg = len(ci.regions)
    lk = new_leaks(nreg)
    # intra-abdominal pressure above rest from hemoperitoneum (collapse point of the IVC)
    iap = w.data.t("circulation/cardio")["iap_rest_mmhg"]
    if p.cv.space.get("peritoneal", 0.0) > 0.0:
        pp_, _c = _space_pc(p, w, "peritoneal")
        cb = w.data.t("circulation/hemorrhage")["cavity_base_mmhg"]
        if pp_ > cb:
            iap += pp_ - cb
    p.cv.iap = iap
    bleeds = p.bleeds
    if not bleeds:
        p.flags["_nb"] = 0.0
        return lk
    ht = w.data.t("circulation/hemorrhage")
    icg = ht["intracranial_g_mult"]
    mc = w.data.t("injury/bleeding")["mechanical_control"]
    # Hydrostatic column at an external wound. Compartment pressures are referenced to the
    # heart, so a wound below it in an upright casualty bleeds against atmosphere sitting
    # rho*g*h *below* that reference: mid-thigh in a standing adult is ~45 mmHg more
    # driving pressure on the artery and the vein alike. Without it a transected femoral
    # artery bled at resting femoral flow whatever the posture, and lying the casualty
    # down did nothing to slow it. Smoothed with the posture (pose_hydro_f), so a fall
    # takes the column away over the same seconds the circulation sees it go.
    cpd = w.data.t("circulation/cardio")
    col_k = p.cv.pose_hydro_f * cpd["mmhg_per_m_blood"] * p.demographics.height_m / cpd["ref_height_m"]
    heart_y = cpd["heart_y_ref_m"]
    # pass 1: raw conductances and per-destination totals
    nb = len(bleeds)
    gs = [0.0] * nb
    gdest: dict[str, float] = {}
    for n in range(nb):
        b = bleeds[n]
        if not b.active:
            continue
        if b.fixed_rate > 0.0:
            continue
        g = site_conductance(b, mc)
        if b.destination.startswith("intracranial"):
            g *= icg
        gs[n] = g
        gdest[b.destination] = gdest.get(b.destination, 0.0) + g
    pcache: dict[str, float] = {}
    ccache: dict[str, float] = {}
    for d in gdest:
        pd, cd = _space_pc(p, w, d)
        pcache[d] = pd
        ccache[d] = cd
    for n in range(nb):
        b = bleeds[n]
        if b.fixed_rate > 0.0 and b.active:
            rem = b.cap_ml - b.total_ml
            r = b.fixed_rate
            if r * dt > rem:
                r = rem / dt
            if r <= 0.0 or p.cv.map < 5.0:
                b.fixed_now = 0.0
                b.node = -1
                if rem <= 1e-9:
                    b.active = False
                continue
            b.fixed_now = r
            b.node = 3
            b.g_eff = 0.0
            lk.ao_l -= r
            continue
        g = gs[n]
        if g <= 0.0:
            b.rate_ml_s = 0.0
            b.g_eff = 0.0
            continue
        d = b.destination
        pd = pcache[d]
        cd = ccache[d]
        gt = gdest[d]
        if cd < INF_C:
            g = g / (1.0 + gt * dt / cd)
        if d == "external" and col_k > 0.0:
            pd -= col_k * (heart_y - b.pos_y)
        node, reg, pf = _node_of(p, ci, b)
        if _src_pressure_prev(p, ci, node, reg, pf) <= pd:
            b.g_eff = 0.0
            b.node = -1
            continue
        b.g_eff = g
        b.node = node
        b.node_reg = reg
        b.p_dest = pd
        gl = g * pd
        if node == 0:
            lk.site_pf[reg] += g * pf
            lk.site_g[reg] += g
            lk.site_l[reg] += gl
        elif node == 1:
            lk.bed_g[reg] += g
            lk.bed_l[reg] += gl
        elif node == 2:
            lk.ven_g[reg] += g
            lk.ven_l[reg] += gl
        elif node == 3:
            b.pf_eff = pf
            lk.ao_gm += g * pf
            lk.ao_g += g
            lk.ao_l += gl
        elif node == 4:
            lk.svc_g += g
            lk.svc_l += gl
        elif node == 5:
            lk.it_g += g
            lk.it_l += gl
        elif node == 6:
            lk.ia_g += g
            lk.ia_l += gl
        elif node == 7:
            lk.pa_g += g
            lk.pa_l += gl
        elif node == 8:
            lk.pv_g += g
            lk.pv_l += gl
        else:
            lk.ht_g += g
            lk.ht_l += gl
    for i in range(nreg):
        if lk.site_g[i] > 0.0:
            lk.site_pf[i] = lk.site_pf[i] / lk.site_g[i]
    return lk


def finish(p, w, dt: float, lk: Leaks, ht_src_p: float) -> float:
    """Move bleed volumes to their destinations using the solved node pressures.

    Returns the total volume lost from the circulation this step (mL)."""
    ci = w.data.circ
    cv = p.cv
    bl = p.blood
    total = 0.0
    ext = 0.0
    for b in p.bleeds:
        if b.fixed_rate > 0.0:
            if b.node == 3 and b.fixed_now > 0.0:
                v = b.fixed_now * dt
                b.rate_ml_s = b.fixed_now
                b.total_ml += v
                total += v
                ext += v
            else:
                b.rate_ml_s = 0.0
            continue
        if not b.active or b.g_eff <= 0.0 or b.node < 0:
            b.rate_ml_s = 0.0
            continue
        node = b.node
        reg = b.node_reg
        if node == 0:
            ps = cv.art_p[reg]
        elif node == 1:
            ps = cv.bed_p[reg]
        elif node == 2:
            ps = cv.ven_p[reg]
        elif node == 3:
            ps = b.pf_eff * cv.map
        elif node == 4:
            ps = cv.p[ci.svc]
        elif node == 5:
            ps = cv.p[ci.ivc_thor]
        elif node == 6:
            ps = cv.p[ci.ivc_abd]
        elif node == 7:
            ps = cv.ppa
        elif node == 8:
            ps = cv.ppv
        else:
            ps = ht_src_p
        rate = b.g_eff * (ps - b.p_dest)
        b.rate_ml_s = rate
        v = rate * dt
        b.total_ml += v
        total += v
        d = b.destination
        if d == "external":
            ext += v
            continue
        if d.startswith("pleural"):
            side = 0 if d.endswith("L") else 1
            p.resp.pleura[side].blood_ml += v
        elif d.startswith("intracranial"):
            parts = d.split(":")
            kind = parts[1] if len(parts) > 1 else "iph"
            sp = int(parts[2]) if len(parts) > 2 else 0
            n = p.neuro
            if kind == "epidural":
                n.hem_epidural[sp] += v
            elif kind == "subdural":
                n.hem_subdural[sp] += v
            elif kind == "sah":
                n.hem_sah += v
            else:
                n.hem_iph[sp] += v
        else:
            cv.space[d] = cv.space.get(d, 0.0) + v
    bl.lost_external_ml += ext
    bl.lost_internal_ml += total - ext
    return total


def pericardial_drain(p, w, dt: float) -> None:
    """A pericardial laceration lets pericardial blood escape to the left pleura (implicit)."""
    hole = p.flags.get("pericardial_hole", 0.0)
    v = p.cv.space.get("pericardial", 0.0)
    if hole <= 0.0 or v <= 0.0:
        return
    cp = w.data.t("circulation/cardio")["pericardium"]
    g = hole * cp["hole_g_ml_s_mmhg"]
    e = math.exp(v / cp["b_ml"])
    pp = cp["a_mmhg"] * (e - 1.0)
    dpdv = cp["a_mmhg"] * e / cp["b_ml"]
    dv = g * pp * dt / (1.0 + g * dt * dpdv)
    if dv > v:
        dv = v
    p.cv.space["pericardial"] = v - dv
    p.resp.pleura[0].blood_ml += dv


def update_pericardium(p, w) -> None:
    cp = w.data.t("circulation/cardio")["pericardium"]
    v = p.cv.space.get("pericardial", 0.0)
    p.cv.p_peri = cp["a_mmhg"] * (math.exp(v / cp["b_ml"]) - 1.0)
