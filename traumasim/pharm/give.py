"""give_drug command entry point.

Direct-effect drugs (calcium salts, TXA) act on blood composition and coagulation state.
They are defined in data/drugs/direct.json. Receptor drugs with PK/PD are in the drug tables
loaded by the pharmacology module. Dose data are simulation parameters, not guidance.
"""
from __future__ import annotations

from traumasim.core.commands import OK, ERR_BAD_PARAMS, ERR_PRECONDITION
from traumasim.core.enums import Severity


def give_drug(w, p, params: dict) -> tuple[int, str]:
    drug = str(params.get("drug", ""))
    direct = w.data.t("drugs/direct")["drugs"]
    from traumasim.core.apply import log_event
    from traumasim.interventions.engine import access_route
    if drug in direct:
        d = direct[drug]
        route = str(params.get("route", access_route(p) or "iv"))
        if route not in d["routes"]:
            return ERR_BAD_PARAMS, "%s cannot be given %s" % (drug, route)
        if route in ("iv", "io") and access_route(p) == "":
            return ERR_PRECONDITION, "no vascular access"
        g = float(params.get("dose_g", d["default_g"]))
        if d["kind"] == "calcium":
            p.blood.ca_supp_mmol += g * d["mmol_per_g"]
        elif d["kind"] == "txa":
            c = p.coag
            frac = g / d["full_dose_g"]
            c.txa = min(1.0, c.txa + frac)
            if c.txa_t < 0.0:
                c.txa_t = w.t
        elif d["kind"] == "glucose":
            p.blood.glucose_load_mg += g * 1000.0
        log_event(w, p.id, "drug", Severity.INFO, "%s %.1f g %s" % (drug.replace("_", " "), g, route))
        return OK, "given"
    from traumasim.pharm import pkpd
    if drug in pkpd.table(w):
        return pkpd.give(w, p, drug, params)
    return ERR_BAD_PARAMS, "unknown drug '%s'" % drug
