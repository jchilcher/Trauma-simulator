"""Burns via the Henriques-Moritz damage integral (spec 12.4)."""
from __future__ import annotations

import math

from traumasim.core.units import KELVIN, R_GAS
from traumasim.anatomy.graph import mark


def omega(tab: dict, surface_c: float, skin_c: float, duration_s: float, depth_m: float) -> float:
    A = tab["A_per_s"]
    ea = tab["Ea_j_mol"]
    alpha = tab["alpha_m2_s"]
    dt = tab["dt_s"]
    om = 0.0
    tt = dt
    while tt <= duration_s + 1e-9:
        pen = 2.0 * math.sqrt(alpha * tt)
        temp = skin_c + (surface_c - skin_c) * math.exp(-depth_m / pen)
        if temp > 44.0:
            x = -ea / (R_GAS * (temp + KELVIN))
            om += A * math.exp(x) * dt if x > -700.0 else 0.0
        tt += dt
    return om


def burn(p, data, params: dict, injury_id: int, t: float) -> tuple[int, list[str]]:
    tab = data.t("injury/burns")
    source = str(params.get("source", "flame"))
    if source not in tab["sources"]:
        return 2, ["unknown burn source"]
    regions = params.get("regions", [])
    if isinstance(regions, str):
        regions = [regions]
    frac = float(params.get("fraction", 1.0))
    temp = float(params.get("temp_c", tab["sources"][source]["surface_c"]))
    if temp <= 0.0:
        return 2, ["burn temperature required for %s" % source]
    dur = float(params.get("duration_s", 5.0))
    if "tbsa" in params and not regions:
        regions, frac = _regions_for_tbsa(p, float(params["tbsa"]))
    msgs = []
    total = 0.0
    full_tbsa = 0.0
    for reg in regions:
        s = p.body.structures.get("skin_" + reg)
        if s is None:
            continue
        o_basal = omega(tab, temp, 33.0, dur, tab["basal_depth_m"])
        o_derm = omega(tab, temp, 33.0, dur, tab["dermal_depth_m"])
        depth = 0
        if o_derm >= tab["omega_full"]:
            depth = 3
        elif o_basal >= tab["omega_partial"]:
            depth = 2
        elif o_basal >= tab["omega_superficial"]:
            depth = 1
        if depth == 0:
            continue
        if depth > s.burn_depth:
            s.burn_depth = depth
        s.burn_frac = min(1.0, max(s.burn_frac, frac))
        s.burn_omega = max(s.burn_omega, o_basal)
        mark(p, s)
        if depth >= 2:
            total += s.tbsa_frac * s.burn_frac
        if depth == 3:
            full_tbsa += s.tbsa_frac * s.burn_frac
        msgs.append("%s burn: %s (%.0f%% of region)" % (
            ["", "superficial", "partial-thickness", "full-thickness"][depth], reg, s.burn_frac * 100.0))
    tb = burn_tbsa(p)
    p.flags["burn_tbsa"] = tb
    if p.flags.get("burn_t", -1.0) < 0.0:
        p.flags["burn_t"] = t
    if ("face" in regions and source in ("flame", "flash")) or bool(params.get("enclosed", False)):
        p.flags["inhalation_injury"] = 1.0
        msgs.append("inhalation injury risk (airway edema will progress)")
    p.coag.tissue_injury = min(1.0, p.coag.tissue_injury + total)
    if p.coag.first_injury_t < 0.0:
        p.coag.first_injury_t = t
    msgs.append("burned TBSA (partial+full) now %.0f%%" % (tb * 100.0))
    return 0, msgs


def burn_tbsa(p) -> float:
    tb = 0.0
    for sid in p.body.structures:
        s = p.body.structures[sid]
        if s.kind == "skin" and s.burn_depth >= 2:
            tb += s.tbsa_frac * s.burn_frac
    return tb


def _regions_for_tbsa(p, target: float) -> tuple[list[str], float]:
    order = ["chest", "abdomen", "upper_arm_L", "upper_arm_R", "forearm_L", "forearm_R", "thigh_L", "thigh_R",
             "upper_back", "lower_back", "leg_L", "leg_R", "face", "neck"]
    acc = 0.0
    out = []
    for r in order:
        s = p.body.structures.get("skin_" + r)
        if s is None:
            continue
        out.append(r)
        acc += s.tbsa_frac
        if acc >= target:
            break
    frac = min(1.0, target / acc) if acc > 0 else 1.0
    return out, frac
