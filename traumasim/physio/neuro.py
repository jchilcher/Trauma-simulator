"""Brain regions and consciousness (spec 10.2-10.3).

Each region's O2 status comes from its perfusion (global CBF fraction times local
compression) and arterial O2 content relative to baseline, mapped between a failure
threshold and a full-function threshold (Astrup 1981). An energy reserve follows the O2
status (ATP depletion within seconds of global ischemia), irreversible damage accrues
when the reserve is exhausted (cortex least tolerant), and post-ischemic reversible
dysfunction recovers slowly. Arousal comes from the diencephalon, midbrain and upper
pons; awareness from the better cortex.
"""
from __future__ import annotations

import math

from traumasim.core.enums import AVPU, Consciousness, Severity, CONSCIOUSNESS_NAMES

KIND = ["cortex", "cortex", "subcortical", "subcortical", "diencephalon", "midbrain", "pons",
        "pons", "medulla", "cerebellum", "cerebellum"]


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def metabolic_depression(p, nt: dict) -> float:
    md = nt["metabolic_depression"]
    f = 1.0
    g = p.blood.glucose
    if g < md["glucose_low"]:
        f *= 0.15 + 0.85 * _clamp01((g - md["glucose_coma"]) / (md["glucose_low"] - md["glucose_coma"]))
    c = p.resp.paco2
    if c > md["paco2_high"]:
        f *= 0.15 + 0.85 * _clamp01((md["paco2_coma"] - c) / (md["paco2_coma"] - md["paco2_high"]))
    t = p.thermal.blood_c
    if t < md["temp_low"]:
        f *= 0.1 + 0.9 * _clamp01((t - md["temp_coma"]) / (md["temp_low"] - md["temp_coma"]))
    ph = p.blood.ph
    if ph < md["ph_low"]:
        f *= 0.3 + 0.7 * _clamp01((ph - 6.7) / (md["ph_low"] - 6.7))
    return f


def regions_step(p, w, dt: float) -> None:
    nt = w.data.t("thresholds/neuro")
    n = p.neuro
    cv = p.cv
    ci = w.data.circ
    bi = ci.region_index.get("brain", 0)
    q0b = cv.q0 * ci.flow_frac[bi]
    cbf = cv.flows[bi] / q0b if q0b > 0.0 else 1.0
    if cbf < 0.0:
        cbf = 0.0
    n.cbf_frac = cbf
    n.cpp = cv.map - n.icp
    ca0 = p.metabolic.cao2_0
    o2rel = p.metabolic.cao2 / ca0 if ca0 > 0.0 else 1.0
    th = nt["thresholds_by_kind"]
    irr = nt["irreversible_rate_per_s"]
    onset = nt["irreversible_onset_energy"]
    temp = p.thermal.blood_c
    tol = math.exp(-nt["hypothermia_tolerance_per_c"] * (37.0 - temp)) if temp < 37.0 else 1.0 + 0.1 * (temp - 37.0)
    e_tau = nt["energy_tau_s"]
    dys_tau = nt["dysfunction_tau_s"]
    rec_tau = nt["recovery_tau_s"]
    dem = n.o2_demand_mult
    depress = n.global_depression
    for j in range(len(n.regions)):
        r = n.regions[j]
        k = KIND[j]
        perf = cbf * (1.0 - r.compression)
        r.perfusion = perf
        d = perf * o2rel / dem if dem > 0.0 else perf * o2rel
        tk = th[k]
        st = _clamp01((d - tk[1]) / (tk[0] - tk[1]))
        r.o2_status = st
        tau = e_tau * 0.4 if st < r.energy_reserve else e_tau
        r.energy_reserve = st + (r.energy_reserve - st) * math.exp(-dt / tau)
        e = r.energy_reserve
        if e < onset:
            r.damage_irreversible += irr[k] * tol * (onset - e) / onset * dt
            if r.damage_irreversible > 1.0:
                r.damage_irreversible = 1.0
        tgt = 1.0 - e
        if tgt < r.dysfunction_reversible:
            tau2 = rec_tau
        else:
            tau2 = dys_tau
        r.dysfunction_reversible = tgt + (r.dysfunction_reversible - tgt) * math.exp(-dt / tau2)
        f = (1.0 - r.damage_irreversible) * (1.0 - r.dysfunction_reversible) * (1.0 - r.compression)
        f *= depress
        if j < 2 or j == 9 or j == 10:
            f *= 1.0 - n.concussion * 0.6
        r.function = _clamp01(f)


def consciousness_step(p, w, dt: float) -> None:
    nt = w.data.t("thresholds/neuro")
    n = p.neuro
    rg = n.regions
    aw = nt["arousal_weights"]
    met = metabolic_depression(p, nt)
    sed = 1.0 - p.pharm.effects.get("sedation", 0.0)
    if sed < 0.0:
        sed = 0.0
    ar = aw["diencephalon"] * rg[4].function + aw["midbrain"] * rg[5].function + aw["pons_upper"] * rg[6].function
    # the RAS fails as a whole when any of its parts is gone
    worst = rg[4].function
    if rg[5].function < worst:
        worst = rg[5].function
    if rg[6].function < worst:
        worst = rg[6].function
    ar = ar * (0.5 + 0.5 * worst)
    ar *= met * sed * (1.0 - n.concussion_loc)
    if n.postictal > 0.0:
        ar *= 1.0 - 0.8 * n.postictal
    n.arousal = _clamp01(ar)
    cl = rg[0].function
    cr = rg[1].function
    best = cl if cl > cr else cr
    worst_c = cl if cl < cr else cr
    awr = best * (0.8 + 0.2 * worst_c)
    anx = p.autonomic.anxiety
    sc = nt["stress_confusion"]
    if anx > sc:
        awr *= 1.0 - 0.3 * (anx - sc) / (1.0 - sc)
    awr *= met ** 0.5
    n.awareness = _clamp01(awr)
    c = n.arousal * (0.35 + 0.65 * n.awareness)
    n.consciousness = c
    lt = nt["level_thresholds"]
    if c >= lt["confused"]:
        lv = Consciousness.ALERT
    elif c >= lt["drowsy"]:
        lv = Consciousness.CONFUSED
    elif c >= lt["obtunded"]:
        lv = Consciousness.DROWSY
    elif c >= lt["stuporous"]:
        lv = Consciousness.OBTUNDED
    elif c >= lt["comatose"]:
        lv = Consciousness.STUPOROUS
    else:
        lv = Consciousness.COMATOSE
    if lv != n.level:
        from traumasim.core.apply import log_event
        sev = Severity.WARNING if lv > n.level else Severity.NOTICE
        if lv >= Consciousness.STUPOROUS and n.level < Consciousness.STUPOROUS:
            sev = Severity.CRITICAL
        log_event(w, p.id, "consciousness", sev, "consciousness: %s" % CONSCIOUSNESS_NAMES[lv])
        n.level = lv
    if lv <= Consciousness.CONFUSED:
        n.avpu = AVPU.A
    elif lv == Consciousness.DROWSY:
        n.avpu = AVPU.V
    elif lv <= Consciousness.STUPOROUS:
        n.avpu = AVPU.P
    else:
        n.avpu = AVPU.U
    # Glasgow Coma Scale from the global level; motor falls further when the brainstem
    # (posturing / flaccidity) fails
    g = nt["gcs_by_level"][lv]
    gm = g[2]
    bs = rg[6].function if rg[6].function < rg[5].function else rg[5].function
    if bs < nt["gcs_motor_extensor_below"] and gm > 2:
        gm = 2
    if bs < nt["gcs_motor_flaccid_below"]:
        gm = 1
    n.gcs_e = g[0]
    n.gcs_v = g[1]
    n.gcs_m = gm
    # agitation: hypoxia, hypoglycemia, pain and fear in a partly aware patient
    ag = 0.0
    if p.resp.sao2 < 0.85:
        ag += (0.85 - p.resp.sao2) * 3.0
    if p.blood.glucose < 60.0:
        ag += (60.0 - p.blood.glucose) / 30.0
    ag += 0.4 * p.pain.perceived + 0.3 * anx
    ag *= n.arousal * (1.0 - n.awareness * 0.5)
    n.agitation = _clamp01(ag)
    p.metabolic.agitation = n.agitation


def step(p, w, dt: float) -> None:
    regions_step(p, w, dt)
    consciousness_step(p, w, dt)
