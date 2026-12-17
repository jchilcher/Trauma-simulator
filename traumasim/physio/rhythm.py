"""Cardiac rhythm (spec 8.6): myocardial oxygenation, transition hazards, arrest and death.

Hazards are per-second rates turned into step probabilities 1 - exp(-h dt) and drawn
from the patient's physio RNG stream, so outcomes are deterministic for a given seed and
command log.
"""
from __future__ import annotations

import math

from traumasim.core.enums import LifeStatus, Rhythm, RHYTHM_NAMES, Severity

ARREST_RHYTHMS = (Rhythm.VT_PULSELESS, Rhythm.VF, Rhythm.PEA, Rhythm.ASYSTOLE)


def _p(h: float, dt: float) -> float:
    if h <= 0.0:
        return 0.0
    return 1.0 - math.exp(-h * dt)


def set_rhythm(p, w, new: int, cause: str) -> None:
    cv = p.cv
    if new == cv.rhythm:
        return
    old = cv.rhythm
    cv.rhythm = new
    cv.rhythm_since = w.t
    from traumasim.core.apply import log_event
    sev = Severity.CRITICAL if new in ARREST_RHYTHMS else Severity.WARNING
    log_event(w, p.id, "rhythm", sev, "rhythm %s -> %s (%s)" % (RHYTHM_NAMES[old], RHYTHM_NAMES[new], cause))
    if new in ARREST_RHYTHMS and p.status == LifeStatus.ALIVE:
        p.status = LifeStatus.ARREST
        cv.arrest_t = w.t
        log_event(w, p.id, "arrest", Severity.CRITICAL, "cardiac arrest (%s)" % RHYTHM_NAMES[new])
    elif new not in ARREST_RHYTHMS and p.status == LifeStatus.ARREST:
        p.status = LifeStatus.ALIVE
        log_event(w, p.id, "rosc", Severity.NOTICE, "return of spontaneous circulation")


def myocardium(p, w, dt: float) -> None:
    rt = w.data.t("physiology/rhythm")["myocardial_ischemia"]
    cv = p.cv
    ci = w.data.circ
    ic = ci.region_index.get("coronary", 1)
    o2 = p.metabolic.region_o2[ic] if p.metabolic.region_o2 else 1.0
    if not cv.pumping and not cv.cpr_active:
        o2 = 0.0
    cv.myocardial_o2 += (o2 - cv.myocardial_o2) * (1.0 - math.exp(-dt / rt["o2_tau_s"]))
    if cv.myocardial_o2 < 0.5:
        cv.myocardial_injury += rt["injury_rate"] * (0.5 - cv.myocardial_o2) * 2.0 * dt
    elif cv.myocardial_injury > 0.0:
        cv.myocardial_injury -= rt["recovery_rate"] * dt * cv.myocardial_injury
    if cv.myocardial_injury > 1.0:
        cv.myocardial_injury = 1.0
    if cv.myocardial_injury < 0.0:
        cv.myocardial_injury = 0.0


def step(p, w, dt: float) -> None:
    rd = w.data.t("physiology/rhythm")
    cv = p.cv
    b = p.blood
    rng = p.rng.physio
    myocardium(p, w, dt)
    isch = 1.0 - cv.myocardial_o2
    temp = p.thermal.blood_c
    rh = cv.rhythm
    if p.status == LifeStatus.DEAD:
        return
    k = b.k
    hyp = 1.0 - p.resp.sao2
    cont = cv.cardiac_contusion
    handling = p.handling
    if rh == Rhythm.SINUS or rh == Rhythm.AF:
        tv = rd["to_vf"]
        h_vf = tv["base"] + tv["ischemia_rate"] * isch * isch + tv["contusion_rate"] * cont
        if temp < tv["temp_below"]:
            h_vf += tv["temp_rate"] * (tv["temp_below"] - temp) * (1.0 + tv["handling_mult"] * handling)
        if k > tv["k_above"]:
            h_vf += tv["k_rate"] * (k - tv["k_above"])
        if hyp > 0.4:
            h_vf += tv["hypoxia_rate"] * (hyp - 0.4) * 10.0
        h_vf += p.flags.get("commotio", 0.0)
        tt = rd["to_vt"]
        h_vt = tt["ischemia_rate"] * isch * isch + tt["contusion_rate"] * cont
        if k > tv["k_above"]:
            h_vt += tt["k_rate"] * (k - tv["k_above"])
        pe = rd["pea"]
        h_pea = 0.0
        if not cv.pumping:
            h_pea = 1.0
        elif cv.map < pe["map_below"]:
            h_pea = pe["rate"] * (pe["map_below"] - cv.map) / 10.0
            if cv.p_peri > 15.0 or p.resp.mediastinal_shift > 0.5 or p.resp.mediastinal_shift < -0.5:
                h_pea += pe["obstructive_rate"]
        aa = p.pharm.effects.get("antiarrhythmic", 0.0)
        if aa > 0.0:
            h_vf *= 1.0 - aa
            h_vt *= 1.0 - aa
        cv.arrhythmia_hazard = h_vf + h_vt + h_pea
        u = rng.uniform()
        if u < _p(h_vf, dt):
            set_rhythm(p, w, Rhythm.VF, "ventricular fibrillation")
            return
        if rng.uniform() < _p(h_pea, dt):
            set_rhythm(p, w, Rhythm.PEA, "no effective cardiac output")
            return
        if rng.uniform() < _p(h_vt, dt):
            set_rhythm(p, w, Rhythm.VT_PULSE, "ventricular tachycardia")
            return
        if rh == Rhythm.SINUS:
            ta = rd["sinus_to_af"]
            h_af = ta["base"] + ta["ischemia_rate"] * isch + ta["contusion_rate"] * cont
            if temp < ta["temp_below"]:
                h_af += ta["temp_rate"] * (ta["temp_below"] - temp)
            if k > ta["k_above"]:
                h_af += ta["k_rate"] * (k - ta["k_above"])
            if rng.uniform() < _p(h_af, dt):
                set_rhythm(p, w, Rhythm.AF, "atrial fibrillation")
        else:
            if temp > 33.0 and isch < 0.2 and rng.uniform() < _p(rd["af_to_sinus"], dt):
                set_rhythm(p, w, Rhythm.SINUS, "spontaneous conversion")
        return
    if rh == Rhythm.VT_PULSE:
        aa = p.pharm.effects.get("antiarrhythmic", 0.0)
        if cv.map < rd["vt_pulse_loss_map"]:
            set_rhythm(p, w, Rhythm.VT_PULSELESS, "pulse lost")
            return
        # antiarrhythmic (amiodarone) can convert VT back to sinus and resists degeneration
        if aa > 0.0 and rng.uniform() < _p(rd.get("vt_to_sinus_aa", 0.05) * aa, dt):
            set_rhythm(p, w, Rhythm.SINUS, "antiarrhythmic conversion")
            return
        if rng.uniform() < _p(rd["vt_to_vf"] * (1.0 - aa), dt):
            set_rhythm(p, w, Rhythm.VF, "degeneration")
        return
    if rh == Rhythm.VT_PULSELESS:
        if rng.uniform() < _p(rd["vt_to_vf"] * 2.0, dt):
            set_rhythm(p, w, Rhythm.VF, "degeneration")
    elif rh == Rhythm.VF:
        cpr = 0.4 if cv.cpr_active else 1.0
        if rng.uniform() < _p(rd["vf_to_asystole"] * cpr, dt):
            set_rhythm(p, w, Rhythm.ASYSTOLE, "VF decay")
    elif rh == Rhythm.PEA:
        rs = rd["rosc_from_pea"]
        if p.cv.rosc_map_est > rs["map_min"] and cv.myocardial_injury < 0.8:
            if rng.uniform() < _p(rs["rate"], dt):
                set_rhythm(p, w, Rhythm.SINUS, "cause reversed")
                return
        if rng.uniform() < _p(rd["pea_to_asystole"], dt):
            set_rhythm(p, w, Rhythm.ASYSTOLE, "PEA decay")
    # arrest bookkeeping and death
    if p.status == LifeStatus.ARREST:
        if not cv.cpr_active:
            cv.no_flow_s += dt
        lim = rd["death_arrest_min"] * 60.0
        n = p.neuro
        dmg = 0.0
        if n.regions:
            dmg = n.regions[8].damage_irreversible
        if (w.t - cv.arrest_t > lim and not cv.cpr_active) or dmg > 0.98:
            declare_death(p, w, "cardiac arrest" if dmg <= 0.98 else "irreversible brainstem injury")


def declare_death(p, w, cause: str) -> None:
    if p.status == LifeStatus.DEAD:
        return
    p.status = LifeStatus.DEAD
    p.death_cause = cause
    p.death_t = w.t
    p.cv.rhythm = Rhythm.ASYSTOLE
    from traumasim.core.apply import log_event
    log_event(w, p.id, "death", Severity.CRITICAL, "patient died: " + cause)
