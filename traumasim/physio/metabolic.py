"""Metabolism and acid-base (spec 9.4-9.5): VO2 demand and supply, regional O2 status,
lactate, bicarbonate, pH, base deficit, potassium, glucose.
"""
from __future__ import annotations

import math


def _relax_linear(x: float, prod: float, k: float, dt: float) -> float:
    """Exact step of dx/dt = prod - k x."""
    if k <= 1e-12:
        return x + prod * dt
    xinf = prod / k
    return xinf + (x - xinf) * math.exp(-k * dt)


def step(p, w, dt: float) -> None:
    mt = w.data.t("physiology/metabolism")
    m = p.metabolic
    b = p.blood
    cv = p.cv
    ci = w.data.circ
    mass = p.demographics.mass_kg
    temp = p.thermal.blood_c
    s0 = 0.2
    # demand
    dem = p.base.vo2_ml_min * (1.0 + mt["q10_per_c"]) ** (temp - 37.0)
    ds = p.autonomic.catechol - s0
    if ds > 0.0:
        dem *= 1.0 + mt["symp_vo2_gain"] * ds
    # Skeletal-muscle activity (shivering, convulsion, agitation) raises whole-body VO2,
    # but the extra demand is borne by the working muscle, not by the heart, brain or
    # viscera: keep it separate so it is distributed to the muscle beds below.
    dem_rest = dem
    dem *= 1.0 + p.thermal.shiver * (mt["shiver_vo2_mult"] - 1.0)
    dem *= m.seizure_mult
    dem *= 1.0 + 0.5 * m.agitation
    if p.status == 2:
        dem *= 0.05
        dem_rest *= 0.05
    m.vo2_demand = dem
    # delivery and supply-dependent consumption
    qlpm = cv.q * 0.06
    do2 = qlpm * m.cao2 * 10.0
    m.do2 = do2
    dcrit = mt["do2crit_ml_kg_min"] * mass * dem / p.base.vo2_ml_min
    if do2 >= dcrit:
        vo2 = dem
    else:
        vo2 = dem * do2 / dcrit if dcrit > 0.0 else 0.0
    # regional O2 status (supply over demand at maximal extraction). A region whose
    # flow falls below what maximal extraction can serve runs anaerobically even when
    # global delivery is above critical (vasoconstricted gut, skin and muscle).
    rd = mt["regional_demand_frac"]
    rx = mt["regional_max_extraction"]
    sw = mt["shiver_demand_frac"]
    muscle_extra = dem - dem_rest
    nreg = len(ci.regions)
    reg_def = 0.0
    trapped = 0.0
    sc = do2 / dcrit if dcrit > 0.0 and do2 < dcrit else 1.0
    for i in range(nreg):
        name = ci.regions[i]
        q = cv.flows[i] * 0.06
        di = q * m.cao2 * 10.0 * rx[name]
        need = dem_rest * rd[name] + muscle_extra * sw.get(name, 0.0)
        st = di / need if need > 0.0 else 1.0
        if st > 1.0:
            st = 1.0
        if st < 0.0:
            st = 0.0
        m.region_o2[i] = st
        # shortfall beyond what the global supply dependency already accounts for
        sh = need * (sc - st) if st < sc else 0.0
        if cv.cuff_p and cv.cuff_p[i] > 0.0 and cv.cuff_p[i] >= cv.sbp:
            trapped += sh
        else:
            reg_def += sh
    vo2 -= reg_def + trapped
    if vo2 < 0.0:
        vo2 = 0.0
    m.vo2 = vo2
    m.vo2_uptake = vo2
    m.vco2 = vo2 * 0.8 if vo2 > 0.0 else 0.0
    deficit = dem - vo2 - trapped
    m.o2_deficit = deficit
    m.o2_debt += deficit * dt / 60.0
    if deficit <= 0.0 and m.o2_debt > 0.0:
        m.o2_debt *= math.exp(-dt / 1800.0)
    spl = ci.region_index.get("splanchnic", 0)
    ren = ci.region_index.get("renal", 0)
    if do2 > 1e-6:
        m.svo2 = p.resp.sao2 * (1.0 - vo2 / do2)
    else:
        m.svo2 = 0.0
    if m.svo2 < 0.0:
        m.svo2 = 0.0
    m.cvo2 = 1.34 * b.hb * m.svo2
    hep = cv.flows[spl] / (cv.q0 * ci.flow_frac[spl]) if cv.q0 > 0.0 else 1.0
    if hep > 1.5:
        hep = 1.5
    # The liver meets a falling portal flow by extracting more oxygen (the hepatic arterial
    # buffer response), so its clearance does not fall as the product of flow and oxygen
    # sufficiency -- that penalised it twice and left lactate clearing at a third of normal
    # in shock, so an untreated burn climbed past 20 mmol/L. The geometric mean is the
    # partial compensation.
    hep = math.sqrt(hep * m.region_o2[spl])
    hep *= 1.0 - 0.06 * (37.0 - temp) if temp < 37.0 else 1.0
    if hep < 0.05:
        hep = 0.05
    m.hepatic_function = hep
    rf = m.region_o2[ren]
    m.renal_function = rf
    # lactate (mmol/L in total body water)
    vlac = mt["lactate_vd_l_per_kg"] * mass
    prod = mt["lactate_base_production_mmol_min"] * mass / 70.0
    if deficit > 0.0:
        prod += deficit * mt["lactate_mmol_per_ml_o2_deficit"]
    # beta-adrenergic aerobic glycolysis (stress hyperlactataemia)
    cx = p.autonomic.catechol - s0
    if cx > 0.0:
        prod += mt["lactate_catechol_mmol_min"] * cx * mass / 70.0
    prod += p.flags.get("lactate_add_mmol_min", 0.0)
    m.lactate_prod = prod
    if b.lactate_load_mmol > 0.0:
        add = b.lactate_load_mmol
        b.lactate_load_mmol = 0.0
        b.lactate += add / vlac
        b.acid_other -= mt["hco3_buffer_frac"] * add / vlac
    cl = mt["lactate_clearance_l_min"] * mass / 70.0 * hep
    lac0 = b.lactate
    b.lactate = _relax_linear(b.lactate, prod / vlac, cl / vlac, dt / 60.0)
    # bicarbonate: buffering of lactic acid plus other acid load (renal compensation slow)
    b.acid_other *= math.exp(-dt / (mt["renal_hco3_tau_h"] * 3600.0))
    hco3 = w.data.t("circulation/blood")["hco3_normal"]
    hco3 -= mt["hco3_buffer_frac"] * (b.lactate - w.data.t("circulation/blood")["lactate_normal"])
    hco3 -= b.acid_other
    if hco3 < 2.0:
        hco3 = 2.0
    b.hco3 = hco3
    pco2 = p.resp.paco2
    if pco2 < 5.0:
        pco2 = 5.0
    b.ph = 6.1 + math.log10(hco3 / (0.03 * pco2))
    be = 0.93 * (hco3 - 24.4 + 14.8 * (b.ph - 7.4))
    b.base_deficit = -be
    # potassium
    kd = mt["k_vd_l_per_kg"] * mass
    # an acute potassium load moves into cells within the hour (insulin, catecholamines)
    # and is excreted over hours
    b.k_load_meq *= math.exp(-dt * (1.0 / (mt["k_renal_tau_h"] * 3600.0) + 1.0 / (mt["k_cell_uptake_tau_min"] * 60.0)))
    kk = w.data.t("circulation/blood")["k_normal"] + mt["k_ph_shift"] * (7.4 - b.ph) / 0.1
    kk += b.k_load_meq / kd
    if kk < 1.5:
        kk = 1.5
    b.k = kk
    # glucose (mg/dL), volume of distribution in dL
    g = mt["glucose"]
    vg = g["vd_l_per_kg"] * mass * 10.0
    cat = p.autonomic.catechol - s0
    if cat < 0.0:
        cat = 0.0
    prod_g = g["base_production_mg_min"] * mass / 70.0 * (1.0 + g["catechol_gain"] * cat) * m.glycogen * hep ** 0.3
    if b.glucose_load_mg > 0.0:
        b.glucose += b.glucose_load_mg / vg
        b.glucose_load_mg = 0.0
    use0 = g["base_production_mg_min"] * mass / 70.0
    ins = 1.0 + g["insulin_gain"] * b.insulin_effect
    k_use = use0 / p.base.glucose * ins
    extra = use0 * (g["shiver_use"] * p.thermal.shiver + g["seizure_use"] * (m.seizure_mult - 1.0))
    b.glucose = _relax_linear(b.glucose, (prod_g - extra) / vg, k_use / vg, dt / 60.0)
    if b.glucose < 5.0:
        b.glucose = 5.0
    if dem > vo2 or p.thermal.shiver > 0.2:
        m.glycogen -= (p.thermal.shiver * 0.3 + (deficit / dem if dem > 0.0 else 0.0) * 0.2) * dt / 3600.0
        if m.glycogen < 0.05:
            m.glycogen = 0.05
    # ischemia accounting by region (minutes of O2 shortfall)
    for i in range(nreg):
        st = m.region_o2[i]
        if st < 0.95:
            m.ischemia_min[i] += (1.0 - st) * dt / 60.0
    lac_rate = (b.lactate - lac0) / dt * 60.0 if dt > 0.0 else 0.0
    m.lactate_rate = lac_rate
