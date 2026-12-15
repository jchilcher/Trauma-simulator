"""Blood composition (spec 8.4): amounts tracked per patient, concentrations derived.

Amount fields: rbc_ml, platelet_amt (1e9/L x mL), fib_amt (g/L x mL plasma),
factor_amt (activity x mL plasma), protein_g, citrate_mmol (ECF), k_load_meq.
Whole-blood losses remove every amount in proportion. Infusions add product composition.
"""
from __future__ import annotations

import math


def landis_pappenheimer(c_g_dl: float) -> float:
    """Plasma colloid oncotic pressure (mmHg) from protein concentration (g/dL)."""
    if c_g_dl < 0.0:
        c_g_dl = 0.0
    return 2.1 * c_g_dl + 0.16 * c_g_dl * c_g_dl + 0.009 * c_g_dl * c_g_dl * c_g_dl


def volume(p) -> float:
    s = 0.0
    for v in p.cv.vol:
        s += v
    return s


def derive(p, w) -> None:
    """Concentrations from amounts."""
    b = p.blood
    v = volume(p)
    if v < 1.0:
        v = 1.0
    plasma = v - b.rbc_ml
    if plasma < 1.0:
        plasma = 1.0
    b.hct = b.rbc_ml / v
    mchc = w.data.t("circulation/blood")["mchc"]
    b.hb = b.hct * mchc
    b.platelets = b.platelet_amt / v
    b.fibrinogen = b.fib_amt / plasma
    b.factor_activity = b.factor_amt / plasma
    b.protein_g_dl = b.protein_g / plasma * 100.0
    b.dilution_fraction = b.infused_crystalloid_ml / (b.initial_ml + b.infused_crystalloid_ml) if b.infused_crystalloid_ml > 0.0 else 0.0


def remove_whole(p, vol_ml: float, v_before: float) -> None:
    """Whole-blood loss: all intravascular amounts fall in proportion."""
    if vol_ml <= 0.0 or v_before <= 0.0:
        return
    f = vol_ml / v_before
    if f > 1.0:
        f = 1.0
    k = 1.0 - f
    b = p.blood
    b.rbc_ml *= k
    b.platelet_amt *= k
    b.fib_amt *= k
    b.factor_amt *= k
    b.protein_g *= k
    # solutes held in the extracellular fluid leave with the plasma part of the loss
    ecf = p.base.ecf_l * 1000.0
    if ecf > 0.0:
        fe = vol_ml * (1.0 - b.hct) / ecf
        if fe > 1.0:
            fe = 1.0
        ke = 1.0 - fe
        b.citrate_mmol *= ke
        b.k_load_meq *= ke
        b.ca_supp_mmol *= ke


def remove_plasma_water(p, vol_ml: float) -> None:
    """Protein-free fluid leaving the plasma (filtration, urine): amounts unchanged."""
    return


def add_product(p, w, product: str, vol_ml: float) -> None:
    """Add the non-volume composition of an infused product."""
    if vol_ml <= 0.0:
        return
    pr = w.data.t("circulation/blood")["products"][product]
    b = p.blood
    b.rbc_ml += pr["hct"] * vol_ml
    b.infused_rbc_ml += pr["hct"] * vol_ml
    b.platelet_amt += pr["platelets"] * vol_ml
    b.fib_amt += pr["fib"] * vol_ml * (1.0 - pr["hct"])
    b.factor_amt += pr["factor"] * vol_ml * (1.0 - pr["hct"])
    b.protein_g += pr["protein_g_dl"] * vol_ml / 100.0
    b.citrate_mmol += pr["citrate_mmol_l"] * vol_ml / 1000.0
    b.k_load_meq += pr["k_meq_l"] * vol_ml / 1000.0
    b.lactate_load_mmol += pr["lactate_mmol_l"] * vol_ml / 1000.0
    b.glucose_load_mg += pr["glucose_mg_dl"] * vol_ml / 100.0
    b.sodium_load_meq += (pr["sodium_meq_l"] - w.data.t("circulation/blood")["osmotic_sodium_meq_l"]) * vol_ml / 1000.0
    ecf_ml = p.base.ecf_l * 1000.0
    # dilution of extracellular bicarbonate by the product's effective bicarbonate content
    b.acid_other += (b.hco3 - pr["hco3_eff"]) * vol_ml / (ecf_ml + vol_ml)
    if pr["hct"] <= 0.0 and pr["protein_g_dl"] <= 0.0:
        b.infused_crystalloid_ml += vol_ml
    if product == "mannitol":
        p.fluids.mannitol_osm += 0.2 * vol_ml * 1000.0 / 182.0
    p.thermal.infusion_heat_j += vol_ml * 1.0 * 3.6 * (pr_temp(p, pr) - p.thermal.blood_c)


def pr_temp(p, pr: dict) -> float:
    return p.flags.get("_inf_temp", pr["temp_c"])


def add_volume(p, ci, dv: float, comp: int) -> None:
    """Put dv mL into compartment comp, or spread over systemic capacitance if comp < 0."""
    vol = p.cv.vol
    if comp >= 0:
        vol[comp] += dv
        return
    _spread(p, ci, dv)


def _spread(p, ci, dv: float) -> None:
    vol = p.cv.vol
    c = p.cv.c
    tot = 0.0
    for k in range(len(vol)):
        kd = ci.kind_of[k]
        if kd >= 4 and kd != 3:
            tot += c[k]
    if tot <= 0.0:
        return
    if dv < 0.0:
        # never draw a compartment below zero
        avail = 0.0
        for k in range(len(vol)):
            kd = ci.kind_of[k]
            if kd >= 4 and kd != 3:
                avail += vol[k]
        if -dv > 0.9 * avail:
            dv = -0.9 * avail
    rem = dv
    last = -1
    for k in range(len(vol)):
        kd = ci.kind_of[k]
        if kd >= 4 and kd != 3:
            d = dv * c[k] / tot
            vol[k] += d
            rem -= d
            last = k
    if last >= 0:
        vol[last] += rem


def ionized_calcium(p, w) -> None:
    """iCa from citrate chelation, supplemental calcium and pH (spec 8.4, 9.5)."""
    bt = w.data.t("circulation/blood")
    b = p.blood
    ecf = p.base.ecf_l
    cit = b.citrate_mmol / ecf
    ca = b.ca_supp_mmol / ecf
    ica = bt["ica_normal"] - bt["citrate_ica_per_mmol_l"] * cit + bt["ca_ionized_frac"] * ca
    ica -= bt["ica_per_ph"] * (b.ph - 7.4)
    if ica < 0.3:
        ica = 0.3
    b.ica = ica


def clear_citrate(p, w, dt: float) -> None:
    """Hepatic citrate metabolism (slowed by low splanchnic flow and hypothermia);
    supplemental calcium redistributes."""
    bt = w.data.t("circulation/blood")
    b = p.blood
    hep = p.metabolic.hepatic_function
    tau = bt["citrate_tau_min"] * 60.0
    k = hep / tau
    b.citrate_mmol *= math.exp(-k * dt)
    b.ca_supp_mmol *= math.exp(-dt / (bt["ca_supp_tau_min"] * 60.0))
