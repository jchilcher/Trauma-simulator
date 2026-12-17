"""Per-patient update in the order of spec 6.3.

1. Commands are applied by the scheduler before this call.
2. Injury progression: bleed-site conductances, pericardial drainage, device effects.
3. Fluids and blood composition: infusions, transcapillary exchange, urine, citrate/iCa.
4. Circulation (quasi-steady network; bleeding losses are solved inside it).
5. Respiration and gas exchange.
6. Metabolism and acid-base; cardiac rhythm.
7. Brain regions and consciousness.
8. Autonomic integration.
9. Thermal.
10. Coagulation and clots.
11. Pharmacology.
12. Pain.
13. Ischemia accounting (regional, inside metabolism).
14. Event detection.

Thermal (9), pharmacology (11) and pain (12) join this sequence with milestones M3 and M5.

In T1 the fast group (2, 4, 5) runs at 10 Hz and the rest at 1 Hz; in T2 everything runs
at the T2 step. T0 (until the pulsatile model takes over in tiers) runs the fast group
every master step.
"""
from __future__ import annotations

from traumasim.core.enums import LifeStatus
from traumasim.physio import autonomic, blood, cardio_t0, circulation, coag, cord, events, eyes, fluids, gas
from traumasim.physio import burns, explainrec, handling, hemorrhage, intracranial, metabolic, msk, neuro, pain, resp, rhythm, seizure
from traumasim.physio import skin, thermal
from traumasim.interventions import engine as iv_engine

MODE_T0 = 0


def step_patient(p, w, mode: int, dt_fast: float, do_resp: bool, dt_resp: float,
                 do_slow: bool, dt_slow: float, do_thermal: bool, dt_thermal: float) -> None:
    fast = do_resp or mode == MODE_T0
    dtc = dt_fast
    # 2. injury progression and device effects
    if do_slow:
        iv_engine.progress(p, w, dt_slow)
        hemorrhage.pericardial_drain(p, w, dt_slow)
        msk.step(p, w, dt_slow)
        burns.step(p, w, dt_slow)
    iv_engine.apply_persistent(p, w)
    lk = None
    if fast:
        lk = hemorrhage.prepare(p, w, dtc)
    # 3. fluids and blood composition
    if do_slow:
        fluids.run_infusions(p, w, dt_slow)
        fluids.step(p, w, dt_slow)
        blood.clear_citrate(p, w, dt_slow)
        blood.ionized_calcium(p, w)
        blood.derive(p, w)
    # 4. circulation
    if fast:
        neuro.posture_step(p, w)  # stand/collapse by consciousness -> hydrostatic load on circulation
        circulation.update_autoregulation(p, w, dtc)
        hemorrhage.update_pericardium(p, w)
        v_before = blood.volume(p)
        phs = circulation.step(p, w, dtc, lk)
        lost = hemorrhage.finish(p, w, dtc, lk, phs)
        blood.remove_whole(p, lost, v_before)
        blood.derive(p, w)
        # T0 overlay: beat-resolved pulsatile pressure on top of the canonical mean
        if mode == MODE_T0 and p.cv.t0.active:
            cardio_t0.step(p, w, dtc)
    # 5. respiration and gas exchange
    if do_resp:
        resp.step(p, w, dt_resp)
        gas.step(p, w, dt_resp)
    if do_slow:
        # 6. metabolism, acid-base, rhythm
        metabolic.step(p, w, dt_slow)
        rhythm.step(p, w, dt_slow)
        # 7. intracranial pressure, brain regions, cord/nerves, seizures, eyes
        cord.step(p, w, dt_slow)
        intracranial.step(p, w, dt_slow)
        neuro.step(p, w, dt_slow)
        seizure.step(p, w, dt_slow)
        eyes.step(p, w, dt_slow)
        # 8. autonomic
        autonomic.step(p, w, dt_slow)
    # 9. thermal (and skin appearance), at the slow thermal cadence
    if do_thermal:
        thermal.step(p, w, dt_thermal)
        skin.step(p, w, dt_thermal)
    if do_slow:
        # 10. coagulation
        coag.step(p, w, dt_slow)
        # 11. pharmacology (PK/PD)
        from traumasim.pharm import pkpd
        pkpd.step(p, w, dt_slow)
        # 12. pain and nociception
        pain.step(p, w, dt_slow)
        # handling: the transient disturbance from a move fades between moves
        handling.decay(p, w, dt_slow)
        # 13. causal explainer recording (focused patients in explain mode only)
        if p.explain.enabled and p.id in w.focus_ids:
            explainrec.record(p, w)
        # 14. events
        events.step(p, w)
    if p.status == LifeStatus.DEAD:
        p.cv.cpr_active = False
    p.last_step_t = w.t
