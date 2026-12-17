"""Thermoregulation (spec 11.3).

Six body segments (head, trunk, arm_L, arm_R, leg_L, leg_R), each a core node and a shell
node, plus a central blood pool. Heat is produced by metabolism (basal, temperature
dependent, plus shivering, seizure and agitation, all already folded into the metabolic
VO2) and lost by convection, radiation, conduction to the ground, evaporation of sweat and
wet clothing, respiration, and evaporation from burns; cold intravenous fluids cool the
blood directly. Clothing adds insulation that collapses when wet. Skin blood flow couples
each core to its shell and is set by a thermoregulatory controller, as are sweating and
shivering; shivering capacity falls with energy depletion, hypoxia, shock, sedatives and
cord injury, and shivering ceases near 30 C.

The 13-node network is advanced by one exact backward-Euler step: each segment's
(core, shell) pair is made affine in the unknown blood temperature, the blood balance then
reduces to one scalar equation, and the segments are back-substituted. This is
unconditionally stable for the 5 s thermal step. No RNG, I/O, wall-clock or globals.
"""
from __future__ import annotations

import math

from traumasim.core.enums import LifeStatus

NSEG = 6
# thermal segment -> circulation region index, for the perfusion that couples core to blood
SEG_REGION = (0, 6, 2, 3, 7, 8)  # head->brain, trunk, arm_L, arm_R, leg_L, leg_R


def _psat_kpa(tc: float) -> float:
    """Saturation vapour pressure of water (kPa) at temperature tc (deg C), Tetens."""
    return 0.61078 * math.exp(17.27 * tc / (tc + 237.3))


def init(p, w) -> None:
    td = w.data.t("physiology/thermal")
    th = p.thermal
    th.core = [td["set_core_c"]] * NSEG
    th.shell = [td["skin_c_ref"]] * NSEG
    th.sbf = [td["sbf0_frac"]] * NSEG
    th.blood_c = td["set_core_c"]
    th.core_c = td["set_core_c"]
    th.mean_skin_c = td["skin_c_ref"]
    th.core_hist = [td["set_core_c"]] * td["cooling_hist_n"]
    th.shiver = 0.0
    th.shiver_capacity = 1.0
    th.sweat_g_min = 0.0
    th.stage = 0


def _clothing(p, w, td: dict):
    """Per-segment (clo, external wetness, active-warming heat W) after wet-insulation loss.

    A covering with vapor_barrier keeps its insulation when wet (e.g. a hypothermia kit's
    outer shell); an active-warming covering adds heat_w, spread over its segments, until
    heat_until_t."""
    names = td["seg_names"]
    clo = [0.0] * NSEG
    wet = [0.0] * NSEG
    heat = [0.0] * NSEG
    for cov in p.clothing:
        segs = [names.index(rg) for rg in cov.regions if rg in names]
        if not segs:
            continue
        hw = cov.heat_w if (cov.heat_w > 0.0 and w.t < cov.heat_until_t) else 0.0
        hw_each = hw / len(segs)
        for i in segs:
            clo[i] += cov.clo
            cw = 0.0 if cov.vapor_barrier else cov.wet
            if cw > wet[i]:
                wet[i] = cw
            heat[i] += hw_each
    return clo, wet, heat


def _burn_area(p, bsa: float):
    """Burned skin area (m2) per thermal segment, from touched skin structures."""
    out = [0.0] * NSEG
    structs = p.body.structures
    for sid in sorted(p.body.touched_ids):
        s = structs.get(sid)
        if s is None or s.kind != "skin" or s.burn_depth < 1:
            continue
        seg = s.thermal_segment
        if 0 <= seg < NSEG:
            out[seg] += s.tbsa_frac * s.burn_frac * bsa
    return out


def step(p, w, dt: float) -> None:
    if not p.thermal.core:
        return
    td = w.data.t("physiology/thermal")
    th = p.thermal
    env = w.environment
    b = p.base
    bsa = b.bsa_m2
    tissue_c = td["tissue_c_j_kg_k"]
    mass = p.demographics.mass_kg
    mfrac = td["mass_frac"]
    sfrac = td["shell_frac"]
    afrac = td["area_frac"]
    cs_cond = td["core_shell_cond_w_k"]
    sbf_cond_max = td["sbf_cond_max_w_k"]
    blood_cond = td["blood_cond_w_k"]
    clo2r = td["clo_to_m2k_w"]

    clo, wet_ext, cover_heat = _clothing(p, w, td)
    burn_area = _burn_area(p, bsa)
    pose = str(int(p.pose))
    gfrac = td["pose_ground_frac"].get(pose, [0.0] * NSEG)
    ifrac = td["immersion_frac"].get(str(int(env.immersion)), [0.0] * NSEG)
    ground_h = td["ground_h_w_m2k"]
    gt = int(env.ground_type)
    gh = ground_h[gt] if 0 <= gt < len(ground_h) else 6.0

    # air-side convective and radiative coefficients
    hc = td["h_conv_a"] * env.wind_mps ** td["h_conv_b"] if env.wind_mps > 0.0 else 0.0
    if hc < td["h_conv_min"]:
        hc = td["h_conv_min"]
    hr = td["h_rad"]
    air_c = env.ambient_c
    rad_c = env.radiant_c
    hum = env.humidity
    psat_air = _psat_kpa(air_c)
    lewis = td["lewis_w_per_m2_kpa"]

    # total metabolic heat (W), split basal vs shivering between segments
    q_met = p.metabolic.vo2 * td["o2_energy_j_ml"] / 60.0
    if q_met < 0.0:
        q_met = 0.0
    shiv = th.shiver
    met_frac = td["met_frac"]
    shiver_frac = td["shiver_frac"]

    # per-segment affine coefficients Tc_i = alpha_i + beta_i * Tb
    alpha = [0.0] * NSEG
    beta = [0.0] * NSEG
    ps_env = [0.0] * NSEG      # stored shell-solve numerators for back-substitution
    ds_env = [0.0] * NSEG
    gcs_l = [0.0] * NSEG
    gcb_l = [0.0] * NSEG
    q_evap_tot = 0.0
    for i in range(NSEG):
        seg_mass = mass * mfrac[i]
        cs_mass = seg_mass * sfrac[i]
        cc_mass = seg_mass - cs_mass
        Cc = cc_mass * tissue_c
        Cs = cs_mass * tissue_c
        ac = Cc / dt
        as_ = Cs / dt
        area = bsa * afrac[i]

        # skin blood flow couples core and shell
        gcs = cs_cond[i] + th.sbf[i] * sbf_cond_max[i]
        gcs_l[i] = gcs
        # core-blood perfusion conductance, scaled by regional perfusion ratio
        reg = SEG_REGION[i]
        perf = 1.0
        if p.cv.flows and p.cv.q0 > 0.0:
            base_q = p.cv.q0 * w.data.circ.flow_frac[reg]
            if base_q > 0.0:
                perf = p.cv.flows[reg] / base_q
                if perf < 0.0:
                    perf = 0.0
                if perf > 2.0:
                    perf = 2.0
        gcb = blood_cond[i] * (0.1 + 0.9 * perf)
        gcb_l[i] = gcb

        # environment conductance: dry (air) and ground, plus immersion
        imf = ifrac[i] if i < len(ifrac) else 0.0
        dry_frac = 1.0 - imf
        wet_cl = clo[i] * (1.0 - wet_ext[i] * td["wet_clo_loss"])
        r_cl = clo2r * wet_cl
        g_env = 0.0
        g_tenv = 0.0
        if dry_frac > 0.0:
            gfr = gfrac[i] if i < len(gfrac) else 0.0
            # air-exposed portion
            air_area = area * dry_frac * (1.0 - gfr)
            if air_area > 0.0:
                r_air = r_cl + 1.0 / (hc + hr)
                g_air = air_area / r_air
                t_air = (hc * air_c + hr * rad_c) / (hc + hr)
                g_env += g_air
                g_tenv += g_air * t_air
            # ground-contact portion
            gnd_area = area * dry_frac * gfr
            if gnd_area > 0.0:
                r_gnd = r_cl + 1.0 / gh
                g_g = gnd_area / r_gnd
                g_env += g_g
                g_tenv += g_g * env.ground_c
        if imf > 0.0:
            im_area = area * imf
            r_im = r_cl * (1.0 - td["wet_clo_loss"]) + 1.0 / td["h_water"]
            g_im = im_area / r_im
            g_env += g_im
            g_tenv += g_im * env.water_c
        t_env = g_tenv / g_env if g_env > 0.0 else air_c

        # evaporation sink at the shell (sweat, wet clothing/rain, burns), dry area only
        q_evap = 0.0
        if dry_frac > 0.0:
            psat_sk = _psat_kpa(th.shell[i])
            e_max = lewis * hc * area * dry_frac * (psat_sk - hum * psat_air) / (1.0 + 0.4 * wet_cl)
            if e_max < 0.0:
                e_max = 0.0
            want = th.sweat_g_min * afrac[i] * td["latent_j_per_g"] / 60.0
            surf_wet = wet_ext[i]
            if env.precipitation > surf_wet:
                surf_wet = env.precipitation
            want += surf_wet * e_max
            if want > e_max:
                want = e_max
            q_evap += want
        # burns evaporate from the wound surface regardless of ambient humidity
        q_evap += burn_area[i] * td["burn_evap_w_per_m2"]
        q_evap_tot += q_evap

        # metabolic heat into this core
        q_prod = q_met * ((1.0 - shiv) * met_frac[i] + shiv * shiver_frac[i])

        # shell solve: Ts = (Ps + gcs*Tc) / Ds
        Ds = as_ + gcs + g_env
        Ps = as_ * th.shell[i] + g_tenv - q_evap + cover_heat[i]
        ds_env[i] = Ds
        ps_env[i] = Ps
        # core solve made affine in Tb
        Dc = (ac + gcs + gcb) - gcs * gcs / Ds
        Pc = ac * th.core[i] + q_prod + gcs * Ps / Ds
        if Dc <= 0.0:
            Dc = 1e-9
        alpha[i] = Pc / Dc
        beta[i] = gcb / Dc

    # blood node balance
    Cb = td["blood_cap_j_k"]
    ab = Cb / dt
    # respiratory heat loss (sensible + latent), applied to the blood pool
    ve_l = p.resp.ve / 1000.0
    q_resp = 0.0
    if ve_l > 0.0:
        sens = ve_l / 60.0 * td["air_density_g_l"] * td["air_cp_j_g_k"] * (th.blood_c - air_c) * td["resp_recovery_frac"]
        psat_exp = _psat_kpa(td["expired_sat_c"])
        w_exp = psat_exp * 1000.0 * 18.015 / (8.314 * (td["expired_sat_c"] + 273.15)) / 1000.0
        w_in = hum * psat_air * 1000.0 * 18.015 / (8.314 * (air_c + 273.15)) / 1000.0
        lat = ve_l / 60.0 * (w_exp - w_in) * td["latent_j_per_g"]
        if lat < 0.0:
            lat = 0.0
        q_resp = sens + lat
    # cold (or warm) intravenous fluids and blood products
    q_inf = th.infusion_heat_j / dt if dt > 0.0 else 0.0
    th.infusion_heat_j = 0.0

    num = ab * th.blood_c + q_inf - q_resp
    den = ab
    for i in range(NSEG):
        num += gcb_l[i] * alpha[i]
        den += gcb_l[i] * (1.0 - beta[i])
    tb = num / den if den > 0.0 else th.blood_c

    # back-substitute segment temperatures, tracking the net change in stored heat
    msk = 0.0
    tissue = tissue_c
    d_stored = td["blood_cap_j_k"] * (tb - th.blood_c)
    for i in range(NSEG):
        tc = alpha[i] + beta[i] * tb
        ts = (ps_env[i] + gcs_l[i] * tc) / ds_env[i] if ds_env[i] > 0.0 else th.shell[i]
        seg_mass = mass * mfrac[i]
        cs_mass = seg_mass * sfrac[i]
        d_stored += (seg_mass - cs_mass) * tissue * (tc - th.core[i])
        d_stored += cs_mass * tissue * (ts - th.shell[i])
        th.core[i] = tc
        th.shell[i] = ts
        msk += ts * afrac[i]
    th.blood_c = tb
    th.core_c = tb
    th.mean_skin_c = msk
    th.evap_w = q_evap_tot

    _controllers(p, w, td, dt)
    # net heat loss (W) by conservation: production plus infusion minus what was stored
    net_loss = q_met + q_inf - d_stored / dt if dt > 0.0 else q_met
    _ledger(p, dt, q_met, net_loss)


def _controllers(p, w, td: dict, dt: float) -> None:
    th = p.thermal
    tb = th.blood_c
    tsk = th.mean_skin_c
    au = p.autonomic

    # sweating: driven by core and skin warmth above set point (sympathetic cholinergic)
    warm_core = tb - td["set_core_c"]
    warm_skin = tsk - td["set_skin_c"]
    sw = 0.0
    if warm_core > 0.0 or warm_skin > 0.0:
        sw = td["sweat_core_gain_g_min_c"] * (warm_core if warm_core > 0.0 else 0.0)
        sw += td["sweat_skin_gain_g_min_c"] * (warm_skin if warm_skin > 0.0 else 0.0)
    # emotional (sympathetic) sweating adds a little
    sw += 4.0 * au.sweat_drive
    if tb >= td["anhidrosis_core_c"]:
        sw = 0.0  # late heat stroke: sweating fails
    if sw > td["sweat_max_g_min"]:
        sw = td["sweat_max_g_min"]
    a = 1.0 - math.exp(-dt / td["sweat_tau_s"])
    th.sweat_g_min += (sw - th.sweat_g_min) * a

    # skin blood flow controller per segment
    sbf0 = td["sbf0_frac"]
    skw = td["sbf_skin_weight"]
    err = (1.0 - skw) * warm_core + skw * warm_skin
    tgt = sbf0
    if err > 0.0:
        tgt = sbf0 + td["sbf_dilate_per_c"] * err
    else:
        tgt = sbf0 + td["sbf_constrict_per_c"] * err
    # neurogenic / cord: below a complete cord lesion the skin stays dilated (warm, dry)
    if tgt < td["sbf_min_frac"]:
        tgt = td["sbf_min_frac"]
    if tgt > td["sbf_max_frac"]:
        tgt = td["sbf_max_frac"]
    asb = 1.0 - math.exp(-dt / td["sbf_tau_s"])
    cordf = p.neuro.cord_region if p.neuro.cord_region else None
    for i in range(NSEG):
        local = tgt
        if cordf is not None:
            reg = SEG_REGION[i]
            lost = 1.0 - cordf[reg]
            if lost > 0.0:
                local = local + (sbf0 * 2.0 - local) * lost  # vasodilated below the lesion
        th.sbf[i] += (local - th.sbf[i]) * asb

    # shivering is a core-temperature reflex (skin only modulates it): no shiver while the
    # core is at or above threshold, which keeps a comfortable patient from shivering
    cold_core = td["shiver_core_threshold_c"] - tb
    cold_skin = td["set_skin_c"] - tsk
    s_tgt = 0.0
    if cold_core > 0.0:
        s_tgt = td["shiver_core_gain_per_c"] * cold_core
        if cold_skin > 0.0:
            s_tgt += td["shiver_skin_gain_per_c"] * cold_skin
    if s_tgt > 1.0:
        s_tgt = 1.0
    cap = _shiver_capacity(p, w, td, tb)
    th.shiver_capacity = cap
    s_tgt *= cap * p.traits.shiver_gain
    if s_tgt > 1.0:
        s_tgt = 1.0
    ash = 1.0 - math.exp(-dt / td["shiver_tau_s"])
    th.shiver += (s_tgt - th.shiver) * ash
    if th.shiver < 1e-3:
        th.shiver = 0.0

    # cold drive to the autonomic system (sympathetic), with a dead band
    cd = 0.0
    if tsk < td["cold_drive_skin_c"]:
        cd += td["cold_drive_skin_gain"] * (td["cold_drive_skin_c"] - tsk)
    if tb < td["cold_drive_core_c"]:
        cd += td["cold_drive_core_gain"] * (td["cold_drive_core_c"] - tb)
    if cd > td["cold_drive_max"]:
        cd = td["cold_drive_max"]
    au.cold_drive = cd

    # cold-shock gasp on sudden cold-water immersion (first minutes)
    r = p.resp
    imm = int(w.environment.immersion)
    if imm > 0 and th.last_immersion == 0 and w.environment.water_c < td["cold_shock_water_c"] \
            and tb > td["cold_shock_core_c"]:
        r.cold_shock = 1.0
    th.last_immersion = imm
    if r.cold_shock > 0.0:
        r.cold_shock *= math.exp(-dt / td["cold_shock_tau_s"])
        if r.cold_shock < 0.02:
            r.cold_shock = 0.0

    # Swiss hypothermia stage and heat stroke
    sc = td["stage_core_c"]
    stage = 0
    if tb < sc[0]:
        stage = 1
    if tb < sc[1]:
        stage = 2
    if tb < sc[2]:
        stage = 3
    if tb < sc[3]:
        stage = 4
    th.stage = stage
    th.heat_stroke = tb >= td["heat_stroke_core_c"] and p.neuro.consciousness < 0.8

    # cooling rate (deg C/h) from the core history ring
    th.core_hist.append(tb)
    n = td["cooling_hist_n"]
    if len(th.core_hist) > n:
        th.core_hist = th.core_hist[-n:]
    if len(th.core_hist) >= 2:
        span = (len(th.core_hist) - 1) * dt
        if span > 0.0:
            th.cooling_rate_c_h = (th.core_hist[0] - th.core_hist[-1]) / span * 3600.0


def _shiver_capacity(p, w, td: dict, tb: float) -> float:
    cap = 1.0
    cap *= p.metabolic.glycogen
    sao2 = p.resp.sao2
    if sao2 < td["shiver_hypoxia_sao2"]:
        cap *= sao2 / td["shiver_hypoxia_sao2"]
    mp = p.cv.map
    if mp < td["shiver_shock_map"] + 20.0:
        f = (mp - td["shiver_shock_map"]) / 20.0
        if f < 0.0:
            f = 0.0
        cap *= f
    fx = p.pharm.effects
    for key in td["shiver_drug_keys"]:
        cap *= 1.0 - fx.get(key, 0.0)
    # cord injury removes shivering below the lesion
    if p.neuro.cord_region:
        avg = 0.0
        for i in range(NSEG):
            avg += p.neuro.cord_region[SEG_REGION[i]]
        cap *= avg / NSEG
    # ramp off between the cease and full-shiver core temperatures
    cease = td["shiver_cease_core_c"]
    full = td["shiver_full_core_c"]
    if tb <= cease:
        return 0.0
    if tb < full:
        cap *= (tb - cease) / (full - cease)
    if cap < 0.0:
        cap = 0.0
    if cap > 1.0:
        cap = 1.0
    return cap


def _ledger(p, dt: float, q_in: float, q_out: float) -> None:
    th = p.thermal
    th.heat_prod_w = q_in
    th.heat_loss_w = q_out
    th.heat_in_j += q_in * dt
    th.heat_out_j += q_out * dt
    th.stored_j = th.heat_in_j - th.heat_out_j
