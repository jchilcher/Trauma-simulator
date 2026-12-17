"""Breath-averaged respiration (spec 9.1-9.3): airway patency, pleural spaces, drive,
mechanical capacity and ventilation. Gas exchange is in gas.py.
"""
from __future__ import annotations

import math

from traumasim.core.enums import Pose, RespPattern


def update_airway(p, w, dt: float) -> None:
    r = p.resp
    rt = w.data.t("physiology/respiration")
    tg = rt["tongue"]
    ar = p.neuro.arousal
    t = 0.0
    if ar < tg["arousal_on"]:
        t = (tg["arousal_on"] - ar) / (tg["arousal_on"] - tg["arousal_full"])
        if t > 1.0:
            t = 1.0
    pose = p.pose
    if pose == Pose.SUPINE:
        pm = tg["supine_mult"]
    elif pose == Pose.RECOVERY:
        pm = tg["recovery_mult"]
    elif pose == Pose.PRONE:
        pm = tg["prone_mult"]
    else:
        pm = tg["sitting_mult"]
    susc = 0.4 + 1.2 * p.traits.airway_difficulty
    if susc > 1.0:
        susc = 1.0
    target = tg["max"] * t * pm * susc * (1.0 - r.airway_maneuver)
    if r.protected:
        target = 0.0
    r.obs_tongue += (target - r.obs_tongue) * (1.0 - math.exp(-dt / 10.0))
    if r.protected:
        pat = 1.0 if r.tube_ok else 0.0
    else:
        pat = 1.0
        for o in (r.obs_tongue, r.obs_blood, r.obs_vomit, r.obs_edema, r.obs_hematoma,
                  r.obs_trauma, r.obs_foreign):
            pat *= (1.0 - o)
    r.patency = pat
    # protective reflexes from lower brainstem function and drugs
    refl = p.neuro.regions[8].function if p.neuro.regions else 1.0
    refl *= (1.0 - p.pharm.effects.get("reflex_depression", 0.0))
    if p.neuro.arousal < 0.3:
        refl *= p.neuro.arousal / 0.3
    r.reflexes = refl
    if r.obs_tongue > 0.25:
        r.sound = "snoring"
    elif r.obs_blood + r.obs_vomit > 0.2:
        r.sound = "gurgling"
    elif r.obs_edema + r.obs_hematoma + r.obs_trauma > 0.3:
        r.sound = "stridor"
    else:
        r.sound = "none"
    if pat < 0.08:
        r.sound = "silent"


def side_frc(p, w, side: int) -> float:
    rt = w.data.t("physiology/respiration")
    return p.base.frc_ml * rt["lung_side_frac"][side]


def update_pleura(p, w, dt: float) -> None:
    """Air and blood in each pleural space; collapse, pressure, venting and drains."""
    r = p.resp
    rt = w.data.t("physiology/respiration")
    ppv = r.bvm_rate > 0.0
    drive_max = rt["tension_drive_mmhg_ppv"] if ppv else rt["tension_drive_mmhg_spont"]
    rr = r.rr
    dtm = dt / 60.0
    ccw = rt["chest_wall_c_ml_mmhg"]
    pn = rt["pleural_normal_mmhg"]
    for side in (0, 1):
        pl = r.pleura[side]
        lung = r.lungs[side]
        cap = side_frc(p, w, side)
        vp = pl.air_ml + pl.blood_ml
        c = vp / cap
        if c > 1.0:
            c = 1.0
        # air leak from the injured lung
        if pl.leak_ml_per_breath > 0.0:
            if pl.one_way:
                drv = pl.pressure if pl.pressure > 0.0 else 0.0
                f = 1.0 - drv / drive_max
                if f < 0.0:
                    f = 0.0
                pl.air_ml += pl.leak_ml_per_breath * rr * f * dtm * (2.0 if ppv else 1.0)
            else:
                f = (1.0 - c) * (1.0 - c)
                pl.air_ml += pl.leak_ml_per_breath * rr * f * dtm
                pl.leak_ml_per_breath *= math.exp(-rt["simple_seal_rate_per_min"] * dtm)
        # open chest wound: the pleura communicates with the atmosphere
        open_hole = pl.open_hole_mm2 > 0.0 and pl.seal == 0
        if open_hole:
            frac = pl.open_hole_mm2 / rt["open_ptx_area_mm2"]
            if frac > 1.0:
                frac = 1.0
            pl.air_ml += rt["open_ptx_air_ml_breath"] * frac * rr * (1.0 - c) * dtm
        vp = pl.air_ml + pl.blood_ml
        excess = vp - cap
        if excess > 0.0:
            pres = excess / ccw
        else:
            pres = pn * (1.0 - vp / cap)
        # venting: open hole, vented seal, needle, chest tube
        g = 0.0
        if open_hole:
            g += 20.0
        if pl.seal == 1 and pl.vent:
            g += 10.0
        if pl.vent and pl.seal != 1:
            g += rt["needle_g_ml_s_mmhg"]
        if pl.drain > 0:
            g += rt["tube_g_ml_s_mmhg"]
        if g > 0.0 and pres > 0.0 and pl.air_ml > 0.0:
            cc = ccw if excess > 0.0 else cap / -pn if pn < 0.0 else ccw
            dv = g * pres * dt / (1.0 + g * dt / cc)
            if dv > pl.air_ml:
                dv = pl.air_ml
            pl.air_ml -= dv
        if pl.drain > 0 and pl.blood_ml > 0.0:
            gb = rt["tube_blood_g_ml_s_mmhg"]
            dv = gb * (pres - pn + 5.0) * dt
            if dv < 0.0:
                dv = 0.0
            if dv > pl.blood_ml:
                dv = pl.blood_ml
            pl.blood_ml -= dv
            pl.drain_out_ml += dv
        if pl.drain > 0 and pl.air_ml > 0.0 and pres <= 0.0:
            pl.air_ml *= math.exp(-dt / 300.0)
        vp = pl.air_ml + pl.blood_ml
        c = vp / cap
        if c > 1.0:
            c = 1.0
        excess = vp - cap
        if excess > 0.0:
            pres = excess / ccw
        else:
            pres = pn * (1.0 - vp / cap)
        if open_hole and pres < 0.0:
            pres = pres * 0.2
        pl.pressure = pres
        pl.collapse = c
        lung.alveolar_ml = side_frc(p, w, side) * (1.0 - c)
        lung.breath_sounds = (1.0 - c) * (0.3 + 0.7 * r.patency)
        lung.excursion = 1.0 - 0.8 * c
    # mediastinal shift, intrathoracic pressure, caval kinking
    pl_l = r.pleura[0].pressure
    pl_r = r.pleura[1].pressure
    shift = (pl_l - pl_r) / rt["mediastinal_shift_mmhg"]
    if shift > 1.0:
        shift = 1.0
    if shift < -1.0:
        shift = -1.0
    r.mediastinal_shift = shift
    # tracheal deviation follows the shift late (minutes)
    r.tracheal_dev += (shift - r.tracheal_dev) * (1.0 - math.exp(-dt / 240.0))
    pit = 0.5 * (pl_l + pl_r)
    # The heart and great veins sit in the mediastinum, between the two pleurae, so at rest
    # they see the mean. Once a hemithorax is hypertensive the mediastinum is pushed away
    # from it and those structures come to lie in that side's pressure instead: averaging
    # the two halved the load, so a 25 mmHg tension delivered 10.5 mmHg to the heart and a
    # casualty sat at MAP 72 with it for eighty minutes instead of arresting.
    sh = shift if shift >= 0.0 else -shift
    if sh > 0.0:
        pmx = pl_l if pl_l > pl_r else pl_r
        if pmx > pit:
            pit += rt["mediastinal_transmit"] * sh * (pmx - pit)
    if ppv:
        pit += rt["pit_transmit_ppv"] * r.bvm_paw_mean
    r.p_it = pit
    pmax = pl_l if pl_l > pl_r else pl_r
    km = 1.0 + rt["caval_kink_gain"] * (pmax if pmax > 0.0 else 0.0)
    p.cv.caval_mult = km


def update_ventilation(p, w, dt: float) -> None:
    r = p.resp
    rt = w.data.t("physiology/respiration")
    b = p.base
    au = p.autonomic
    n = p.neuro
    ve0 = b.rr * b.vt_ml
    # chemical and non-chemical drive (relative to rest)
    # CO2 response: steep above the resting point, shallow below it (the awake
    # "dog-leg"), so non-chemical drives can lower PaCO2 instead of being cancelled
    if r.paco2 >= 40.0:
        f = 1.0 + rt["co2_slope_frac_per_mmhg"] * (r.paco2 - 40.0)
    else:
        f = 1.0 + rt["co2_slope_hypocapnic_frac_per_mmhg"] * (r.paco2 - 40.0)
    if f < rt["co2_drive_floor"]:
        f = rt["co2_drive_floor"]
    if r.pao2 < rt["hypoxia_pao2"]:
        f += rt["hypoxia_gain_frac_per_mmhg"] * (rt["hypoxia_pao2"] - r.pao2)
    if p.blood.ph < 7.38:
        f += rt["acidosis_gain_frac_per_ph"] * (7.38 - p.blood.ph)
    s0 = 0.2
    ds = au.symp - s0
    nc = 0.0
    if ds > 0.0:
        nc += rt["stress_gain"] * ds
    nc += rt["pain_gain"] * p.pain.perceived
    mp0 = p.cv.map0
    if p.cv.map < mp0:
        nc += rt["shock_gain"] * (1.0 - p.cv.map / mp0)
    nc += rt["fear_gain"] * au.fear
    f += nc
    f += p.flags.get("drive_add", 0.0)
    # medulla / pons function and depressant drugs
    if n.regions:
        bs = n.regions[8].function
        pu = n.regions[7].function
        brain = bs * (0.6 + 0.4 * pu)
    else:
        brain = 1.0
    dep = p.pharm.effects.get("resp_depression", 0.0)
    if dep > 1.0:
        dep = 1.0
    f *= brain * (1.0 - dep)
    if r.cold_shock > 0.0:
        f += 2.5 * r.cold_shock
    ve_dem = ve0 * f
    r.ve_demand = ve_dem
    # mechanical capacity
    col = 0.0
    for side in (0, 1):
        col += rt["lung_side_frac"][side] * r.pleura[side].collapse
    mus = n.cord_resp_phrenic * (0.7 + 0.3 * n.cord_resp_intercostal)
    pat = r.patency
    if pat < rt["patency_min_for_vent"]:
        pat = 0.0
    cap = 100000.0 * (1.0 - col) * pat * mus * (1.0 - 0.7 * r.fatigue)
    if p.pharm.effects.get("paralysis", 0.0) > 0.5:
        cap = 0.0
    r.capacity = cap
    if ve_dem <= 0.0 or cap <= 0.0:
        ve = 0.0
    else:
        ve = (ve_dem ** -4.0 + cap ** -4.0) ** -0.25
    # partial obstruction: higher work, lower minute volume
    ve *= pat ** 0.5
    if r.bvm_rate > 0.0:
        ve_b = r.bvm_rate * r.bvm_vt * (1.0 - col) * (r.patency if not r.protected else 1.0)
        if ve_b > ve:
            ve = ve_b
    r.ve = ve
    # rate and depth
    splint = 0.0
    rib = r.lungs[0].rib_fx + r.lungs[1].rib_fx
    if rib > 0:
        splint = p.pain.perceived * (1.0 if rib >= 3 else 0.6)
    if r.bvm_rate > 0.0 and r.bvm_rate * r.bvm_vt >= ve * 0.99:
        rr = r.bvm_rate
        vt = r.bvm_vt
    elif ve <= 1.0:
        rr = 0.0
        vt = 0.0
    else:
        ratio = ve / ve0
        rr = b.rr * ratio ** rt["rr_exponent"]
        # non-chemical drives (stress, pain, hypotension) favour rate over depth
        rr *= 1.0 + rt["nonchem_rate_gain"] * nc * brain
        if p.blood.ph < rt["kussmaul_ph"]:
            rr *= 0.85
        rr *= 1.0 + 0.6 * splint
        if rr < rt["rr_min"] and ve_dem > 0.0:
            rr = rt["rr_min"]
        if rr > rt["rr_max"]:
            rr = rt["rr_max"]
        vt = ve / rr
        vtmax = rt["vt_max_frac_vc"] * (b.tlc_ml - 1200.0) * (1.0 - col)
        if vt > vtmax:
            vt = vtmax
            rr = ve / vt if vt > 0.0 else 0.0
            if rr > rt["rr_max"]:
                rr = rt["rr_max"]
                ve = rr * vt
                r.ve = ve
    r.rr = rr
    r.vt = vt
    # dead space: anatomical plus alveolar dead space from low pulmonary perfusion
    qf = p.cv.q / p.cv.q0 if p.cv.q0 > 0.0 else 1.0
    if qf > 1.0:
        qf = 1.0
    vd = b.dead_space_ml + rt["alveolar_deadspace_gain"] * vt * (1.0 - qf)
    if vd > vt:
        vd = vt
    r.dead_space = vd
    r.va = (vt - vd) * rr
    # work of breathing and fatigue
    wk = rt["work"]
    work = (wk["base"] + (wk["flail_add"] if (r.lungs[0].flail or r.lungs[1].flail) else 0.0)
            + wk["rib_fx_add"] * rib + wk["obstruction_gain"] * (1.0 - r.patency))
    work *= ve / ve0 if ve0 > 0.0 else 1.0
    r.work = work
    if work > wk["fatigue_threshold"]:
        r.fatigue += (1.0 - r.fatigue) * (1.0 - math.exp(-dt / (wk["fatigue_tau_min"] * 60.0)))
    else:
        r.fatigue *= math.exp(-dt / (wk["recovery_tau_min"] * 60.0))
    # apnea timer and pattern
    if rr < 2.0:
        r.apnea_s += dt
    else:
        r.apnea_s = 0.0
    r.pattern = classify_pattern(p, rr, vt, splint)
    # within-breath phase (0..1), advanced at the current respiratory rate. The breath-resolved
    # monitor view and the 3D chest excursion read it; it holds during apnea so the chest is still.
    if rr >= 2.0:
        r.breath_phase = (r.breath_phase + rr * dt / 60.0) % 1.0


def classify_pattern(p, rr: float, vt: float, splint: float) -> int:
    r = p.resp
    b = p.base
    n = p.neuro
    if rr < 2.0 or vt < 50.0:
        return RespPattern.APNEA
    if r.cold_shock > 0.3:
        return RespPattern.COLD_SHOCK
    if n.regions and n.regions[8].function < 0.25 and rr < 10.0:
        return RespPattern.AGONAL
    if p.status == 1:
        return RespPattern.AGONAL
    if n.cord_resp_intercostal < 0.3 and n.cord_resp_phrenic > 0.3:
        return RespPattern.DIAPHRAGMATIC
    pat = n.resp_pattern
    if pat:
        return pat
    if p.blood.ph < 7.25 and vt > 1.3 * b.vt_ml:
        return RespPattern.KUSSMAUL
    if splint > 0.3 and vt < 0.75 * b.vt_ml:
        return RespPattern.SHALLOW
    if rr > 20.0:
        return RespPattern.TACHYPNEIC
    return RespPattern.NORMAL


def step(p, w, dt: float) -> None:
    update_airway(p, w, dt)
    update_pleura(p, w, dt)
    update_ventilation(p, w, dt)
