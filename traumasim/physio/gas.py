"""Gas exchange and O2 transport (spec 9.4).

CO2: one body store, dPaCO2/dt = (VCO2 - VA*PaCO2/0.863)/K, solved exactly over dt.
O2: alveolar store at FRC, FRC dFA/dt = VA (FiO2 - FA) - c*VO2, solved exactly, with c
chosen so the steady state equals the alveolar gas equation. Arterial content from the
shunt equation; PaO2 by inverting the dissociation curve (Severinghaus 1979, with
temperature, pH and PCO2 shifts).
"""
from __future__ import annotations

import math

from traumasim.core.units import barometric_mmhg


def virtual_po2(po2: float, temp_c: float, ph: float, pco2: float) -> float:
    if pco2 < 1.0:
        pco2 = 1.0
    return po2 * 10.0 ** (0.024 * (37.0 - temp_c) + 0.40 * (ph - 7.40) + 0.06 * math.log10(40.0 / pco2))


def sat_from_po2(po2: float, temp_c: float, ph: float, pco2: float) -> float:
    pv = virtual_po2(po2, temp_c, ph, pco2)
    if pv <= 0.0:
        return 0.0
    return 1.0 / (23400.0 / (pv * pv * pv + 150.0 * pv) + 1.0)


def po2_from_virtual_sat(s: float) -> float:
    """Inverse of the plain Severinghaus curve (Cardano's root of P^3 + 150 P = y)."""
    if s <= 0.0:
        return 0.0
    if s >= 0.99999:
        s = 0.99999
    y = 23400.0 * s / (1.0 - s)
    # depressed cubic P^3 + pP + q = 0 with p = 150, q = -y
    q = -y
    disc = q * q / 4.0 + 125000.0
    sq = math.sqrt(disc)
    a = -q / 2.0 + sq
    bb = -q / 2.0 - sq
    ca = a ** (1.0 / 3.0)
    cb = -((-bb) ** (1.0 / 3.0)) if bb < 0.0 else bb ** (1.0 / 3.0)
    return ca + cb


def po2_from_content(ca: float, hb: float, temp_c: float, ph: float, pco2: float) -> float:
    """PaO2 such that 1.34 Hb S(P) + 0.003 P = ca (monotone; Newton on a good guess)."""
    if ca <= 0.0:
        return 0.0
    cap = 1.34 * hb
    shift = virtual_po2(1.0, temp_c, ph, pco2)
    p = 40.0
    for _ in range(3):
        s = (ca - 0.003 * p) / cap if cap > 0.0 else 0.0
        if s >= 0.999:
            p = (ca - cap * 0.999) / 0.003
            if p < 100.0:
                p = 100.0
            s = 0.999
        else:
            if s < 0.0:
                s = 0.0
            p = po2_from_virtual_sat(s) / shift
    for _ in range(4):
        f = cap * sat_from_po2(p, temp_c, ph, pco2) + 0.003 * p - ca
        d = 1e-3 * p + 1e-4
        f2 = cap * sat_from_po2(p + d, temp_c, ph, pco2) + 0.003 * (p + d) - ca
        slope = (f2 - f) / d
        if slope <= 0.0:
            break
        dp = f / slope
        p -= dp
        if p < 0.1:
            p = 0.1
        if abs(dp) < 1e-4:
            break
    return p


def step(p, w, dt: float) -> None:
    r = p.resp
    m = p.metabolic
    b = p.blood
    rt = w.data.t("physiology/respiration")
    patm = barometric_mmhg(w.environment.altitude_m)
    temp = p.thermal.blood_c
    dtm = dt / 60.0
    va = r.va / 1000.0
    # CO2
    k = rt["co2_store_ml_per_mmhg"]
    vco2 = m.vco2
    if va > 1e-4:
        pinf = 0.863 * vco2 / va
        lam = va / (0.863 * k)
        r.paco2 = pinf + (r.paco2 - pinf) * math.exp(-lam * dtm)
    else:
        r.paco2 += vco2 * dtm / k
    if r.paco2 > 250.0:
        r.paco2 = 250.0
    # O2 (alveolar store)
    fio2 = r.fio2
    rq = vco2 / m.vo2 if m.vo2 > 1.0 else 0.8
    cc = 0.863 * (1.0 - fio2 * (1.0 - rq)) / (patm - 47.0)
    frc = p.base.frc_ml / 1000.0
    col = 0.0
    for side in (0, 1):
        col += rt["lung_side_frac"][side] * r.pleura[side].collapse
    frc_eff = frc * (1.0 - 0.85 * col)
    if frc_eff < 0.2:
        frc_eff = 0.2
    upt = m.vo2_uptake
    if va > 1e-4:
        finf = fio2 - cc * upt / va
        if finf < 0.0:
            finf = 0.0
        r.fao2 = finf + (r.fao2 - finf) * math.exp(-va * dtm / frc_eff)
    else:
        r.fao2 -= cc * upt * dtm / frc_eff
    if r.fao2 < 0.0:
        r.fao2 = 0.0
    if r.fao2 > fio2:
        r.fao2 = fio2
    pao2_alv = r.fao2 * (patm - 47.0)
    r.pao2_alv = pao2_alv
    # shunt
    sh = rt["shunt"]
    num = 0.0
    den = 0.0
    for side in (0, 1):
        lung = r.lungs[side]
        c = r.pleura[side].collapse
        share = rt["lung_side_frac"][side] * (1.0 - sh["collapse_hpv"] * c)
        s_open = (sh["base"] + sh["contusion"] * lung.contusion + sh["atelectasis"] * lung.atelectasis
                  + sh["aspiration"] * lung.aspiration + sh["blast"] * lung.blast)
        s_side = c + (1.0 - c) * s_open
        if s_side > 1.0:
            s_side = 1.0
        lung.shunt = s_side
        num += share * s_side
        den += share
    s = num / den if den > 0.0 else 1.0
    if s > 0.98:
        s = 0.98
    r.shunt_total = s
    # contents
    ph = b.ph
    pco2 = r.paco2
    hb = b.hb
    scap = sat_from_po2(pao2_alv, temp, ph, pco2)
    ccap = 1.34 * hb * scap + 0.003 * pao2_alv
    qlpm = p.cv.q * 0.06
    vo2 = m.vo2
    if qlpm > 0.05:
        ca = ccap - s * vo2 / ((1.0 - s) * 10.0 * qlpm)
        cvmin = (1.0 - s) * ccap
        if ca < cvmin:
            ca = cvmin
    else:
        ca = (1.0 - s) * ccap + s * m.cvo2
    if ca < 0.0:
        ca = 0.0
    pa = po2_from_content(ca, hb, temp, ph, pco2) if hb > 0.1 else pao2_alv * (1.0 - s)
    if pa > pao2_alv:
        pa = pao2_alv
    r.pao2 = pa
    r.sao2 = sat_from_po2(pa, temp, ph, pco2)
    m.cao2 = 1.34 * hb * r.sao2 + 0.003 * pa
    r.aa_gradient = pao2_alv - pa
    # SpO2 probe: lag, and signal quality from peripheral perfusion and temperature
    ci = w.data.circ
    ia = ci.region_index.get("arm_L", 0)
    q0a = p.cv.q0 * ci.flow_frac[ia]
    perf = p.cv.flows[ia] / q0a if q0a > 0.0 else 1.0
    qual = perf / rt["spo2_perfusion_ref"]
    if qual > 1.0:
        qual = 1.0
    if qual < 0.0:
        qual = 0.0
    r.spo2_quality = qual
    tau = rt["spo2_tau_s"] * (1.0 + 1.5 * (1.0 - qual))
    r.spo2 += (r.sao2 - r.spo2) * (1.0 - math.exp(-dt / tau))
    # end-tidal CO2: alveolar PCO2 diluted by alveolar dead space, then scaled by pulmonary blood
    # flow. With little or no cardiac output almost no CO2 is delivered to the alveoli, so EtCO2
    # collapses toward zero even while the chest is still moving -- this is why EtCO2 tracks cardiac
    # output, marks CPR quality and flags ROSC. At normal output the factor is ~1 (perfusion-
    # independent); gq = qpf(1+k)/(qpf+k) so gq(1)=1 exactly and gq(0)=0.
    if r.vt > 1.0 and r.rr > 0.5:
        vda = r.dead_space - p.base.dead_space_ml
        if vda < 0.0:
            vda = 0.0
        valv = r.vt - p.base.dead_space_ml
        if valv < 1.0:
            valv = 1.0
        f = 1.0 - vda / valv
        if f < 0.0:
            f = 0.0
        qpf = p.cv.q / p.cv.q0 if p.cv.q0 > 0.0 else 0.0
        if qpf < 0.0:
            qpf = 0.0
        kq = rt["etco2_perfusion_k"]
        gq = qpf * (1.0 + kq) / (qpf + kq) if (qpf + kq) > 0.0 else 0.0
        r.etco2 = (pco2 - 2.0) * f * gq
    else:
        r.etco2 = 0.0
