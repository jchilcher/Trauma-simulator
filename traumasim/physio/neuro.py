"""Brain regions, consciousness and the Glasgow Coma Scale (spec 10.2-10.5).

Each region's O2 status comes from its perfusion (global CBF fraction times local
compression) and arterial O2 content relative to baseline, mapped between a failure
threshold and a full-function threshold (Astrup 1981). An energy reserve follows the O2
status, irreversible damage accrues when the reserve is exhausted (cortex least tolerant;
injured tissue more vulnerable; hypothermia extends tolerance) and post-ischemic
reversible dysfunction recovers slowly.

Function = (1 - damage)(1 - reversible dysfunction)(1 - compression) x diffuse-injury,
drug, concussion, postictal and temperature factors. Arousal comes from the diencephalon,
midbrain and upper pons; awareness from the better cortex. GCS components follow the
per-limb rules of spec 10.4 (thresholds in data/thresholds/neuro.json).
"""
from __future__ import annotations

import math

from traumasim.core.enums import (AVPU, Consciousness, LimbResponse, RespPattern, SeizureState, Severity,
                                  CONSCIOUSNESS_NAMES)

KIND = ["cortex", "cortex", "subcortical", "subcortical", "diencephalon", "midbrain", "pons",
        "pons", "medulla", "cerebellum", "cerebellum"]
# contralateral cortex and motor pathway of each limb (arm_L, arm_R, leg_L, leg_R)
LIMB_CTX = (1, 0, 1, 0)
LIMB_SC = (3, 2, 3, 2)


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def _ramp(x: float, a: float, b: float) -> float:
    if b <= a:
        return 1.0 if x >= b else 0.0
    return _clamp01((x - a) / (b - a))


def metabolic_depression(p, nt: dict) -> float:
    """Arousal depression from hypoglycemia, hypercapnia and acidemia."""
    md = nt["metabolic_depression"]
    f = 1.0
    g = p.blood.glucose
    if g < md["glucose_low"]:
        f *= 0.15 + 0.85 * _clamp01((g - md["glucose_coma"]) / (md["glucose_low"] - md["glucose_coma"]))
    c = p.resp.paco2
    if c > md["paco2_high"]:
        f *= 0.15 + 0.85 * _clamp01((md["paco2_coma"] - c) / (md["paco2_coma"] - md["paco2_high"]))
    ph = p.blood.ph
    if ph < md["ph_low"]:
        f *= 0.3 + 0.7 * _clamp01((ph - 6.7) / (md["ph_low"] - 6.7))
    return f


def temperature_factor(nt: dict, temp: float) -> float:
    tf = nt["temp_function"]
    if temp < tf["low_full"]:
        return _ramp(temp, tf["low_zero"], tf["low_full"])
    if temp > tf["high_onset"]:
        x = 1.0 - _ramp(temp, tf["high_onset"], tf["high_zero"])
        return tf["high_floor"] + (1.0 - tf["high_floor"]) * x
    return 1.0


def concussion_step(p, w, dt: float) -> None:
    nt = w.data.t("thresholds/neuro")["concussion"]
    n = p.neuro
    if n.loc_s > 0.0:
        n.loc_s -= dt
        if n.loc_s < 0.0:
            n.loc_s = 0.0
        n.concussion_loc = 1.0
    else:
        n.concussion_loc *= math.exp(-dt / nt["loc_release_tau_s"])
    if n.concussion > 0.0:
        n.concussion *= math.exp(-dt / (nt["decay_tau_min"] * 60.0))


def _patency(p, sid: str) -> float:
    """How much of a vessel's lumen still carries flow: 0 if transected, else 1 - lumen_damage."""
    s = p.body.structures.get(sid)
    if s is None:
        return 1.0  # not modelled on this body -> treat as intact, never as an occlusion
    if s.transected:
        return 0.0
    ld = s.lumen_damage
    return 0.0 if ld >= 1.0 else (1.0 - ld)


def cerebral_supply_frac(p, cs: dict) -> float:
    """Fraction of cerebral arterial inflow still reaching the brain, given damage to the supply
    conduits. The brain is fed by the two internal carotids (anterior, ~80% between them) and the
    two vertebrals (posterior, ~20%); the external carotid supplies the face, not the brain, so it
    does not count. Each internal-carotid conduit is only as patent as the common carotid feeding
    it. The circle of Willis cross-fills from whatever remains, so a single patent vessel still
    perfuses more than its own territory -- but acute traumatic loss gives limited collateral, so
    cutting the supply still craters flow. With every conduit severed the brain gets nothing and
    dies within seconds, which is why a slug through the neck drops the casualty at once rather than
    leaving them standing while the carotids are modelled as a mere external bleed."""
    ant_l = _patency(p, "common_carotid_L") * _patency(p, "internal_carotid_L")
    ant_r = _patency(p, "common_carotid_R") * _patency(p, "internal_carotid_R")
    post_l = _patency(p, "vertebral_artery_L")
    post_r = _patency(p, "vertebral_artery_R")
    wc = cs["w_carotid"]
    wv = cs["w_vertebral"]
    raw = wc * (ant_l + ant_r) + wv * (post_l + post_r)
    if raw > 1.0:
        raw = 1.0
    sup = raw * (1.0 + cs["collateral_k"] * (1.0 - raw))
    return 1.0 if sup > 1.0 else (0.0 if sup < 0.0 else sup)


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
    # gate cerebral flow by the patency of the arteries that actually feed the brain: the circulation
    # solve perfuses the brain region from the general arterial tree and does not know the carotids
    # or vertebrals have been cut, so without this a neck wound that severs them leaves cbf intact.
    cbf *= cerebral_supply_frac(p, nt["cerebral_supply"])
    n.cbf_frac = cbf
    n.cpp = cv.map - n.icp
    ca0 = p.metabolic.cao2_0
    o2rel = p.metabolic.cao2 / ca0 if ca0 > 0.0 else 1.0
    th = nt["thresholds_by_kind"]
    irr = nt["irreversible_rate_per_s"]
    onset0 = nt["irreversible_onset_energy"]
    vul = nt["tbi_vulnerability"]
    temp = p.thermal.blood_c
    tol = math.exp(-nt["hypothermia_tolerance_per_c"] * (37.0 - temp)) if temp < 37.0 else 1.0 + 0.1 * (temp - 37.0)
    tfac = temperature_factor(nt, temp)
    e_tau = nt["energy_tau_s"]
    dys_tau = nt["dysfunction_tau_s"]
    rec_tau = nt["recovery_tau_s"]
    dem = n.o2_demand_mult if n.o2_demand_mult > 0.0 else 1.0
    daiw = nt["dai_depression"]
    sedw = nt["sedation_weight"]
    cc = nt["concussion"]
    pid = nt["postictal_depression"]
    sed = p.pharm.effects.get("sedation", 0.0)
    if sed > 1.0:
        sed = 1.0
    seiz = n.seizure
    focus = n.seizure_focus
    for j in range(len(n.regions)):
        r = n.regions[j]
        k = KIND[j]
        perf = cbf * (1.0 - r.compression)
        r.perfusion = perf
        d = perf * o2rel / dem
        tk = th[k]
        st = _clamp01((d - tk[1]) / (tk[0] - tk[1]))
        r.o2_status = st
        tau = e_tau * 0.4 if st < r.energy_reserve else e_tau
        r.energy_reserve = st + (r.energy_reserve - st) * math.exp(-dt / tau)
        e = r.energy_reserve
        # injured tissue (contusion, diffuse injury) tolerates energy failure less
        onset = onset0 + vul * (r.contusion if r.contusion > n.dai else n.dai)
        if e < onset:
            r.damage_irreversible += irr[k] * tol * (onset - e) / onset * dt
            if r.damage_irreversible > 1.0:
                r.damage_irreversible = 1.0
        tgt = 1.0 - e
        tau2 = rec_tau if tgt < r.dysfunction_reversible else dys_tau
        r.dysfunction_reversible = tgt + (r.dysfunction_reversible - tgt) * math.exp(-dt / tau2)
        f = (1.0 - r.damage_irreversible) * (1.0 - r.dysfunction_reversible) * (1.0 - r.compression)
        f *= 1.0 - daiw[k] * n.dai
        f *= 1.0 - sedw[k] * sed
        if k == "cortex":
            f *= 1.0 - cc["cortex_depression"] * n.concussion
            f *= 1.0 - pid["cortex"] * n.postictal
            if seiz == SeizureState.TONIC or seiz == SeizureState.CLONIC:
                f *= 0.05
            elif seiz == SeizureState.FOCAL and j == focus:
                f *= 0.5
        elif k == "cerebellum":
            f *= 1.0 - cc["cerebellum_depression"] * n.concussion
        f *= tfac
        r.function = _clamp01(f)


def limb_power(p, w) -> None:
    lp = w.data.t("thresholds/neuro")["limb_power"]
    n = p.neuro
    rg = n.regions
    cold = lp["cold_muscle_c"]
    par = p.pharm.effects.get("paralysis", 0.0)
    for li in range(4):
        sc = rg[LIMB_SC[li]].function
        ctx = rg[LIMB_CTX[li]].function
        pw = n.limb_path[li] if n.limb_path else 1.0
        pw *= _ramp(sc, lp["sc"][0], lp["sc"][1]) * math.sqrt(_ramp(ctx, lp["ctx"][0], lp["ctx"][1]))
        if p.limbs:
            lb = p.limbs[li]
            pw *= lb.nerve
            if p.flags.get("limb_fx_%d" % li, 0.0) > 0.5:
                pw *= lp["fracture_mult"]
        # destroyed or necrotic muscle cannot pull: power follows the surviving bulk of the
        # limb's compartments. Without this a slug through the thigh left leg power at 0.97
        # and the casualty stood on a quadriceps that was no longer there.
        if n.limb_muscle and li < len(n.limb_muscle):
            pw *= lp["muscle_floor"] + (1.0 - lp["muscle_floor"]) * n.limb_muscle[li]
        if n.todd_side >= 0 and n.postictal > 0.05:
            # Todd paresis: limbs contralateral to the seizure focus
            if (n.todd_side == 0 and li in (1, 3)) or (n.todd_side == 1 and li in (0, 2)):
                pw *= 1.0 - lp["todd_mult"] * _clamp01(n.postictal * 2.0)
        if p.thermal.core:
            pw *= _ramp(p.thermal.core[2 + li], cold[0], cold[1])
        pw *= 1.0 - par
        n.limb_power[li] = _clamp01(pw)


def limb_response(p, nt: dict, li: int) -> int:
    g = nt["gcs"]
    n = p.neuro
    rg = n.regions
    ctx = rg[LIMB_CTX[li]].function
    sc = rg[LIMB_SC[li]].function
    di = rg[4].function
    mb = rg[5].function
    pu = rg[6].function
    pl = rg[7].function
    md = rg[8].function
    ar = n.arousal
    if pl < g["m_flaccid_below"] or md < g["m_flaccid_below"]:
        return LimbResponse.NONE
    if p.thermal.blood_c < g["m_hypothermia_flaccid_c"]:
        return LimbResponse.NONE
    if n.limb_path and n.limb_path[li] < g["m_path_min"]:
        return LimbResponse.NONE
    if mb < g["m_extensor_below"] or pu < g["m_extensor_below"]:
        return LimbResponse.EXTENSION
    if sc < g["m_decort_below"] or di < g["m_decort_below"] or ctx < g["m_decort_ctx_below"]:
        return LimbResponse.ABNORMAL_FLEXION
    if ctx < g["m_withdraw_ctx_below"] or ar < g["m_withdraw_arousal_below"]:
        return LimbResponse.WITHDRAWAL
    if (ar * n.awareness < g["m_obey_aa"] or ctx < g["m_obey_ctx"] or sc < g["m_obey_sc"]
            or n.limb_power[li] < g["m_obey_power"]):
        return LimbResponse.LOCALIZES
    return LimbResponse.OBEYS


def gcs_step(p, w) -> None:
    nt = w.data.t("thresholds/neuro")
    g = nt["gcs"]
    n = p.neuro
    rg = n.regions
    ar = n.arousal
    aw = n.awareness
    # eyes
    ea = g["e_arousal"]
    e = 4 if ar >= ea[0] else (3 if ar >= ea[1] else (2 if ar >= ea[2] else 1))
    n.gcs_e_nt = n.eyes[0].swollen_shut and n.eyes[1].swollen_shut
    if n.gcs_e_nt:
        e = 1
    n.gcs_e = e
    # verbal: arousal, bilateral cortex and the dominant language area
    dom = 0 if p.traits.language_left else 1
    lang = rg[dom].function * (1.0 - n.language_damage)
    cl = rg[0].function
    cr = rg[1].function
    ctx2 = cl if cl < cr else cr
    vo = g["v_oriented"]
    vc = g["v_confused"]
    vw = g["v_words"]
    if (ar >= vo[0] and ctx2 >= vo[1] and aw >= vo[1] and lang >= vo[2]
            and n.concussion < g["v_concussion_confused"] and p.autonomic.anxiety < g["v_stress_confused"]):
        v = 5
    elif ar >= vc[0] and aw >= vc[1] and lang >= vc[2]:
        v = 4
    elif ar >= vw[0] and aw >= vw[1] and lang >= vw[2]:
        v = 3
    elif ar >= g["v_sounds"]:
        v = 2
    else:
        v = 1
    r = p.resp
    n.gcs_v_t = r.protected and r.adjunct in ("ett", "cric", "sga")
    if n.gcs_v_t:
        v = 1
    n.gcs_v = v
    # motor: best testable limb; NT when pharmacologically paralysed or no limb is testable
    limb_power(p, w)
    best = 0
    any_test = False
    par = p.pharm.effects.get("paralysis", 0.0) >= g["m_paralysis"]
    for li in range(4):
        resp_ = limb_response(p, nt, li)
        n.limb_resp[li] = resp_
        testable = ((not n.limb_path) or n.limb_path[li] >= g["m_path_min"]) and not par
        n.limb_testable[li] = testable
        if testable:
            any_test = True
            if resp_ > best:
                best = resp_
    n.gcs_m_nt = not any_test
    n.gcs_m = best if any_test else 1
    n.airway_at_risk = n.gcs_e + n.gcs_v + n.gcs_m <= g["airway_risk_gcs"]


def posture_step(p, w) -> None:
    """An upright casualty collapses when consciousness fails. One-way only: the engine never
    stands a patient up -- being upright is an initial condition (how the casualty was when
    injured) or an operator action, never something physiology produces. Standing loads the
    circulation's hydrostatic column (orthostatic drop in cerebral perfusion, venous pooling in
    the legs), so a hypovolaemic casualty faints and goes down -- which then relieves the
    orthostatic load -- rather than standing and talking while they exsanguinate. Modelling the
    collapse as a one-way latch (never auto-standing again) is what keeps it from oscillating:
    once down, lying flat recovers cerebral perfusion but the casualty stays down. Uses the
    previous step's consciousness (set before circulation runs). An explicit set_pose/move_patient
    (posture_placed) is respected and not overridden.

    Orthostatic syncope is acute: a person faints and loses postural tone the moment cerebral
    blood flow drops through the pre-syncope threshold (~60% of baseline), well before the slow
    energy-reserve dynamics would mark them obtunded. So an upright casualty also collapses on
    cbf_frac crossing that floor, not only once they are already deeply obtunded -- which is what
    drops an exsanguinating casualty in ~3 min instead of leaving them swaying and confused."""
    from traumasim.core.enums import Pose, LifeStatus, AVPU
    if p.posture_placed:
        return
    if p.pose != int(Pose.STANDING):
        return
    n = p.neuro
    gcs = n.gcs_e + n.gcs_v + n.gcs_m
    arrested = p.status != LifeStatus.ALIVE
    nt = w.data.t("thresholds/neuro")
    faint_cbf = nt["orthostatic_faint_cbf"]
    # a casualty who cannot bear weight (paralysed or both legs disabled -- e.g. a high cord injury,
    # bilateral femur fractures) cannot stand, even while fully conscious. limb_power is [arm_L,
    # arm_R, leg_L, leg_R]; guard the first step before it is populated.
    legs_gone = len(n.limb_power) >= 4 and max(n.limb_power[2], n.limb_power[3]) < nt["stand_leg_power"]
    # collapse on arrest, failing consciousness, acute orthostatic hypoperfusion (faint), or paralysis
    if arrested or n.avpu >= AVPU.P or gcs <= 8 or n.level >= 3 or n.cbf_frac < faint_cbf or legs_gone:
        p.pose = int(Pose.SUPINE)


def consciousness_step(p, w, dt: float) -> None:
    nt = w.data.t("thresholds/neuro")
    n = p.neuro
    rg = n.regions
    aw = nt["arousal_weights"]
    met = metabolic_depression(p, nt)
    ar = aw["diencephalon"] * rg[4].function + aw["midbrain"] * rg[5].function + aw["pons_upper"] * rg[6].function
    # the reticular activating system fails as a whole when any of its parts is gone
    worst = rg[4].function
    if rg[5].function < worst:
        worst = rg[5].function
    if rg[6].function < worst:
        worst = rg[6].function
    ar = ar * (0.5 + 0.5 * worst)
    ar *= met * (1.0 - n.concussion_loc)
    ar *= 1.0 - nt["postictal_depression"]["arousal"] * n.postictal
    if n.seizure == SeizureState.TONIC or n.seizure == SeizureState.CLONIC:
        ar *= 0.05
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
    awr *= 1.0 - 0.7 * p.pharm.effects.get("dissociation", 0.0)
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
    gcs_step(p, w)
    # agitation: hypoxia, hypoglycemia, TBI, ketamine emergence, pain and fear in a partly
    # aware patient
    ag = 0.0
    if p.resp.sao2 < 0.85:
        ag += (0.85 - p.resp.sao2) * 3.0
    if p.blood.glucose < 60.0:
        ag += (60.0 - p.blood.glucose) / 30.0
    ag += 0.4 * p.pain.perceived + 0.3 * anx + 0.5 * n.tbi_severity * (1.0 - n.awareness)
    ag += p.pharm.effects.get("emergence", 0.0)
    ag *= n.arousal * (1.0 - n.awareness * 0.5)
    n.agitation = _clamp01(ag)
    p.metabolic.agitation = n.agitation


def resp_pattern_step(p, w) -> None:
    """Breathing pattern from the most rostral failing level in coma (Plum and Posner)."""
    rp = w.data.t("thresholds/neuro")["resp_pattern"]
    n = p.neuro
    rg = n.regions
    pat = 0
    if n.arousal < rp["arousal_below"]:
        if rg[8].function < rp["medulla_below"]:
            pat = RespPattern.ATAXIC
        elif rg[7].function < rp["pons_lower_below"]:
            pat = RespPattern.APNEUSTIC
        elif rg[6].function < rp["pons_upper_below"] or rg[5].function < rp["midbrain_below"]:
            pat = RespPattern.CNH
        elif rg[4].function < rp["diencephalon_below"] or (rg[0].function < rp["cortex_below"]
                                                           and rg[1].function < rp["cortex_below"]):
            pat = RespPattern.CHEYNE_STOKES
    n.resp_pattern = pat


def vomit_step(p, w, dt: float) -> None:
    """Nausea (concussion, raised ICP, opioids) and vomiting with aspiration risk."""
    nv = w.data.t("thresholds/neuro")["nausea"]
    n = p.neuro
    r = p.resp
    nz = nv["concussion_gain"] * n.concussion + _clamp01((n.icp - nv["icp_onset"]) / nv["icp_scale"])
    nz += p.pharm.effects.get("nausea", 0.0)
    nz *= 1.0 - p.pharm.effects.get("antiemetic", 0.0)
    n.nausea = _clamp01(nz)
    if p.status == 0 and n.nausea > nv["threshold"]:
        rate = nv["vomit_rate_per_min"] * (n.nausea - nv["threshold"]) / (1.0 - nv["threshold"]) / 60.0
        if p.rng.physio.hazard(rate, dt):
            from traumasim.core.apply import log_event
            if r.reflexes >= 0.5 and n.arousal >= 0.5:
                log_event(w, p.id, "vomit", Severity.NOTICE, "vomits (airway protected)")
            else:
                if not r.protected:
                    r.obs_vomit = _clamp01(r.obs_vomit + nv["aspiration_obs"])
                    for lung in r.lungs:
                        lung.aspiration = _clamp01(lung.aspiration + nv["aspiration_lung"])
                    r.aspirated = True
                log_event(w, p.id, "vomit", Severity.WARNING, "vomits with depressed airway reflexes (aspiration)")
    # a patient with intact reflexes clears vomitus from the airway
    if r.obs_vomit > 0.0 and r.reflexes >= 0.5 and n.arousal >= 0.4:
        r.obs_vomit *= math.exp(-dt / nv["clear_tau_s"])


def brainstem_status(p, w, dt: float) -> None:
    nt = w.data.t("thresholds/neuro")
    n = p.neuro
    rg = n.regions
    bd = nt["brain_death"]
    bs = 0.0
    dm = 1.0
    for j in (5, 6, 7, 8):
        if rg[j].function > bs:
            bs = rg[j].function
        if rg[j].damage_irreversible < dm:
            dm = rg[j].damage_irreversible
    if not n.brain_dead and bs < bd["brainstem_function_below"] and dm > bd["damage_above"]:
        n.brain_dead = True
        from traumasim.core.apply import log_event
        log_event(w, p.id, "brain_death", Severity.CRITICAL, "loss of all brainstem function")
    # convulsive syncope: brief myoclonic jerks during global cerebral hypoperfusion
    cs = nt["convulsive_syncope"]
    if n.cbf_frac < cs["cbf_below"] and p.status == 0:
        n.convulsive_syncope += dt
        if n.convulsive_syncope > cs["max_s"] + 1.0:
            n.convulsive_syncope = cs["max_s"] + 1.0
    else:
        n.convulsive_syncope = 0.0
    # post-hypoxic myoclonus after a global hypoxic-ischemic insult with cortical damage
    hd = 0.5 * (rg[0].damage_irreversible + rg[1].damage_irreversible)
    if hd > n.hypoxic_injury:
        n.hypoxic_injury = hd
    n.myoclonus = _clamp01((n.hypoxic_injury - 0.3) / 0.4) * (1.0 if n.arousal < 0.5 else 0.3)


def step(p, w, dt: float) -> None:
    concussion_step(p, w, dt)
    regions_step(p, w, dt)
    consciousness_step(p, w, dt)
    resp_pattern_step(p, w)
    vomit_step(p, w, dt)
    brainstem_status(p, w, dt)
