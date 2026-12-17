"""Fluid compartments (spec 8.5): infusions, Starling exchange, lymph, urine.

Transcapillary filtration J = Kf [(Pc - Pi) - sigma (pi_p - pi_i)] with plasma oncotic
pressure from protein concentration (Landis-Pappenheimer). The baseline interstitial
pressure is set so that filtration equals lymph flow at rest. Capillary pressure is a
weighted mean over the exchanging vascular beds.
"""
from __future__ import annotations

import math

from traumasim.physio import blood as bloodmod

# exchanging regions and their weight in whole-body filtration (brain excluded: BBB)
EXCHANGE_W = {"arm_L": 0.06, "arm_R": 0.06, "splanchnic": 0.30, "renal": 0.05, "trunk": 0.33,
              "leg_L": 0.10, "leg_R": 0.10}


def capillary_pressure(p, w, postural: bool = True) -> float:
    """Mean capillary pressure over the exchanging beds, at the tissue.

    The circulation solves in pressures referenced to the heart and represents the postural
    column as a negative external pressure on the dependent compartments (circulation.step:
    ext = -hh), so cv.ven_p and cv.bed_p below the heart read lower than the pressure the
    tissue actually sees -- by exactly that column. Starling exchange happens at the tissue,
    so the column has to be added back, or standing *reduces* capillary pressure and an
    upright casualty refills their plasma from the interstitium instead of filtering into it.
    The fraction transmitted is the circulation's own standing_pool_frac: the capillary bed
    is shielded from the full column by precapillary (veno-arteriolar) tone and the venous
    valves, unlike a severed artery, which sees all of it. Pass postural=False for the
    recumbent reference pressure that calibrates the baseline interstitial pressure."""
    ci = w.data.circ
    cf2 = w.data.t("circulation/fluids")
    cf = cf2["capillary_p_frac"]
    cv = p.cv
    ph = 0.0
    if postural and cv.pose_hydro_f > 0.0:
        cp = w.data.t("circulation/cardio")
        ph = cv.pose_hydro_f * cf2["capillary_pose_transmit"] * cp["mmhg_per_m_blood"]
    s = 0.0
    sw = 0.0
    for i in range(len(ci.regions)):
        wt = EXCHANGE_W.get(ci.regions[i], 0.0)
        if wt <= 0.0:
            continue
        pv = cv.ven_p[i]
        s += wt * (pv + cf * (cv.bed_p[i] - pv) - ci.hydro[i] * ph)
        sw += wt
    return s / sw if sw > 0.0 else 15.0


def init_fluids(p, w) -> None:
    ft = w.data.t("circulation/fluids")
    bt = w.data.t("patients/baselines")
    f = p.fluids
    b = p.base
    m = p.demographics.mass_kg
    f.interstitial_ml = b.ecf_l * 1000.0 * bt["interstitial_frac_of_ecf"]
    f.interstitial0_ml = f.interstitial_ml
    f.intracellular_ml = bt["icf_l_per_kg"] * m * 1000.0
    pc0 = capillary_pressure(p, w, postural=False)
    f.capillary_p = pc0
    pip = bloodmod.landis_pappenheimer(p.blood.protein_g_dl)
    f.pi_plasma0 = pip
    j0 = ft["lymph_ml_min"]
    f.pi0 = pc0 - ft["sigma"] * (pip - ft["oncotic_interstitial_mmhg"]) - j0 / ft["kf_ml_min_mmhg"]
    f.p_interstitial = f.pi0
    f.urine_ml_h = ft["urine_base_ml_kg_h"] * m
    f.plasma0_ml = bloodmod.volume(p) - p.blood.rbc_ml


def infusion_target(p, w, inf) -> int:
    ci = w.data.circ
    site = inf.site
    if site in ci.index:
        return ci.index[site]
    return ci.index.get("arm_L_ven", 0)


def run_infusions(p, w, dt: float) -> float:
    """Advance active infusions; returns volume added (mL)."""
    if not p.infusions:
        return 0.0
    ci = w.data.circ
    total = 0.0
    keep = []
    for inf in p.infusions:
        v = inf.rate_ml_s * dt
        if v > inf.remaining_ml:
            v = inf.remaining_ml
        if v > 0.0:
            k = infusion_target(p, w, inf)
            bloodmod.add_volume(p, ci, v, k)
            p.flags["_inf_temp"] = inf.temp_c
            bloodmod.add_product(p, w, inf.fluid, v)
            inf.remaining_ml -= v
            inf.given_ml += v
            total += v
        if inf.remaining_ml > 1e-9:
            keep.append(inf)
        else:
            p.flags["infusion_done_" + inf.fluid] = w.t
    p.infusions = keep
    p.blood.infused_ml += total
    return total


def step(p, w, dt: float) -> None:
    """Starling exchange, lymph and urine over dt (seconds)."""
    ft = w.data.t("circulation/fluids")
    f = p.fluids
    b = p.blood
    ci = w.data.circ
    m = p.demographics.mass_kg
    dtm = dt / 60.0
    v = bloodmod.volume(p)
    plasma = v - b.rbc_ml
    pc = capillary_pressure(p, w)
    f.capillary_p = pc
    pip = bloodmod.landis_pappenheimer(b.protein_g_dl)
    leak = f.leak
    kf = ft["kf_ml_min_mmhg"] * (1.0 + leak * (ft["leak_kf_mult"] - 1.0))
    sig = ft["sigma"] * (1.0 - leak * ft["leak_sigma_drop"])
    pis = f.pi0 + (f.interstitial_ml - f.interstitial0_ml) / ft["interstitial_compliance_ml_mmhg"]
    f.p_interstitial = pis
    j = kf * ((pc - pis) - sig * (pip - ft["oncotic_interstitial_mmhg"]))
    lymph = ft["lymph_ml_min"] + ft["lymph_gain_per_mmhg"] * (pis - f.pi0)
    if lymph < 0.0:
        lymph = 0.0
    net_in = (lymph - j) * dtm
    # never pull more than the interstitium can give or more than half the plasma
    if net_in > 0.5 * f.interstitial_ml:
        net_in = 0.5 * f.interstitial_ml
    if -net_in > 0.2 * plasma:
        net_in = -0.2 * plasma
    f.interstitial_ml -= net_in
    f.refill_ml_min = net_in / dtm if dtm > 0.0 else 0.0
    # protein lost with capillary leak (burns, severe shock)
    if leak > 0.0:
        b.protein_g *= math.exp(-leak * ft["leak_protein_frac_per_h"] * dt / 3600.0)
    # osmotic water shift from intracellular space (hypertonic saline, mannitol)
    osm = b.sodium_load_meq * 2.0 + f.mannitol_osm
    shift = 0.0
    if osm != 0.0:
        tbw = f.intracellular_ml + f.interstitial_ml + plasma
        target = osm / ft["plasma_osm"] * 1000.0 * f.intracellular_ml / tbw
        shift = (target - f.osmotic_shift_ml) * (1.0 - math.exp(-dt / (ft["osmotic_tau_min"] * 60.0)))
        f.osmotic_shift_ml += shift
        f.intracellular_ml -= shift
    # urine
    mp = p.cv.map
    lo = ft["urine_map_zero"]
    hi = ft["urine_map_full"]
    rf = (mp - lo) / (hi - lo)
    if rf < 0.0:
        rf = 0.0
    if rf > 1.0:
        rf = 1.0
    pv_ratio = plasma / f.plasma0_ml if f.plasma0_ml > 0.0 else 1.0
    vf = math.exp(ft["urine_volume_gain"] * (pv_ratio - 1.0) * 2.5)
    if vf > 6.0:
        vf = 6.0
    base = ft["urine_base_ml_kg_h"] * m / 60.0
    uo = base * rf * vf * p.metabolic.renal_function
    if f.mannitol_osm > 0.0:
        g = f.mannitol_osm * 0.182
        exc = g / (ft["mannitol_tau_h"] * 60.0)
        uo += exc * ft["mannitol_ml_per_g"] * (0.3 + 0.7 * rf)
        f.mannitol_osm *= math.exp(-dt / (ft["mannitol_tau_h"] * 3600.0))
    if f.osmotic_shift_ml > 0.0 and b.sodium_load_meq <= 0.0 and f.mannitol_osm <= 1.0:
        dec = f.osmotic_shift_ml * (1.0 - math.exp(-dt / (ft["osmotic_clear_h"] * 3600.0)))
        f.osmotic_shift_ml -= dec
        f.intracellular_ml += dec
        shift -= dec
    if b.sodium_load_meq > 0.0:
        b.sodium_load_meq *= math.exp(-dt / (ft["osmotic_clear_h"] * 3600.0))
    uv = uo * dtm
    ecf = plasma + f.interstitial_ml
    sp = shift * plasma / ecf if ecf > 0.0 else 0.0
    f.interstitial_ml += shift - sp
    if uv > 0.2 * plasma:
        uv = 0.2 * plasma
    f.urine_total_ml += uv
    f.urine_ml_h = uv / dtm * 60.0 if dtm > 0.0 else 0.0
    dv = net_in + sp - uv
    bloodmod.add_volume(p, ci, dv, -1)
    b.refill_ml += net_in + sp
    b.urine_ml += uv
    # capillary leak: burns (set by injury) and prolonged severe shock
    target = p.flags.get("burn_leak", 0.0)
    shock = (b.lactate - ft["shock_leak_lactate"]) / 10.0
    if shock > target:
        target = shock
    if target > 1.0:
        target = 1.0
    if target < 0.0:
        target = 0.0
    tau = ft["leak_tau_min"] * 60.0
    f.leak += (target - f.leak) * (1.0 - math.exp(-dt / tau))
