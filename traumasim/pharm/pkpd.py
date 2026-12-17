"""Receptor pharmacology: two-compartment PK with an effect site, Hill-equation PD, and
competitive opioid antagonism by naloxone (spec 14).

Each dose enters a central compartment directly (IV/IO) or through an absorption depot
(IM/IN/OTFC, scaled by bioavailability and an absorption rate). The central and peripheral
compartments and elimination are advanced by one exact backward-Euler step each slow tick;
the effect-site concentration tracks the central concentration with rate ke0. Elimination
slows with hypothermia and hepatic hypoperfusion. Each drug's effect-site concentration is
turned into 0..1 effect fractions by a Hill curve; naloxone raises the effective EC50 of
opioid effects. Effects of the same kind combine as 1 - prod(1 - e) when saturating, or by
sum when additive (cardiovascular). Insulin writes the blood insulin effect directly.

No RNG, I/O, wall-clock or globals.
"""
from __future__ import annotations

import math

from traumasim.core.commands import OK, ERR_BAD_PARAMS, ERR_PRECONDITION
from traumasim.core.enums import Severity
from traumasim.core.patient import DrugState

# cardiovascular effects add with sign; everything else saturates in 0..1
ADDITIVE = ("beta", "alpha", "chronotropy", "inotropy")
NO_ACCESS_ROUTES = ("im", "in", "otfc", "sc", "po")


def table(w) -> dict:
    return w.data.t("drugs/pkpd")["drugs"]


def _find(p, drug: str):
    for ds in p.pharm.drugs:
        if ds.drug == drug:
            return ds
    return None


def give(w, p, drug: str, params: dict) -> tuple[int, str]:
    from traumasim.core.apply import log_event
    from traumasim.interventions.engine import access_route
    tab = table(w)
    d = tab[drug]
    route = str(params.get("route", "")) or access_route(p) or "iv"
    if route not in d["routes"]:
        return ERR_BAD_PARAMS, "%s cannot be given %s" % (drug, route)
    if route in ("iv", "io") and access_route(p) == "":
        return ERR_PRECONDITION, "no vascular access"
    defs = d["default_mg"]
    dose = float(params.get("dose_mg", defs.get(route, defs.get("iv", 0.0))))
    if dose <= 0.0:
        return ERR_BAD_PARAMS, "dose must be positive"
    rp = d["routes"][route]
    avail = dose * rp["bioavail"]
    ds = _find(p, drug)
    if ds is None:
        ds = DrugState()
        ds.drug = drug
        ds.first_t = w.t
        p.pharm.drugs.append(ds)
    if rp["ka"] <= 0.0:
        ds.c1_mg += avail
    else:
        ds.depot_mg += avail
    ds.total_mg += dose
    ds.last_t = w.t
    # depolarising block releases potassium from muscle (succinylcholine)
    kb = d.get("k_bump_meq", 0.0)
    if kb > 0.0:
        ref = d.get("k_bump_ref_mg", dose)
        if ref > 0.0:
            p.blood.k_load_meq += kb * dose / ref
    log_event(w, p.id, "drug", Severity.INFO, "%s %.3g mg %s" % (drug.replace("_", " "), dose, route))
    return OK, "given"


def _clear_factor(p, w, cl: dict) -> float:
    f = (1.0 - cl["hepatic_weight"]) + cl["hepatic_weight"] * p.metabolic.hepatic_function
    temp = p.thermal.blood_c
    if temp < 37.0:
        f *= 1.0 - cl["hypothermia_slope_per_c"] * (37.0 - temp)
    if f < cl["min_factor"]:
        f = cl["min_factor"]
    return f


def step(p, w, dt: float) -> None:
    ph = p.pharm
    if not ph.drugs:
        if ph.effects:
            ph.effects.clear()
        p.blood.insulin_effect = 0.0
        return
    pk = w.data.t("drugs/pkpd")
    tab = pk["drugs"]
    clf = _clear_factor(p, w, pk["clearance"])
    inv = 1.0 / dt

    # advance PK for every active drug and read out effect-site concentrations
    conc = {}
    for ds in ph.drugs:
        d = tab[ds.drug]
        ka = 0.0
        for rp in d["routes"].values():
            if rp["ka"] > ka:
                ka = rp["ka"]
        # absorption depot (exact exponential), feeding the central compartment
        inp = ds.infusion_mg_s
        if ds.depot_mg > 0.0 and ka > 0.0:
            import math
            absorbed = ds.depot_mg * (1.0 - math.exp(-ka * dt))
            ds.depot_mg -= absorbed
            inp += absorbed * inv
        k10 = d["k10"] * clf
        k12 = d["k12"]
        k21 = d["k21"]
        # backward Euler on the two-compartment system
        a = inv + k10 + k12
        b = -k21
        c = -k12
        dd = inv + k21
        r1 = ds.c1_mg * inv + inp
        r2 = ds.c2_mg * inv
        det = a * dd - b * c
        if det <= 0.0:
            det = 1e-12
        c1 = (r1 * dd - b * r2) / det
        c2 = (a * r2 - c * r1) / det
        if c1 < 0.0:
            c1 = 0.0
        if c2 < 0.0:
            c2 = 0.0
        ds.c1_mg = c1
        ds.c2_mg = c2
        cp = c1 / d["vc_l"] * 1000.0 if d["vc_l"] > 0.0 else 0.0
        ke0 = d["ke0"]
        ds.ce = (ds.ce + ke0 * dt * cp) / (1.0 + ke0 * dt)
        conc[ds.drug] = ds.ce

    # naloxone competitive antagonism of opioid effects
    nalox = 0.0
    for ds in ph.drugs:
        if tab[ds.drug].get("class") == "antagonist":
            nalox += ds.ce
    antag_opioid = 1.0 + nalox / pk["naloxone_ki_ng_ml"] if nalox > 0.0 else 1.0

    sat = {}      # saturating effects: product of (1 - e)
    add = {}      # additive effects
    insulin = 0.0
    for ds in ph.drugs:
        d = tab[ds.drug]
        ce = ds.ce
        if ce <= 0.0:
            continue
        opioid = d.get("class") == "opioid"
        for key, pdp in d.get("effects", {}).items():
            ec50 = pdp["ec50"] * antag_opioid if opioid else pdp["ec50"]
            g = pdp["gamma"]
            ceg = ce ** g
            e = pdp["emax"] * ceg / (ec50 ** g + ceg)
            if key == "insulin":
                insulin += e
            elif key in ADDITIVE:
                add[key] = add.get(key, 0.0) + e
            else:
                sat[key] = sat.get(key, 1.0) * (1.0 - e)

    eff = ph.effects
    eff.clear()
    for key in sat:
        eff[key] = 1.0 - sat[key]
    for key in add:
        eff[key] = add[key]
    p.blood.insulin_effect = insulin

    # prune drugs that have essentially cleared
    kept = []
    for ds in ph.drugs:
        if ds.c1_mg + ds.c2_mg + ds.depot_mg > 1e-6 or ds.ce > 1e-4 or ds.infusion_mg_s > 0.0:
            kept.append(ds)
    if len(kept) != len(ph.drugs):
        ph.drugs = kept
