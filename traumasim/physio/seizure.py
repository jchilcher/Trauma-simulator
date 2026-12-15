"""Seizures (spec 10.7): cortical excitability, an onset hazard and the state machine
none -> focal -> (tonic -> clonic) -> postictal, status epilepticus, and the systemic
effects (O2 consumption, lactate, cerebral blood flow, apnea in the tonic phase).

Phase durations and generalization are drawn from the patient's physio RNG stream, so
runs are deterministic for a seed and command log. Jerk onsets themselves are generated
in L2 from the phase and jerk frequency stored here.
"""
from __future__ import annotations

import math

from traumasim.core.enums import SeizureState, SEIZURE_NAMES, Severity


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def excitability(p, w) -> float:
    st = w.data.t("physiology/seizure")
    n = p.neuro
    r = p.resp
    g = 0.0
    if r.pao2 < st["hypoxia_pao2"]:
        g += (st["hypoxia_pao2"] - r.pao2) / st["hypoxia_scale"]
    gl = p.blood.glucose
    if gl < st["hypoglycemia_mg_dl"]:
        g += (st["hypoglycemia_mg_dl"] - gl) / st["hypoglycemia_scale"]
    t = p.thermal.blood_c
    if t > st["hyperthermia_c"]:
        g += (t - st["hyperthermia_c"]) / st["hyperthermia_scale"]
    g += p.pharm.effects.get("proconvulsant", 0.0)
    ac = p.pharm.effects.get("anticonvulsant", 0.0)
    thr = p.traits.seizure_threshold
    best = 0.0
    for h in (0, 1):
        rg = n.regions[h]
        e = rg.excitability + n.hem_iph[h] / st["blood_iph_ml"] + n.hem_sah / st["blood_sah_ml"]
        e += st["ischemia_gain"] * rg.damage_irreversible + g
        e = e / thr - st["anticonvulsant_gain"] * ac
        if rg.function <= 0.05 and n.seizure == SeizureState.NONE:
            e = 0.0
        n.excitability[h] = e
        if e > best:
            best = e
    return best


def _uniform(rng, rr: list) -> float:
    return rr[0] + (rr[1] - rr[0]) * rng.uniform()


def _log(w, p, sev: int, text: str) -> None:
    from traumasim.core.apply import log_event
    log_event(w, p.id, "seizure", sev, text)


def _end(p, w, st: dict, generalized: bool) -> None:
    n = p.neuro
    rng = p.rng.physio
    dur_min = (w.t - n.seizure_t) / 60.0
    pi = n.postictal + (0.6 if generalized else 0.3) + st["postictal_per_min_seizure"] * dur_min
    n.postictal = pi if pi < 1.0 else 1.0
    if rng.uniform() < st["todd_p"]:
        n.todd_side = n.seizure_focus
    if generalized:
        if rng.uniform() < st["tongue_bite_p"]:
            p.flags["tongue_bite"] = 1.0
        if rng.uniform() < st["incontinence_p"]:
            p.flags["incontinence"] = 1.0
    n.seizure = SeizureState.POSTICTAL
    n.seizure_jerk_hz = 0.0
    _log(w, p, Severity.NOTICE, "seizure ended after %.0f s (postictal)" % (w.t - n.seizure_t))


def step(p, w, dt: float) -> None:
    st = w.data.t("physiology/seizure")
    n = p.neuro
    m = p.metabolic
    rng = p.rng.physio
    e = excitability(p, w)
    ac = p.pharm.effects.get("anticonvulsant", 0.0)
    s = n.seizure
    t = w.t
    if p.status != 0:
        if s in (SeizureState.FOCAL, SeizureState.TONIC, SeizureState.CLONIC):
            n.seizure = SeizureState.NONE
        s = n.seizure
    elif s == SeizureState.NONE or s == SeizureState.POSTICTAL:
        if e > st["onset_min_excitability"]:
            rate = st["onset_rate_per_min"] * math.exp(st["onset_steepness"] * (e - 1.0)) / 60.0
            if s == SeizureState.POSTICTAL and n.postictal > 0.3:
                rate *= st["postictal_refractory_mult"]
            if rng.hazard(rate, dt):
                if s == SeizureState.POSTICTAL and n.postictal > 0.5 and not n.status_epilepticus:
                    n.status_epilepticus = True
                    _log(w, p, Severity.CRITICAL, "status epilepticus (recurrence without recovery)")
                n.seizure_focus = 0 if n.excitability[0] >= n.excitability[1] else 1
                n.seizure = SeizureState.FOCAL
                n.seizure_t = t
                n.seizure_dur = _uniform(rng, st["focal_s"])
                n.seizure_phase_end = t + n.seizure_dur
                n.todd_side = -1
                _log(w, p, Severity.WARNING, "focal seizure (%s hemisphere)" % ("left" if n.seizure_focus == 0 else "right"))
    else:
        benzo = ac >= st["benzo_terminate"]
        if benzo and n.seizure_phase_end > t + st["benzo_terminate_s"]:
            n.seizure_phase_end = t + st["benzo_terminate_s"]
        if s == SeizureState.FOCAL:
            if t >= n.seizure_phase_end:
                pg = _clamp01(st["generalize_base"] + st["generalize_gain"] * (e - 0.6))
                if not benzo and rng.uniform() < pg:
                    n.seizure = SeizureState.TONIC
                    n.seizure_dur = _uniform(rng, st["tonic_s"])
                    n.seizure_phase_end = t + n.seizure_dur
                    _log(w, p, Severity.CRITICAL, "generalized tonic-clonic seizure (tonic phase)")
                else:
                    _end(p, w, st, False)
        elif s == SeizureState.TONIC:
            if t >= n.seizure_phase_end:
                if benzo:
                    _end(p, w, st, True)
                else:
                    n.seizure = SeizureState.CLONIC
                    n.seizure_dur = _uniform(rng, st["clonic_s"])
                    n.seizure_phase_end = t + n.seizure_dur
                    _log(w, p, Severity.WARNING, "clonic phase")
        elif s == SeizureState.CLONIC:
            jz = st["jerk_hz"]
            if t >= n.seizure_phase_end:
                if not benzo and e >= st["status_excitability"]:
                    n.seizure_dur = _uniform(rng, st["clonic_s"])
                    n.seizure_phase_end = t + n.seizure_dur
                else:
                    _end(p, w, st, True)
            if n.seizure == SeizureState.CLONIC:
                frac = 1.0 - (n.seizure_phase_end - t) / n.seizure_dur if n.seizure_dur > 0.0 else 1.0
                if t - n.seizure_t > st["status_min_s"]:
                    frac = 0.4
                n.seizure_jerk_hz = jz[0] + (jz[1] - jz[0]) * _clamp01(frac)
        s = n.seizure
        if s in (SeizureState.FOCAL, SeizureState.TONIC, SeizureState.CLONIC):
            n.seizure_total_s += dt
            if t - n.seizure_t > st["status_min_s"] and not n.status_epilepticus:
                n.status_epilepticus = True
                _log(w, p, Severity.CRITICAL, "status epilepticus (seizure > 5 min)")
    if n.seizure == SeizureState.POSTICTAL or (n.seizure == SeizureState.NONE and n.postictal > 0.0):
        tau = st["postictal_tau_min"] * 60.0 * (1.0 + n.seizure_total_s / 300.0)
        n.postictal *= math.exp(-dt / tau)
        if n.postictal < 0.03:
            n.postictal = 0.0
            if n.seizure == SeizureState.POSTICTAL:
                n.seizure = SeizureState.NONE
            n.todd_side = -1
    # systemic effects of the current phase
    s = n.seizure
    vm = st["vo2_mult"]
    cd = st["cbf_demand"]
    lm = st["lactate_mmol_min"]
    if s == SeizureState.FOCAL:
        m.seizure_mult = vm["focal"]
        n.cbf_demand = cd["focal"]
        p.flags["lactate_add_mmol_min"] = 0.0
    elif s == SeizureState.TONIC:
        m.seizure_mult = vm["tonic"]
        n.cbf_demand = cd["tonic"]
        p.flags["lactate_add_mmol_min"] = lm["tonic"]
    elif s == SeizureState.CLONIC:
        m.seizure_mult = vm["clonic"]
        n.cbf_demand = cd["clonic"]
        p.flags["lactate_add_mmol_min"] = lm["clonic"]
    else:
        m.seizure_mult = 1.0
        n.cbf_demand = 1.0
        p.flags["lactate_add_mmol_min"] = 0.0
    # cerebral metabolic demand rises with the seizure (raises regional vulnerability)
    n.o2_demand_mult = n.cbf_demand


def phase_name(p) -> str:
    return SEIZURE_NAMES[p.neuro.seizure]
