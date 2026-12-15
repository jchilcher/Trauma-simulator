"""Event detection (spec 6.3 step 14): threshold crossings with hysteresis, logged once
per crossing. Thresholds are in data/thresholds/events.json."""
from __future__ import annotations

from traumasim.core.enums import Severity


def _value(p, var: str) -> float:
    if var == "map":
        return p.cv.map
    if var == "sbp":
        return p.cv.sbp
    if var == "hr":
        return p.cv.hr
    if var == "spo2":
        return p.resp.spo2 * 100.0
    if var == "rr":
        return p.resp.rr
    if var == "lactate":
        return p.blood.lactate
    if var == "ica":
        return p.blood.ica
    if var == "k":
        return p.blood.k
    if var == "glucose":
        return p.blood.glucose
    if var == "hb":
        return p.blood.hb
    if var == "blood_loss_frac":
        return (p.blood.lost_external_ml + p.blood.lost_internal_ml) / p.blood.initial_ml
    if var == "core_c":
        return p.thermal.blood_c
    if var == "ph":
        return p.blood.ph
    return 0.0


# event var -> explainer variable (spec 14.5: crossings store the causal chain)
_EXPLAIN_VAR = {
    "map": "map", "sbp": "map", "spo2": "spo2", "blood_loss_frac": "bleed_rate",
}


def step(p, w) -> None:
    tab = w.data.t("thresholds/events")["events"]
    from traumasim.core.apply import log_event
    from traumasim.core.explain import chain, top_terms
    for e in tab:
        key = "ev_" + e["id"]
        v = _value(p, e["var"])
        on = p.prev.get(key, 0.0) > 0.5
        thr = e["value"]
        hyst = e.get("hysteresis", 0.0)
        if e["op"] == "<":
            trig = v < thr
            clear = v > thr + hyst
        else:
            trig = v > thr
            clear = v < thr - hyst
        if not on and trig:
            p.prev[key] = 1.0
            ev = log_event(w, p.id, e["id"], int(e.get("severity", Severity.WARNING)), e["text"] % v)
            ev.var = e["var"]
            ev.new = v
            xv = _EXPLAIN_VAR.get(e["var"], "")
            if xv and p.explain.enabled and xv in p.explain.entries:
                ev.chain = chain(p.explain, xv, 4)
                ev.refs = [t.ref for t in top_terms(p.explain, xv, 3) if t.ref]
        elif on and clear:
            p.prev[key] = 0.0
