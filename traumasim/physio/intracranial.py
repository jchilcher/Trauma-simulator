"""Intracranial dynamics (spec 10.1): volumes, ICP per space, CSF buffering, cerebral
blood volume, edema, herniation and the compression it causes.

Three spaces: supratentorial left (0), right (1) and infratentorial (2). The added volume
(hematomas, edema, cerebral blood volume change) minus the compensatory volume already
displaced (CSF absorbed or pushed into the spinal sac, compressed venous blood) sets the
global pressure through Marmarou's exponential P-V relation, P = P_rest exp(k V) with
k = ln 10 / PVI. CSF is formed at a constant rate and absorbed in proportion to ICP above
sagittal sinus pressure, so slowly growing masses are buffered until the reserve is used
up, after which pressure climbs exponentially (Monro-Kellie). Spaces communicate only
partially: a space whose mass exceeds its share runs higher, and the gradients drive
herniation. Herniation compresses regions in rostro-caudal order (spec 10.2).
"""
from __future__ import annotations

import math

LN10 = 2.302585092994046


def _ramp(x: float, a: float, b: float) -> float:
    if b <= a:
        return 1.0 if x >= b else 0.0
    t = (x - a) / (b - a)
    if t < 0.0:
        return 0.0
    if t > 1.0:
        return 1.0
    return t


def init(p, w) -> None:
    it = w.data.t("physiology/intracranial")
    n = p.neuro
    n.icp_rest = it["pss_mmhg"] + it["csf_outflow_r_mmhg_min_ml"] * it["csf_formation_ml_min"]
    n.icp = n.icp_rest
    n.icp_space = [n.icp_rest, n.icp_rest, n.icp_rest]
    n.elastance = LN10 / it["pvi_ml"]
    n.mass_ml = [0.0, 0.0, 0.0]
    n.edema_ml = [0.0, 0.0, 0.0]


def update_edema(p, w, dt: float) -> None:
    """Vasogenic (contusion, diffuse injury) and cytotoxic (ischemic) edema per region."""
    ed = w.data.t("physiology/intracranial")["edema"]
    n = p.neuro
    grow = ed["grow_tau_h"] * 3600.0
    res = ed["resolve_tau_h"] * 3600.0
    gain = ed["ischemia_rate_gain"]
    for r in n.regions:
        tgt = (ed["contusion_ml"] * r.contusion + ed["dai_ml_per_region"] * n.dai
               + ed["ischemic_ml_per_region"] * r.damage_irreversible
               + ed["energy_failure_ml_per_region"] * (1.0 - r.energy_reserve))
        if tgt > r.edema_ml:
            tau = grow / (1.0 + gain * (1.0 - r.energy_reserve))
        else:
            tau = res
        r.edema_ml = tgt + (r.edema_ml - tgt) * math.exp(-dt / tau)


def step(p, w, dt: float) -> None:
    it = w.data.t("physiology/intracranial")
    n = p.neuro
    cv = p.cv
    k = n.elastance
    frac = it["space_fraction"]
    rs = it["region_space"]
    update_edema(p, w, dt)
    e0 = 0.0
    e1 = 0.0
    e2 = 0.0
    for j in range(len(n.regions)):
        v = n.regions[j].edema_ml
        wj = rs[j]
        e0 += v * wj[0]
        e1 += v * wj[1]
        e2 += v * wj[2]
    # osmotherapy (hypertonic saline, mannitol) raises serum osmolality and draws free
    # water out of brain tissue, shrinking the edema that drives ICP
    osm = p.blood.sodium_load_meq * 2.0 + p.fluids.mannitol_osm
    if osm > 0.0:
        ed = it["edema"]
        red = ed.get("osmo_reduction_per_osm", 0.0015) * osm
        cap = ed.get("osmo_reduction_max", 0.45)
        if red > cap:
            red = cap
        f_osm = 1.0 - red
        e0 *= f_osm
        e1 *= f_osm
        e2 *= f_osm
    n.edema_ml[0] = e0
    n.edema_ml[1] = e1
    n.edema_ml[2] = e2
    # cerebral blood volume: arterial calibre follows the autoregulatory resistance
    # (vasodilation raises CBV), venous volume follows outflow obstruction and posture
    cb = it["cbv"]
    bi = w.data.circ.region_index.get("brain", 0)
    au = cv.auto[bi] if cv.auto else 1.0
    if au < cb["auto_min"]:
        au = cb["auto_min"]
    cbv = cb["arterial_ml"] * (1.0 / math.sqrt(au) - 1.0)
    cbv += cb["venous_ml"] * cb["venous_obstruction_frac"] * n.venous_obstruction
    if n.head_elevated:
        cbv -= cb["venous_ml"] * cb["head_elevation_frac"]
    n.cbv_delta_ml = cbv
    sah = n.hem_sah
    m0 = n.hem_epidural[0] + n.hem_subdural[0] + n.hem_iph[0] + e0 + (sah + cbv) * frac[0]
    m1 = n.hem_epidural[1] + n.hem_subdural[1] + n.hem_iph[1] + e1 + (sah + cbv) * frac[1]
    m2 = n.hem_epidural[2] + n.hem_subdural[2] + n.hem_iph[2] + e2 + (sah + cbv) * frac[2]
    n.mass_ml[0] = m0
    n.mass_ml[1] = m1
    n.mass_ml[2] = m2
    mtot = m0 + m1 + m2
    # CSF and venous compensation (linearly implicit in the exponential)
    r0 = it["csf_outflow_r_mmhg_min_ml"] * (1.0 + it["sah_outflow_r_gain_per_10ml"] * sah / 10.0)
    pss = it["pss_mmhg"]
    form = it["csf_formation_ml_min"]
    pmax = it["icp_max_mmhg"]
    vmax = math.log(pmax / n.icp_rest) / k
    v = mtot - n.csf_displaced_ml
    if v > vmax:
        v = vmax
    icp_g = n.icp_rest * math.exp(k * v)
    flux = (icp_g - pss) / r0 - form
    dtm = dt / 60.0
    d = flux * dtm / (1.0 + k * icp_g * dtm / r0)
    c = n.csf_displaced_ml + d
    if c > it["csf_reserve_ml"]:
        c = it["csf_reserve_ml"]
    if c < -it["csf_excess_max_ml"]:
        c = -it["csf_excess_max_ml"]
    n.csf_displaced_ml = c
    v = mtot - c
    # partial communication between spaces
    lam = it["compartment_coupling"]
    tot = 0.0
    ms = (m0, m1, m2)
    for s in range(3):
        ve = v + lam * (ms[s] / frac[s] - mtot)
        if ve > vmax:
            ve = vmax
        ps = n.icp_rest * math.exp(k * ve)
        n.icp_space[s] = ps
        tot += frac[s] * ps
    n.icp = tot
    herniation(p, w, dt)
    compression(p, w)


def herniation(p, w, dt: float) -> None:
    h = w.data.t("physiology/intracranial")["herniation"]
    n = p.neuro
    pl = n.icp_space[0]
    pr = n.icp_space[1]
    pi = n.icp_space[2]
    sub = h["subfalcine"]
    un = h["uncal"]
    ce = h["central"]
    to = h["tonsillar"]
    sup = 0.5 * (pl + pr)
    drivers = (
        (abs(pl - pr) - sub["thr"]) / sub["scale"] * sub["rate_per_min"],
        (pl - pi - un["thr"]) / un["scale"] * un["rate_per_min"],
        (pr - pi - un["thr"]) / un["scale"] * un["rate_per_min"],
        (sup - ce["icp_thr"]) / ce["scale"] * ce["rate_per_min"],
        (pi - to["icp_thr"]) / to["scale"] * to["rate_per_min"],
    )
    rec = h["recover_rate_per_min"]
    fixed = h["fixed_above"]
    for j in range(5):
        x = n.hern[j]
        r = drivers[j]
        if r > 0.0:
            x += r * dt / 60.0
        elif x > 0.0 and x < fixed:
            x -= rec * dt / 60.0 * (1.0 - x)
        if x < 0.0:
            x = 0.0
        if x > 1.0:
            x = 1.0
        n.hern[j] = x


def compression(p, w) -> None:
    """Mass effect and herniation as a compression fraction per brain region and CN III."""
    cm = w.data.t("physiology/intracranial")["compression"]
    n = p.neuro
    rg = n.regions
    nr = len(rg)
    keep = [1.0] * nr
    hm = cm["hemisphere_mass_ml"]
    hmax = cm["hemisphere_max"]
    for s in (0, 1):
        c = hmax * _ramp(n.mass_ml[s], hm[0], hm[1])
        keep[s] *= 1.0 - c
        keep[2 + s] *= 1.0 - c
    sf = n.hern[0] * cm["subfalcine_cortex"]
    if n.mass_ml[0] >= n.mass_ml[1]:
        keep[0] *= 1.0 - sf
    else:
        keep[1] *= 1.0 - sf
    uc = cm["uncal_cn3"]
    um = cm["uncal_midbrain"]
    for s in (0, 1):
        hu = n.hern[1 + s]
        n.eyes[s].cn3 = 1.0 - _ramp(hu, uc[0], uc[1])
        keep[5] *= 1.0 - cm["uncal_midbrain_max"] * _ramp(hu, um[0], um[1])
        # ipsilateral cerebral peduncle: contralateral weakness
        keep[2 + s] *= 1.0 - cm["uncal_peduncle_max"] * _ramp(hu, uc[0], uc[1] + 0.3)
    hc = n.hern[3]
    for e in cm["central"]:
        j = int(e[0])
        keep[j] *= 1.0 - _ramp(hc, e[1], e[2])
    tm = cm["tonsillar_medulla"]
    ht = _ramp(n.hern[4], tm[0], tm[1])
    keep[8] *= 1.0 - ht
    keep[7] *= 1.0 - 0.5 * ht
    for j in range(nr):
        rg[j].compression = 1.0 - keep[j]
