"""Autonomic integration (spec 11.1): baroreflex, cardiopulmonary reflex, chemoreflex,
pain, fear, cold, hypoglycemia, seizure and Cushing inputs to sympathetic and
parasympathetic tone; outputs HR, contractility and per-region vascular tone.

Neural tone follows its target with a short time constant, circulating catecholamines
with a long one (both exact exponential relaxation, stable for any dt). Outputs computed
at step k act on circulation at step k+1 (spec 6.3).
"""
from __future__ import annotations

import math

from traumasim.core.enums import Rhythm


def _relax(x: float, target: float, tau: float, dt: float) -> float:
    return target + (x - target) * math.exp(-dt / tau)


def _relax_loop(x: float, target: float, tau: float, dt: float, g: float) -> float:
    """Relaxation of a reflex output that feeds back on its own input with loop gain g.

    Linearly implicit in the loop: the step is divided by (1 + a g), which keeps the
    discrete loop stable for any dt while leaving the fixed point and the small-dt
    dynamics unchanged."""
    a = 1.0 - math.exp(-dt / tau)
    return x + (target - x) * a / (1.0 + a * g)


def _drives(p, w, at: dict, dt: float) -> None:
    """Fear, vasovagal events, piloerection and fine tremor (spec 11.1).

    Fear needs a conscious patient; it rises with pain, air hunger and active haemorrhage.
    A vasovagal event (parasympathetic surge with vasodilation) can be triggered by a pain
    spike, the sight of blood, or standing up while hypovolaemic, each rolled once on the
    physio RNG with a refractory period. Piloerection and tremor are display drives.
    """
    au = p.autonomic
    n = p.neuro
    d = at["drives"]
    conscious = n.arousal * n.awareness
    # fear
    fear = d["fear_pain_gain"] * p.pain.perceived
    if p.resp.pao2 < d["fear_dyspnea_pao2"]:
        fear += d["fear_dyspnea_gain"] * (d["fear_dyspnea_pao2"] - p.resp.pao2)
    loss_frac = (p.blood.lost_external_ml + p.blood.lost_internal_ml) / p.blood.initial_ml \
        if p.blood.initial_ml > 0.0 else 0.0
    fear += d["fear_hemorrhage_gain"] * loss_frac
    if fear > 1.0:
        fear = 1.0
    fear *= conscious
    a = 1.0 - math.exp(-dt / d["fear_tau_s"])
    au.fear += (fear - au.fear) * a
    # vasovagal event
    vv = at["vasovagal"]
    active = w.t < au.vv_end_t
    if not active and (w.t - au.vv_last_t) > vv["refractory_s"] and conscious > 0.5:
        trigger = False
        if p.pain.perceived - p.pain.prev_perceived > vv["pain_spike"]:
            trigger = True
        if p.flags.get("blood_sight", 0.0) > 0.5:
            trigger = True
        if int(p.pose) >= 3 and loss_frac > vv["hypovolemia_frac"]:
            trigger = True
        if trigger:
            au.vv_last_t = w.t
            # Susceptibility is a per-patient trait (sampled at spawn, mean 0.2): most
            # people do not faint when hurt, a minority reliably do. A flat 0.5 here meant
            # half of all casualties fainted the instant they were shot, and the sampled
            # trait was never read.
            if p.rng.physio.uniform() < p.traits.vasovagal:
                au.vv_end_t = w.t + vv["duration_s"]
                active = True
    au.vasovagal = vv["para"] if active else 0.0
    # piloerection and tremor (display)
    pilo = d["piloerection_cold_gain"] * au.cold_drive
    if n.cord_region:
        pilo *= n.cord_region[6]
    au.piloerection = pilo if pilo < 1.0 else 1.0
    tr = d["tremor_symp_gain"] * (au.stress - at["s0"]) + d["tremor_fear_gain"] * au.fear
    if p.blood.glucose < 70.0:
        tr += d["tremor_hypoglycemia"] * (70.0 - p.blood.glucose)
    if tr < 0.0:
        tr = 0.0
    au.tremor = tr if tr < 1.0 else 1.0


def step(p, w, dt: float) -> None:
    at = w.data.t("circulation/autonomic")
    cp = w.data.t("circulation/cardio")
    au = p.autonomic
    cv = p.cv
    r = p.resp
    b = p.blood
    n = p.neuro
    tr = p.traits
    s0 = at["s0"]
    p0 = at["p0"]
    _drives(p, w, at, dt)
    # Sympathetic drives other than the reflexes. Computed before the baroreflex because
    # the defence reaction resets the reflex's operating point.
    au.pain_drive = at["pain_gain"] * p.pain.nociception
    # The defence reaction (pain and fear) is central command: it resets the baroreflex and
    # withdraws vagal tone directly. Cold, hypoglycaemia and seizure also raise sympathetic
    # outflow, but peripherally and via the adrenals, and do not relocate the reflex -- a
    # cold casualty must not be driven to a hypertensive operating point.
    central = au.pain_drive + at["fear_gain"] * au.fear
    other = central + at["cold_gain"] * au.cold_drive
    if b.glucose < 70.0:
        other += at["hypoglycemia_gain"] * (70.0 - b.glucose)
    if n.seizure >= 2 and n.seizure <= 3:
        other += at["seizure_gain"]
    # Baroreflex resetting: under the defence reaction (pain, fear) central command
    # relocates the reflex to a higher operating pressure instead of opposing the pressor
    # response, keeping its sensitivity about that new point. Without this the reflex
    # cancels every stress-driven rise in pressure and then overshoots, so a casualty in
    # agony presents with a slow pulse.
    reset = at["baro_reset_gain"] * central
    if reset > at["baro_reset_max"]:
        reset = at["baro_reset_max"]
    map_sp = cv.map0 * (1.0 + reset)
    # baroreceptor and low-pressure receptor errors (positive = pressure too low)
    e_map = (map_sp - cv.map) / cv.map0
    db = at["baro_dead_band"]
    if -db < e_map < db:
        e_map = 0.0
    elif e_map > 0.0:
        e_map -= db
    else:
        e_map += db
    e_pp = (cv.pp0 - cv.pulse_pressure) / cv.pp0 if cv.pp0 > 0.0 else 0.0
    e_cp = cv.rap0 - cv.cvp
    if e_cp > at["cardiopulmonary_max_mmhg"]:
        e_cp = at["cardiopulmonary_max_mmhg"]
    baro = tr.baro_gain * (at["baro_gain_map"] * e_map + at["baro_gain_pp"] * e_pp)
    baro += at["cardiopulmonary_gain"] * e_cp
    chemo = 0.0
    if r.pao2 < at["chemo_hypoxia_pao2"]:
        chemo += at["chemo_hypoxia_gain"] * (at["chemo_hypoxia_pao2"] - r.pao2)
    if r.paco2 > 40.0:
        chemo += at["chemo_co2_gain"] * (r.paco2 - 40.0)
    if b.ph < 7.35:
        chemo += at["chemo_ph_gain"] * (7.35 - b.ph)
    au.chemo = chemo
    # Cushing response: falling brainstem perfusion
    cpp = n.cpp
    cush = 0.0
    if cpp < at["cushing_cpp"] and cv.pumping:
        cush = at["cushing_gain"] * (at["cushing_cpp"] - cpp)
        if cush > 1.0:
            cush = 1.0
    au.cushing = cush
    target = s0 + baro + chemo + other + cush
    # medullary vasomotor centre must work to generate reflex tone
    med = n.regions[8].function if n.regions else 1.0
    target = s0 * 0.5 + (target - s0 * 0.5) * med
    if target < 0.0:
        target = 0.0
    smax = at["s_max"]
    if target > smax:
        target = smax
    lg = at["reflex_loop_gain"]
    au.symp = _relax_loop(au.symp, target, at["tau_neural_s"], dt, lg["symp"])
    # adrenal catecholamines (lost with high cord injury: cord_sympathetic)
    cat_t = au.symp * n.cord_sympathetic + (1.0 - n.cord_sympathetic) * 0.05
    au.catechol = _relax(au.catechol, cat_t, at["tau_catechol_s"], dt)
    wc = at["catechol_weight"]
    s_eff = (1.0 - wc) * au.symp + wc * au.catechol * tr.catechol_sens
    au.stress = s_eff
    # parasympathetic
    # vagal withdrawal follows the same arterial and low-pressure afferents (it carries
    # the early heart-rate rise of mild hypovolaemia)
    # Central command withdraws vagal tone directly under stress, independently of the
    # baroreflex; this carries the first part of any pain or fear tachycardia and is why
    # the heart rate rises before the pressure does.
    pt = p0 - at["para_baro_gain"] * baro - at["para_stress_gain"] * central
    pt += at["para_cushing_gain"] * (at["cushing_cpp"] - cpp) if cush > 0.0 else 0.0
    pt += au.vasovagal
    if pt < 0.0:
        pt = 0.0
    if pt > 1.0:
        pt = 1.0
    au.para = _relax_loop(au.para, pt, at["tau_para_s"], dt, lg["para"])
    # sympathetic reaching the heart (T1-T4) and the vessels (cord level)
    s_card = au.symp * n.cord_cardiac
    s_card = (1.0 - wc) * s_card + wc * au.catechol * tr.catechol_sens
    au.cardiac_symp = s_card
    ci = w.data.circ
    nreg = len(ci.regions)
    beta = p.pharm.effects.get("beta", 0.0)
    alpha = p.pharm.effects.get("alpha", 0.0)
    venod = p.pharm.effects.get("venodilation", 0.0)
    vaso = at["vasovagal"]["vasodilation_tone"] if au.vasovagal > 0.0 else 0.0
    for i in range(nreg):
        cf = n.cord_region[i] if n.cord_region else 1.0
        sr = au.symp * cf
        sr = (1.0 - wc) * sr + wc * au.catechol * tr.catechol_sens
        au.tone_r[i] = sr + alpha - vaso
        au.tone_v[i] = sr + alpha * 0.6 - venod - vaso
    # heart rate
    hp = cp["hr"]
    rh = cv.rhythm
    temp = p.thermal.blood_c
    hr = p.base.hr * (1.0 + hp["symp_gain"] * (s_card + beta - s0)) * (1.0 + hp["para_gain"] * (p0 - au.para))
    if temp < hp["temp_ref"]:
        hr *= 1.0 - hp["temp_slope"] * (hp["temp_ref"] - temp)
    hr *= 1.0 + p.pharm.effects.get("chronotropy", 0.0)
    if hr < hp["min"]:
        hr = hp["min"]
    if hr > p.base.max_hr:
        hr = p.base.max_hr
    au.hr_target = hr
    if rh == Rhythm.SINUS:
        cv.hr = hr
    elif rh == Rhythm.AF:
        cv.hr = hr * 1.15 if hr * 1.15 < p.base.max_hr else p.base.max_hr
    elif rh == Rhythm.VT_PULSE or rh == Rhythm.VT_PULSELESS:
        cv.hr = p.flags.get("vt_rate", 180.0)
    elif rh == Rhythm.VF:
        cv.hr = 0.0
    elif rh == Rhythm.PEA:
        cv.hr = p.flags.get("pea_rate", 40.0)
    else:
        cv.hr = 0.0
    # contractility
    cc = cp["contractility"]
    con = 1.0 + cc["symp_gain"] * (s_card + beta - s0)
    if b.ica < cc["ica_ref"]:
        con *= 1.0 - cc["ica_slope"] * (cc["ica_ref"] - b.ica)
    if b.ph < cc["ph_ref"]:
        con *= 1.0 - cc["ph_slope"] * (cc["ph_ref"] - b.ph)
    if temp < cc["temp_ref"]:
        con *= 1.0 - cc["temp_slope"] * (cc["temp_ref"] - temp)
    isch = 1.0 - cv.myocardial_o2
    con *= 1.0 - (1.0 - cc["ischemia_min"]) * isch
    con *= 1.0 - w.data.t("physiology/rhythm")["myocardial_ischemia"]["contractility_loss"] * cv.myocardial_injury
    con *= 1.0 - 0.5 * cv.cardiac_contusion
    con *= 1.0 + p.pharm.effects.get("inotropy", 0.0)
    if con < cc["min"]:
        con = cc["min"]
    if con > cc["max"]:
        con = cc["max"]
    cv.contractility = con
    # sweating drive (sympathetic cholinergic) and anxiety
    sw = s_eff - 0.45
    au.sweat_drive = sw if sw > 0.0 else 0.0
    # hypoglycaemic diaphoresis: the adrenergic response to a low glucose drives
    # cholinergic sweating (cold sweat) independent of thermoregulation
    gl = p.blood.glucose
    if gl < 70.0:
        au.sweat_drive += 0.006 * (70.0 - gl)
        if au.sweat_drive > 1.0:
            au.sweat_drive = 1.0
    an = (s_eff - s0) / 0.8
    if an < 0.0:
        an = 0.0
    if an > 1.0:
        an = 1.0
    au.anxiety = an * n.awareness
