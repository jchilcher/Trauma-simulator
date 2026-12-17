"""Resting-state initialization of all physiological subsystems.

The circulation is calibrated so the patient's baseline (cardiac output from cardiac
index and body surface area, heart rate, MAP set point, reference compartment pressures)
is an exact steady state of the T2 model: resistances come from baseline flows and
pressure drops, the EDPVR scale of each ventricle is fitted so the cardiac block ejects
the baseline stroke volume at the reference filling pressure, and the volume left over
after the heart model is spread into venous unstressed volume.
"""
from __future__ import annotations

import math

from traumasim.physio import blood as bloodmod
from traumasim.physio import fluids as fluidsmod
from traumasim.physio import intracranial as intracranialmod
from traumasim.physio.circulation import fill_factor, map_form
from traumasim.physio.gas import sat_from_po2


def init_circulation(p, w) -> None:
    data = w.data
    ci = data.circ
    cp = data.t("circulation/cardio")
    rt = data.t("physiology/respiration")
    cv = p.cv
    b = p.base
    n = len(ci.names)
    nreg = len(ci.regions)
    scale = b.blood_volume_ml / ci.ref_bv
    pit0 = rt["pleural_normal_mmhg"]
    q0 = cp["cardiac_index_l_min_m2"] * b.bsa_m2 * 1000.0 / 60.0
    hr0 = b.hr
    sv0 = q0 * 60.0 / hr0
    map0 = b.map_set
    rap0 = cp["rap0"]
    lap0 = cp["lap0"]
    ppa0 = cp["ppa0"]
    ppv0 = cp["ppv0"]
    pref = list(ci.p_ref)
    pref[ci.aorta] = map0
    pref[ci.pa] = ppa0
    pref[ci.pv] = ppv0
    pref[ci.heart] = rap0
    ext = [0.0] * n
    for k in range(n):
        if ci.thoracic[k]:
            ext[k] = pit0
    cv.c = [ci.c[k] * scale for k in range(n)]
    cv.q0 = q0
    cv.hr0 = hr0
    cv.sv0 = sv0
    cv.map0 = map0
    cv.rap0 = rap0
    # regional resistances from baseline flow fractions and pressure drops
    ff_sum = 0.0
    for i in range(nreg):
        ff_sum += ci.flow_frac[i]
    cv.ra0 = [0.0] * nreg
    cv.rv = [0.0] * nreg
    cv.rd = [0.0] * nreg
    icp0 = p.neuro.icp
    q_svc = 0.0
    q_ivc = 0.0
    flows = [0.0] * nreg
    for i in range(nreg):
        qi = q0 * ci.flow_frac[i] / ff_sum
        flows[i] = qi
        pb = pref[ci.bed[i]]
        pv = pref[ci.ven[i]]
        pc = pref[ci.drain[i]]
        if ci.regions[i] == "brain" and icp0 > pc:
            pc = icp0
        cv.ra0[i] = (map0 - pb) / qi
        cv.rv[i] = (pb - pv) / qi
        cv.rd[i] = (pv - pc) / qi
        if ci.drain[i] == ci.svc:
            q_svc += qi
        else:
            q_ivc += qi
    cv.r_svc = (pref[ci.svc] - rap0) / q_svc
    cv.r_ivca = (pref[ci.ivc_abd] - pref[ci.ivc_thor]) / q_ivc
    cv.r_ivct = (pref[ci.ivc_thor] - rap0) / q_ivc
    cv.r_pv = (ppv0 - lap0) / q0
    cv.r_pa = (ppa0 - ppv0) / q0
    # pulse compliance (stiffer with age)
    age = p.demographics.age
    stiff = 1.0 + cp["age_stiffening_per_y_over_30"] * (age - 30.0 if age > 30.0 else 0.0)
    pp0 = cp["pp0"] * stiff
    cv.pp0 = pp0
    cv.c_pp = sv0 / pp0
    # fit ventricular EDPVR scales so the block ejects sv0 at the reference pressures
    lv = cp["lv"]
    rv = cp["rv"]
    ff0 = fill_factor(hr0, cp)
    fm = map_form(hr0, cp)
    sbp0 = map0 + (1.0 - fm) * pp0
    pext0 = pit0
    pes_l = cp["pes_frac_sbp"] * sbp0 - pext0
    esv_l = lv["v0s"] + pes_l / lv["emax"]
    edv_l = esv_l + sv0 / ff0
    cv.lv_a = (lap0 - pext0) / (math.exp(lv["k"] * (edv_l - lv["v0d"])) - 1.0)
    pes_r = cp["pa_sys_per_mean"] * ppa0 - pext0
    esv_r = rv["v0s"] + pes_r / rv["emax"]
    edv_r = esv_r + sv0 / ff0
    cv.rv_a = (rap0 - pext0) / (math.exp(rv["k"] * (edv_r - rv["v0d"])) - 1.0)
    at = cp["atria"]
    vheart = esv_l + esv_r + sv0 + 2.0 * at["v0"] + at["c"] * ((rap0 - pext0) + (lap0 - pext0))
    # volumes and unstressed volumes
    vol = [0.0] * n
    v0 = [0.0] * n
    for k in range(n):
        if k == ci.heart:
            vol[k] = vheart
            v0[k] = 0.0
            continue
        vol[k] = ci.v_ref[k] * scale
        v0[k] = vol[k] - cv.c[k] * (pref[k] - ext[k])
    tot = 0.0
    for k in range(n):
        tot += vol[k]
    resid = b.blood_volume_ml - tot
    ctot = 0.0
    for k in range(n):
        if ci.kind_of[k] == 11:
            ctot += cv.c[k]
    for k in range(n):
        if ci.kind_of[k] == 11:
            d = resid * cv.c[k] / ctot
            vol[k] += d
            v0[k] += d
    cv.vol = vol
    cv.v0b = v0
    cv.p = pref
    cv.flows = flows
    cv.q_out = list(flows)
    cv.art_p = [map0 - (1.0 - cp["conduit_pf_default"]) * (map0 - pref[ci.bed[i]]) for i in range(nreg)]
    cv.bed_p = [pref[ci.bed[i]] for i in range(nreg)]
    cv.ven_p = [pref[ci.ven[i]] for i in range(nreg)]
    cv.auto = [1.0] * nreg
    cv.region_r = [1.0] * nreg
    cv.cuff_p = [0.0] * nreg
    cv.cuff_y = [0.0] * nreg
    cv.q = q0
    cv.co = q0 * 0.06
    cv.hr = hr0
    cv.sv = sv0
    cv.map = map0
    cv.sbp = sbp0
    cv.dbp = map0 - fm * pp0
    cv.pulse_pressure = pp0
    cv.cvp = rap0
    cv.lap = lap0
    cv.ppa = ppa0
    cv.ppv = ppv0
    cv.esv_l = esv_l
    cv.esv_r = esv_r
    cv.edv_l = esv_l + sv0
    cv.edv_r = esv_r + sv0
    cv.v_heart_model = vheart
    cv.contractility = 1.0
    cv.svr = (map0 - rap0) / q0
    cv.coronary_pp = cv.dbp - lap0
    cv.shock_index = hr0 / sbp0
    cv.space = {}
    cv.pumping = True
    stressed = 0.0
    ctot = 0.0
    for k in range(n):
        if k in (ci.heart, ci.pa, ci.pv):
            continue
        stressed += vol[k] - v0[k]
        ctot += cv.c[k]
    cv.pmsf = stressed / ctot
    b.stressed_ml = stressed
    b.unstressed_ml = b.blood_volume_ml - stressed
    b.co_ml_s = q0
    b.sv_ml = sv0


def init_physiology(p, world, overrides: dict) -> None:
    w = world
    data = w.data
    b = p.base
    bt = data.t("circulation/blood")
    at = data.t("circulation/autonomic")
    rt = data.t("physiology/respiration")
    ci = data.circ
    nreg = len(ci.regions)
    # autonomic resting state
    au = p.autonomic
    au.symp = at["s0"]
    au.catechol = at["s0"]
    au.para = at["p0"]
    au.cardiac_symp = at["s0"]
    au.stress = at["s0"]
    au.tone_r = [at["s0"]] * nreg
    au.tone_v = [at["s0"]] * nreg
    au.hr_target = b.hr
    p.neuro.cord_region = [1.0] * nreg
    p.neuro.excitability = [0.0, 0.0]
    p.neuro.limb_path = [1.0, 1.0, 1.0, 1.0]
    p.neuro.limb_testable = [True, True, True, True]
    p.neuro.cord_cum = [1.0] * 30
    p.neuro.cord_seg = [1.0] * 6
    intracranialmod.init(p, w)
    p.neuro.cpp = b.map_set - p.neuro.icp
    # clothing (default ensemble unless the spawn overrode it) and thermal resting state
    if not p.clothing:
        from traumasim.core.patient import Covering
        for c in w.data.t("patients/clothing")["default"]:
            cov = Covering()
            cov.id = c["id"]
            cov.regions = list(c["regions"])
            cov.clo = c["clo"]
            cov.kind = c.get("kind", "clothing")
            cov.wet = c.get("wet", 0.0)
            p.clothing.append(cov)
    wc = overrides.get("wet_clothing")
    if wc is not None:
        for cov in p.clothing:
            cov.wet = float(wc)
    from traumasim.physio import thermal as thermalmod
    thermalmod.init(p, w)
    # respiration resting state
    r = p.resp
    r.p_it = rt["pleural_normal_mmhg"]
    for pl in r.pleura:
        pl.pressure = rt["pleural_normal_mmhg"]
    r.rr = b.rr
    r.vt = b.vt_ml
    r.dead_space = b.dead_space_ml
    r.va = (b.vt_ml - b.dead_space_ml) * b.rr
    r.ve = b.vt_ml * b.rr
    r.ve_demand = r.ve
    init_circulation(p, w)
    # blood composition
    bl = p.blood
    bv = b.blood_volume_ml
    bl.initial_ml = bv
    bl.rbc_ml = bv * b.hct
    plasma = bv - bl.rbc_ml
    bl.platelet_amt = b.platelets * bv
    bl.fib_amt = b.fibrinogen * plasma
    bl.factor_amt = 1.0 * plasma
    bl.protein_g = bt["protein_g_dl"] * plasma / 100.0
    bl.ica = bt["ica_normal"]
    bl.k = bt["k_normal"]
    bl.hco3 = bt["hco3_normal"]
    bl.lactate = bt["lactate_normal"]
    bl.glucose = b.glucose
    bl.ph = 7.40
    bloodmod.derive(p, w)
    # metabolism and gases: alveolar ventilation chosen so PaCO2 is 40 at rest
    m = p.metabolic
    m.vo2_demand = b.vo2_ml_min
    m.vo2 = b.vo2_ml_min
    m.vo2_uptake = b.vo2_ml_min
    m.vco2 = b.vco2_ml_min
    m.region_o2 = [1.0] * nreg
    m.ischemia_min = [0.0] * nreg
    va_l = 0.863 * b.vco2_ml_min / 40.0
    vt_alv = b.vt_ml - b.dead_space_ml
    b.rr = va_l * 1000.0 / vt_alv
    r.rr = b.rr
    r.va = va_l * 1000.0
    r.ve = b.rr * b.vt_ml
    r.ve_demand = r.ve
    r.paco2 = 40.0
    from traumasim.core.units import barometric_mmhg
    patm = barometric_mmhg(w.environment.altitude_m)
    rq = b.vco2_ml_min / b.vo2_ml_min
    cc = 0.863 * (1.0 - r.fio2 * (1.0 - rq)) / (patm - 47.0)
    r.fao2 = r.fio2 - cc * b.vo2_ml_min / va_l
    r.pao2_alv = r.fao2 * (patm - 47.0)
    r.pao2 = r.pao2_alv - 8.0
    r.sao2 = sat_from_po2(r.pao2, 37.0, 7.4, 40.0)
    r.spo2 = r.sao2
    m.cao2 = 1.34 * bl.hb * r.sao2 + 0.003 * r.pao2
    m.cao2_0 = m.cao2
    m.do2 = p.cv.q * 0.06 * m.cao2 * 10.0
    m.svo2 = r.sao2 * (1.0 - m.vo2 / m.do2)
    m.cvo2 = 1.34 * bl.hb * m.svo2
    r.etco2 = 38.0
    fluidsmod.init_fluids(p, w)
