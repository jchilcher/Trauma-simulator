"""Causal explainer recording (spec 14.5).

Once per slow step, for focused patients in explain mode, read the already-finalised state and
store each headline derived variable in the ExplainBuffer as a value plus named terms. Each
term's value is its signed contribution to the variable's deviation from a nominal healthy
baseline, so ranking terms by magnitude makes explain() follow the cause of the abnormality
(a falling CPP points to the rising ICP, not the larger-magnitude MAP). Leaf terms carry a
descriptive ref (the dominant mass lesion, the blood lost). Reading finalised fields only; no
physiology is recomputed, no RNG, no I/O (spec 0).
"""
from __future__ import annotations

from traumasim.core.explain import Term, put


def _worst_cortex(n):
    best = None
    for j in (0, 1):
        if j < len(n.regions):
            r = n.regions[j]
            if best is None or r.function < best.function:
                best = r
    return best


def record(p, w) -> None:
    buf = p.explain
    if not buf.enabled:
        return
    cv = p.cv
    n = p.neuro
    r = p.resp
    b = p.blood

    # --- circulation: MAP <- CO <- SV/HR ---
    put(buf, "map", cv.map, "mmHg", "MAP", [
        Term("cardiac output", (cv.co - 5.0), "L/min", "co"),
        Term("vasomotor tone", (cv.map - 90.0) - (cv.co - 5.0) * 18.0, "", "symp"),
    ])
    put(buf, "co", cv.co, "L/min", "cardiac output", [
        Term("stroke volume", (cv.sv - 70.0) / 70.0, "", "sv"),
        Term("heart rate", (cv.hr - 70.0) / 70.0, "", "hr"),
    ])
    lost = b.lost_external_ml + b.lost_internal_ml
    sv_terms = [
        Term("preload", (cv.sv - 70.0) / 70.0, "", "blood_volume"),
        Term("contractility", (cv.contractility - 1.0), "", "contractility"),
    ]
    if lost > 200.0:
        sv_terms[0].ref = "blood loss %.0f mL" % lost
    put(buf, "sv", cv.sv, "mL", "stroke volume", sv_terms)

    # --- intracranial: CPP <- MAP(+) / ICP(-); ICP <- mass sources ---
    put(buf, "cpp", n.cpp, "mmHg", "cerebral perfusion pressure", [
        Term("MAP", (cv.map - 90.0), "mmHg", "map"),
        Term("ICP", -(n.icp - 10.0), "mmHg", "icp"),
    ])
    epi = sum(n.hem_epidural) if n.hem_epidural else 0.0
    sub = sum(n.hem_subdural) if n.hem_subdural else 0.0
    iph = sum(n.hem_iph) if n.hem_iph else 0.0
    edema = sum(n.edema_ml) if n.edema_ml else 0.0
    cbv = n.cbv_delta_ml
    icp_terms = [
        Term("epidural hematoma", epi, "mL", ""),
        Term("subdural hematoma", sub, "mL", ""),
        Term("intraparenchymal blood", iph, "mL", ""),
        Term("cerebral edema", edema, "mL", ""),
        Term("cerebral blood volume", cbv, "mL", ""),
    ]
    # tag the dominant mass source as the leaf cause
    dom = icp_terms[0]
    for t in icp_terms[1:]:
        if t.value > dom.value:
            dom = t
    if dom.value > 2.0:
        dom.ref = "%s %.0f mL" % (dom.name, dom.value)
    put(buf, "icp", n.icp, "mmHg", "ICP", icp_terms)

    # --- brain hemisphere: function <- perfusion <- CPP; GCS M <- function ---
    cx = _worst_cortex(n)
    if cx is not None:
        put(buf, "brain_perfusion", cx.perfusion, "%", "hemisphere perfusion", [
            Term("cerebral perfusion pressure", (cx.perfusion - 1.0), "", "cpp"),
            Term("mass compression", -cx.compression, "", ""),
        ])
        put(buf, "brain_function", cx.function, "%", "hemisphere function", [
            Term("perfusion", (cx.perfusion - 1.0), "", "brain_perfusion"),
            Term("energy reserve", (cx.energy_reserve - 1.0), "", ""),
            Term("diffuse injury", -n.dai, "", ""),
        ])
    put(buf, "gcs_m", float(n.gcs_m), "", "GCS motor", [
        Term("hemisphere function", (float(n.gcs_m) - 6.0) / 6.0, "", "brain_function"),
    ])

    # --- oxygenation: SpO2 <- SaO2 <- PaO2 ---
    put(buf, "spo2", r.spo2, "%", "SpO2", [Term("arterial saturation", (r.sao2 - 0.97), "", "sao2")])
    put(buf, "sao2", r.sao2, "%", "arterial saturation", [Term("arterial O2 tension", (r.pao2 - 95.0) / 95.0, "", "pao2")])
    pao2_terms = [
        Term("shunt fraction", -r.shunt_total, "", ""),
        Term("inspired O2", (r.fao2 - 0.21), "", ""),
        Term("ventilation", (r.rr * r.vt / 7000.0 - 1.0), "", ""),
    ]
    put(buf, "pao2", r.pao2, "mmHg", "arterial O2 tension", pao2_terms)

    # --- external bleeding: rate <- conductance and pressure ---
    worst = None
    for bl in p.bleeds:
        if bl.active and (worst is None or bl.rate_ml_s > worst.rate_ml_s):
            worst = bl
    if worst is not None and worst.rate_ml_s > 0.0:
        bref = "%s bleed (%s)" % (worst.region, worst.character)
        put(buf, "bleed_rate", worst.rate_ml_s * 60.0, "mL/min", "worst bleed rate", [
            Term("hole conductance", worst.hole_conductance, "", "", bref),
            Term("driving pressure", worst.pf_eff, "", ""),
        ])
