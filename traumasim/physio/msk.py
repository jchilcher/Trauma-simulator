"""Limb muscle ischemia, crush and reperfusion (spec 11.4).

Each limb's skeletal muscle has a perfusion ratio taken from the circulation solve.
Below a threshold the muscle is ischemic and anaerobic: it accumulates an ischemia dose
and produces lactate, leaks potassium and (as cells die) releases myoglobin. While the
limb is occluded (tourniquet, crush cuff, or compartment pressure above perfusion) those
products are *trapped* in the limb; when perfusion is restored they wash out into the
blood with a short time constant -- the reperfusion syndrome that follows a tourniquet
release or extrication from a crush. Reperfusion also drives fluid out of the plasma into
the swollen limb, which both worsens hypovolemia and raises compartment pressure; a high
compartment pressure and a sustained cuff both injure the limb's peripheral nerve.

No I/O, no wall clock, no globals (spec 0).
"""
from __future__ import annotations

import math

from traumasim.core.enums import LifeStatus, Severity

# limb index -> circulation region index (arm_L, arm_R, leg_L, leg_R)
LIMB_REGION = (2, 3, 7, 8)
LIMB_NAMES = ("arm_L", "arm_R", "leg_L", "leg_R")
# long-bone region -> ("arm" or "leg"); used to flag a fractured limb for GCS/power
_ARM_REGIONS = ("upper_arm", "forearm")
_LEG_REGIONS = ("thigh", "leg", "knee")


def _fracture_flags(p) -> None:
    """Set flags['limb_fx_<i>'] from touched long bones (spec 10.4 motor confound)."""
    fx = [0.0, 0.0, 0.0, 0.0]
    body = p.body
    for sid in sorted(body.touched_ids):
        s = body.structures.get(sid)
        if s is None or s.kind != "bone" or getattr(s, "fracture", 0) <= 0:
            continue
        reg = s.region
        if reg in _ARM_REGIONS:
            base = 0
        elif reg in _LEG_REGIONS:
            base = 2
        else:
            continue
        side = 1 if s.side == "R" else 0
        fx[base + side] = 1.0
    for i in range(4):
        key = "limb_fx_%d" % i
        if fx[i] > 0.5:
            p.flags[key] = 1.0
        elif key in p.flags:
            p.flags[key] = 0.0


_LIMB_IDX = {"arm_L": 0, "arm_R": 1, "leg_L": 2, "leg_R": 3}


def _muscle_mass(p, w) -> None:
    """Surviving fraction of each limb's muscle bulk, volume-weighted over its compartments.

    Destroyed (track) and necrotic (ischaemic) muscle both count as gone. Only touched
    compartments are scanned; the denominator is the limb's static muscle volume, cached on
    first use because the structure set does not change."""
    n = p.neuro
    if not n.limb_muscle_total:
        tot = [0.0, 0.0, 0.0, 0.0]
        for sid, sd in w.data.structure_defs.items():
            if sd.get("kind") != "muscle_compartment":
                continue
            li = _LIMB_IDX.get(str(sd.get("limb", "")), -1)
            if li >= 0:
                tot[li] += float(sd.get("volume_ml", 0.0))
        n.limb_muscle_total = tot
    lost = [0.0, 0.0, 0.0, 0.0]
    body = p.body
    for sid in sorted(body.touched_ids):
        st = body.structures.get(sid)
        if st is None or st.kind != "muscle_compartment":
            continue
        li = _LIMB_IDX.get(str(st.limb), -1)
        if li < 0:
            continue
        vol = float(w.data.structure_defs.get(sid, {}).get("volume_ml", 0.0))
        gone = 1.0 - st.integrity
        if st.necrosis > gone:
            gone = st.necrosis
        lost[li] += gone * vol
    for li in range(4):
        tot = n.limb_muscle_total[li]
        f = 1.0 - lost[li] / tot if tot > 0.0 else 1.0
        if f < 0.0:
            f = 0.0
        if f > 1.0:
            f = 1.0
        n.limb_muscle[li] = f


def step(p, w, dt: float) -> None:
    _muscle_mass(p, w)
    if not p.limbs:
        return
    md = w.data.t("physiology/msk")
    b = p.blood
    cv = p.cv
    ci = w.data.circ
    t = w.t
    mass = p.demographics.mass_kg
    frac = md["muscle_kg_frac"]
    isch_thr = md["perfusion_ischemic_below"]
    reperf = md["reperfused_above"]
    nec_onset = md["ischemia_necrosis_onset_min"]
    nec_rate = md["ischemia_necrosis_rate_per_h"] / 3600.0
    crush_onset = md["crush_onset_min"]
    crush_rate = md["crush_necrosis_rate_per_h"] / 3600.0
    crush_ref = md["crush_ref_kg"]
    lac_kg = md["lactate_mmol_min_per_kg"] / 60.0
    k_leak_kg = md["k_leak_meq_min_per_kg"] / 60.0
    k_nec_kg = md["k_release_meq_per_kg_necrosis"]
    myo_nec_kg = md["myoglobin_mg_per_kg_necrosis"]
    wash_f = 1.0 - math.exp(-dt / (md["washout_tau_min"] * 60.0))
    edema_nec = md["edema_ml_per_kg_necrosis"]
    edema_h = md["edema_ml_per_ischemic_h"]
    edema_max_h = md["edema_max_ischemic_h"]
    edema_f = 1.0 - math.exp(-dt / (md["edema_tau_min"] * 60.0))
    comp_thr = md["comp_cpp_threshold"]
    tq_onset = md["tourniquet_neurapraxia_min"]
    tq_full = md["neurapraxia_full_min"]
    nerve_floor = md["nerve_floor"]
    nerve_rec = math.exp(-dt / (md["nerve_recovery_tau_h"] * 3600.0))
    q0 = cv.q0
    dead = p.status == LifeStatus.DEAD
    dtm = dt / 60.0
    dbp = cv.dbp

    # myoglobin cleared renally regardless of limb state (rhabdomyolysis washout)
    b.myoglobin *= math.exp(-dt / (md["myoglobin_clear_tau_h"] * 3600.0))
    myo_vd_l = md["myoglobin_vd_l_per_kg"] * mass

    for li in range(4):
        lb = p.limbs[li]
        reg = LIMB_REGION[li]
        m_kg = mass * frac[li]
        # perfusion ratio from the last circulation solve
        base_q = q0 * ci.flow_frac[reg]
        perf = (cv.flows[reg] / base_q) if (cv.flows and base_q > 0.0) else 1.0
        if perf < 0.0:
            perf = 0.0
        if dead:
            perf = 0.0
        lb.perfusion = perf

        crush_active = lb.crushed and lb.crush_start_t >= 0.0 and t < lb.crush_end_t
        if lb.crushed and not crush_active and t >= lb.crush_end_t:
            lb.crushed = False
            from traumasim.core.apply import log_event
            log_event(w, p.id, "injury", Severity.NOTICE,
                      "crush released from %s after %.0f min" % (
                          LIMB_NAMES[li], (lb.crush_end_t - lb.crush_start_t) / 60.0))

        sev = (isch_thr - perf) / isch_thr if perf < isch_thr else 0.0
        if sev > 1.0:
            sev = 1.0
        if sev > 0.0:
            lb.ischemia_min += dtm * sev

        # necrosis: warm ischemia after an onset delay, faster under crush load
        nec0 = lb.necrosis
        dnec = 0.0
        if lb.ischemia_min > nec_onset:
            dnec += nec_rate * dt * sev
        if crush_active:
            held = (t - lb.crush_start_t) / 60.0
            if held > crush_onset:
                dnec += crush_rate * dt * (lb.crush_kg / crush_ref if crush_ref > 0.0 else 1.0)
        if dnec > 0.0:
            lb.necrosis = nec0 + dnec
            if lb.necrosis > 1.0:
                lb.necrosis = 1.0
            dnec = lb.necrosis - nec0

        # production of lactate, potassium and myoglobin (trapped until reperfusion)
        if sev > 0.0:
            lb.trapped_lactate_mmol += lac_kg * m_kg * sev * dt
            lb.trapped_k_meq += k_leak_kg * m_kg * sev * dt
        if dnec > 0.0:
            lb.trapped_k_meq += k_nec_kg * m_kg * dnec
            lb.trapped_myoglobin_mg += myo_nec_kg * m_kg * dnec

        occluded = perf < reperf
        lb.occluded = occluded

        # washout once reperfused
        if not occluded:
            dk = lb.trapped_k_meq * wash_f
            lb.trapped_k_meq -= dk
            b.k_load_meq += dk
            lb.released_k_meq += dk
            dl = lb.trapped_lactate_mmol * wash_f
            lb.trapped_lactate_mmol -= dl
            b.lactate_load_mmol += dl
            dm = lb.trapped_myoglobin_mg * wash_f
            lb.trapped_myoglobin_mg -= dm
            if myo_vd_l > 0.0:
                b.myoglobin += dm / myo_vd_l

        # reperfusion edema: fluid leaves the plasma for the swollen limb
        if perf >= reperf and not dead:
            isch_h = lb.ischemia_min / 60.0
            if isch_h > edema_max_h:
                isch_h = edema_max_h
            target = m_kg * edema_nec * lb.necrosis + m_kg * edema_h / mass * isch_h
            new_edema = lb.edema_ml + (target - lb.edema_ml) * edema_f
            dv = new_edema - lb.edema_ml
            if dv > 0.0 or lb.edema_ml > 0.0:
                lb.edema_ml = new_edema
                key = "tissue:" + LIMB_NAMES[li]
                sv = cv.space.get(key, 0.0) + dv
                if sv < 0.0:
                    sv = 0.0
                cv.space[key] = sv
                from traumasim.physio import blood as bloodmod
                bloodmod.add_volume(p, ci, -dv, -1)
                b.refill_ml -= dv

        # compartment pressure from the tissue tamponade model
        from traumasim.physio import hemorrhage
        comp_p, _c = hemorrhage._space_pc(p, w, "tissue:" + LIMB_NAMES[li])
        lb.comp_p = comp_p
        comp_bad = (dbp - comp_p) < comp_thr and lb.edema_ml > 1.0

        # peripheral nerve: cuff/crush occlusion and compartment syndrome injure it
        if occluded or comp_bad:
            lb.nerve_dose_min += dtm
            if comp_bad:
                lb.comp_dose_min += dtm
        else:
            lb.nerve_dose_min *= nerve_rec
        dose = lb.nerve_dose_min
        if dose <= tq_onset:
            nerve_cap = 1.0
        elif dose >= tq_full:
            nerve_cap = nerve_floor
        else:
            nerve_cap = 1.0 - (1.0 - nerve_floor) * (dose - tq_onset) / (tq_full - tq_onset)
        limit = 1.0 - lb.necrosis
        if nerve_cap > limit:
            nerve_cap = limit
        if nerve_cap < 0.0:
            nerve_cap = 0.0
        lb.nerve = nerve_cap

    _fracture_flags(p)
