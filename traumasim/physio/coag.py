"""Coagulation (spec 8.8): global competence, acute traumatic coagulopathy with a
fibrinolysis component, TXA timing, per-site clot growth, lysis and dislodgement.
"""
from __future__ import annotations

import math

from traumasim.core.enums import Severity


def _hill(x: float, half: float) -> float:
    if x <= 0.0:
        return 0.0
    return x / (x + half)


def step(p, w, dt: float) -> None:
    ct = w.data.t("circulation/coag")
    c = p.coag
    b = p.blood
    temp = p.thermal.blood_c
    f_plt = _hill(b.platelets, ct["platelets_half"]) / _hill(250.0, ct["platelets_half"])
    f_fib = _hill(b.fibrinogen, ct["fib_half"]) / _hill(3.0, ct["fib_half"])
    f_fac = _hill(b.factor_activity, ct["factor_half"]) / _hill(1.0, ct["factor_half"])
    comp = f_plt * f_fib * f_fac
    if comp > 1.2:
        comp = 1.2
    if temp < ct["temp_ref"]:
        ft = 1.0 - ct["temp_slope"] * (ct["temp_ref"] - temp)
        comp *= ft if ft > 0.15 else 0.15
    if b.ph < ct["ph_ref"]:
        fp = 1.0 - ct["ph_slope"] * (ct["ph_ref"] - b.ph)
        comp *= fp if fp > 0.15 else 0.15
    if b.ica < ct["ica_ref"]:
        fi = 1.0 - ct["ica_slope"] * (ct["ica_ref"] - b.ica)
        comp *= fi if fi > 0.15 else 0.15
    # acute traumatic coagulopathy: tissue injury x shock (base deficit)
    shock = (b.base_deficit - ct["atc_shock_bd"] * 0.5) / ct["atc_shock_bd"]
    if shock < 0.0:
        shock = 0.0
    if shock > 1.5:
        shock = 1.5
    tgt = ct["atc_tissue_gain"] * c.tissue_injury * shock
    if tgt > ct["atc_max"]:
        tgt = ct["atc_max"]
    c.atc += (tgt - c.atc) * (1.0 - math.exp(-dt / (ct["atc_tau_min"] * 60.0)))
    fib = ct["fibrinolysis_gain"] * c.atc
    # TXA: full benefit within txa_full_h of injury, reduced after (adverse late)
    if c.txa > 0.0:
        hrs = (c.txa_t - c.first_injury_t) / 3600.0 if c.first_injury_t >= 0.0 else 0.0
        if hrs <= ct["txa_full_h"]:
            ben = 1.0
        else:
            ben = -ct["txa_adverse"]
        fib *= 1.0 - c.txa * ben
    c.fibrinolysis = fib
    comp *= (1.0 - c.atc) * p.traits.coag_reserve
    c.competence = comp
    # display labs
    inr = 1.0 / ((f_fac if f_fac > 0.05 else 0.05) ** 0.8 * (1.0 - 0.6 * c.atc))
    if temp < 35.0:
        inr *= 1.0 + 0.04 * (35.0 - temp)
    c.inr = inr
    # per-site clots
    rates = ct["clot_rate"]
    flow_ref = ct["clot_flow_ref_ml_s"]
    lysis = ct["clot_lysis_rate"]
    sbp = p.cv.sbp
    rng = p.rng.physio
    lost = 0.0
    for s in p.bleeds:
        if not s.active:
            continue
        r = rates.get(s.character, rates["mixed"])
        r *= s.retract * comp
        loc = 1.0 + (ct["hemostatic_mult"] - 1.0) * s.hemostatic_agent
        loc *= 1.0 + (ct["packing_mult"] - 1.0) * s.packing
        loc *= 1.0 + (ct["pressure_mult"] - 1.0) * s.applied_pressure
        q = s.rate_ml_s if s.rate_ml_s > 0.0 else 0.0
        fflow = 1.0 / (1.0 + q / flow_ref)
        k_grow = r * loc * fflow
        k_lys = lysis * (1.0 + 4.0 * fib)
        tot = k_grow + k_lys
        if tot > 0.0:
            eq = k_grow / tot
            old = s.clot_strength
            s.clot_strength = eq + (old - eq) * math.exp(-tot * dt)
            grow = s.clot_strength - old
            if grow > 0.0 and s.clot_strength > 0.0:
                s.clot_sbp += (sbp - s.clot_sbp) * grow / s.clot_strength
        # dislodgement when systolic pressure rises well above the pressure the clot formed
        # under (fluid boluses), and with handling
        if s.clot_strength > 0.3:
            h = 0.0
            thr = s.clot_sbp + 10.0
            if thr < ct["dislodge_sbp"]:
                thr = ct["dislodge_sbp"]
            if sbp > thr:
                h += ct["dislodge_rate_per_mmhg_s"] * (sbp - thr)
            h += ct["dislodge_handling"] * p.handling * 0.01
            gw = s.hole_conductance / 0.01
            if gw > 1.0:
                gw = 1.0
            h *= gw
            if h > 0.0 and rng.uniform() < 1.0 - math.exp(-h * dt):
                s.clot_strength *= 0.3
                s.dislodged += 1
                from traumasim.core.apply import log_event
                log_event(w, p.id, "rebleed", Severity.WARNING,
                          "clot dislodged at %s" % s.source_structure.replace("_", " "))
        lost += q * dt
    # consumption of platelets and fibrinogen in active bleeding/clotting
    if lost > 0.0:
        f = ct["consumption_per_l_lost"] * lost / 1000.0
        b.platelet_amt *= 1.0 - f
        b.fib_amt *= 1.0 - f * (1.0 + fib)
