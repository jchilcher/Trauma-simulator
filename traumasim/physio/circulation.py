"""Quasi-steady circulation used by T2 and T1 (spec 8.3).

Systemic compartments (aorta, central veins, regional beds and veins) form a linear RC
network integrated with implicit Euler: each compliance acts as a conductance C/dt to its
previous pressure, so the step is unconditionally stable for any dt. The heart and the
pulmonary circulation form an algebraic block in quasi-steady state; cardiac output Q is
the root of the block's volume balance (venous return in, ventricular output and block
volume change out), which is monotone in Q. Bleed sites enter the network as leak
conductances (implicit losses). Total blood volume is conserved exactly: the heart
compartment takes the residual of the root solve.

The cardiac function curve is the cycle-averaged form of the time-varying elastance
model used by T0: end-systolic volume from the ESPVR (V0s + Pes/Emax), end-diastolic
volume from the exponential EDPVR, filling limited by diastolic time.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from traumasim.core.enums import Rhythm

PUMP_RHYTHMS = (Rhythm.SINUS, Rhythm.AF, Rhythm.VT_PULSE)


@dataclass(slots=True)
class Leaks:
    """Bleed conductances for one step, aggregated by network node (see hemorrhage.py)."""
    site_g: list[float] = field(default_factory=list)
    site_l: list[float] = field(default_factory=list)
    site_pf: list[float] = field(default_factory=list)
    bed_g: list[float] = field(default_factory=list)
    bed_l: list[float] = field(default_factory=list)
    ven_g: list[float] = field(default_factory=list)
    ven_l: list[float] = field(default_factory=list)
    ao_gm: float = 0.0
    ao_g: float = 0.0
    ao_l: float = 0.0
    svc_g: float = 0.0
    svc_l: float = 0.0
    ia_g: float = 0.0
    ia_l: float = 0.0
    it_g: float = 0.0
    it_l: float = 0.0
    pa_g: float = 0.0
    pa_l: float = 0.0
    pv_g: float = 0.0
    pv_l: float = 0.0
    ht_g: float = 0.0
    ht_l: float = 0.0


def new_leaks(n: int) -> Leaks:
    lk = Leaks()
    lk.site_g = [0.0] * n
    lk.site_l = [0.0] * n
    lk.site_pf = [0.0] * n
    lk.bed_g = [0.0] * n
    lk.bed_l = [0.0] * n
    lk.ven_g = [0.0] * n
    lk.ven_l = [0.0] * n
    return lk


@dataclass(slots=True)
class HeartCtx:
    hr: float = 70.0
    ff: float = 0.95
    emax_l: float = 2.5
    emax_r: float = 0.6
    a_l: float = 0.83
    a_r: float = 0.6
    k_l: float = 0.0215
    k_r: float = 0.022
    v0d_l: float = 10.0
    v0d_r: float = 15.0
    v0s_l: float = 5.0
    v0s_r: float = 10.0
    pext: float = -4.0
    pit: float = -4.0
    c_pp: float = 1.9
    fmap: float = 0.333
    pes_frac: float = 0.9
    pa_sys: float = 1.45
    r_pa: float = 0.08
    r_pv: float = 0.01
    atr_v0: float = 40.0
    atr_c: float = 3.0
    v0_pa: float = 100.0
    v0_pv: float = 200.0
    c_pa: float = 3.3
    c_pv: float = 12.0
    m0: float = 0.0
    mq: float = 1.0
    mr: float = 1.0
    rap_prev: float = 3.5
    vr0: float = 0.0
    vrq: float = 0.0
    vrr: float = 0.0
    valg_old: float = 600.0
    dt: float = 0.5
    pa_g: float = 0.0
    pa_l: float = 0.0
    pv_g: float = 0.0
    pv_l: float = 0.0
    ht_g: float = 0.0
    ht_l: float = 0.0
    ht_frac: float = 0.55
    qcpr: float = 0.0
    # outputs of the last evaluation
    rap: float = 3.5
    lap: float = 7.0
    ppa: float = 15.0
    ppv: float = 8.0
    vpa: float = 150.0
    vpv: float = 300.0
    vheart: float = 290.0
    lalg: float = 0.0
    esv_l: float = 50.0
    esv_r: float = 50.0
    edv_l: float = 125.0
    edv_r: float = 130.0
    sv: float = 80.0
    phs: float = 50.0


def fill_factor(hr: float, cp: dict) -> float:
    """Fraction of full diastolic filling achieved at heart rate hr."""
    if hr < 1.0:
        return 1.0
    rr = 60.0 / hr
    ts = cp["systole_s_at_rr1"] * math.sqrt(rr)
    td = rr - ts
    if td < 0.02:
        td = 0.02
    return 1.0 - math.exp(-td / cp["fill_tau_s"])


def map_form(hr: float, cp: dict) -> float:
    f = cp["map_form_factor"] + cp["map_form_hr_slope"] * (hr - 60.0)
    if f < 0.3:
        f = 0.3
    if f > 0.5:
        f = 0.5
    return f


def inv_edpvr(ptm: float, a: float, k: float, v0d: float) -> float:
    if ptm < -0.9 * a:
        v = v0d + math.log(0.1) / k + (ptm + 0.9 * a) / (k * 0.1 * a)
    else:
        v = v0d + math.log(1.0 + ptm / a) / k
    vmin = 0.3 * v0d
    return v if v > vmin else vmin


def _f_active(h: HeartCtx, q: float) -> float:
    sv = q * 60.0 / h.hr
    map_e = h.m0 + h.mq * q + h.mr * h.rap_prev
    pp = sv / h.c_pp
    sbp = map_e + (1.0 - h.fmap) * pp
    pes_l = h.pes_frac * sbp - h.pext
    if pes_l < 0.0:
        pes_l = 0.0
    esv_l = h.v0s_l + pes_l / h.emax_l
    edv_l = esv_l + sv / h.ff
    x = h.k_l * (edv_l - h.v0d_l)
    if x > 30.0:
        x = 30.0
    lap_tm = h.a_l * (math.exp(x) - 1.0)
    lap = lap_tm + h.pext
    ppv = lap + q * h.r_pv
    ppa = ppv + q * h.r_pa
    pes_r = h.pa_sys * ppa - h.pext
    if pes_r < 0.0:
        pes_r = 0.0
    esv_r = h.v0s_r + pes_r / h.emax_r
    edv_r = esv_r + sv / h.ff
    x = h.k_r * (edv_r - h.v0d_r)
    if x > 30.0:
        x = 30.0
    rap_tm = h.a_r * (math.exp(x) - 1.0)
    rap = rap_tm + h.pext
    atr = h.atr_c * ((rap_tm if rap_tm > 0.0 else 0.0) + (lap_tm if lap_tm > 0.0 else 0.0))
    vheart = esv_l + esv_r + sv + 2.0 * h.atr_v0 + atr
    vpa = h.v0_pa + h.c_pa * (ppa - h.pit)
    vpv = h.v0_pv + h.c_pv * (ppv - h.pit)
    phs = h.ht_frac * map_e + (1.0 - h.ht_frac) * rap
    lalg = h.pa_g * ppa - h.pa_l + h.pv_g * ppv - h.pv_l + h.ht_g * phs - h.ht_l
    h.phs = phs
    valg = vheart + vpa + vpv
    h.rap = rap
    h.lap = lap
    h.ppa = ppa
    h.ppv = ppv
    h.vpa = vpa
    h.vpv = vpv
    h.vheart = vheart
    h.lalg = lalg
    h.esv_l = esv_l
    h.esv_r = esv_r
    h.edv_l = esv_l + sv
    h.edv_r = esv_r + sv
    h.sv = sv
    return h.vr0 + h.vrq * q + h.vrr * rap - q - lalg - (valg - h.valg_old) / h.dt


def _f_arrest(h: HeartCtx, rap: float) -> float:
    q = h.qcpr
    rap_tm = rap - h.pext
    edv_r = inv_edpvr(rap_tm, h.a_r, h.k_r, h.v0d_r)
    lap = rap
    lap_tm = rap_tm
    edv_l = inv_edpvr(lap_tm, h.a_l, h.k_l, h.v0d_l)
    ppv = lap + q * h.r_pv
    ppa = ppv + q * h.r_pa
    atr = h.atr_c * (2.0 * rap_tm if rap_tm > 0.0 else 0.0)
    vheart = edv_l + edv_r + 2.0 * h.atr_v0 + atr
    vpa = h.v0_pa + h.c_pa * (ppa - h.pit)
    vpv = h.v0_pv + h.c_pv * (ppv - h.pit)
    map_e = h.m0 + h.mq * q + h.mr * rap
    phs = h.ht_frac * map_e + (1.0 - h.ht_frac) * rap
    lalg = h.pa_g * ppa - h.pa_l + h.pv_g * ppv - h.pv_l + h.ht_g * phs - h.ht_l
    h.phs = phs
    valg = vheart + vpa + vpv
    h.rap = rap
    h.lap = lap
    h.ppa = ppa
    h.ppv = ppv
    h.vpa = vpa
    h.vpv = vpv
    h.vheart = vheart
    h.lalg = lalg
    h.esv_l = edv_l
    h.esv_r = edv_r
    h.edv_l = edv_l
    h.edv_r = edv_r
    h.sv = q * 60.0 / 100.0
    return h.vr0 + h.vrq * q + h.vrr * rap - q - lalg - (valg - h.valg_old) / h.dt


def _f(h: HeartCtx, arrest: bool, x: float) -> float:
    if arrest:
        return _f_arrest(h, x)
    return _f_active(h, x)


def root_decreasing(h: HeartCtx, arrest: bool, x: float, lo: float, hi: float,
                    tol: float) -> tuple[float, int]:
    """Root of the decreasing function _f on [lo, hi] by bracketed Illinois secant.

    Returns (x, status): status 0 found, -1 root below lo, +1 root above hi.
    """
    if x < lo:
        x = lo
    if x > hi:
        x = hi
    fx = _f(h, arrest, x)
    step = 0.02 * abs(x) + 0.5
    if fx > 0.0:
        a = x
        fa = fx
        b = x + step
        if b > hi:
            b = hi
        fb = _f(h, arrest, b)
        n = 0
        while fb > 0.0 and b < hi and n < 50:
            a = b
            fa = fb
            step *= 3.0
            b = b + step
            if b > hi:
                b = hi
            fb = _f(h, arrest, b)
            n += 1
        if fb > 0.0:
            return b, 1
    else:
        b = x
        fb = fx
        a = x - step
        if a < lo:
            a = lo
        fa = _f(h, arrest, a)
        n = 0
        while fa < 0.0 and a > lo and n < 50:
            b = a
            fb = fa
            step *= 3.0
            a = a - step
            if a < lo:
                a = lo
            fa = _f(h, arrest, a)
            n += 1
        if fa < 0.0:
            return a, -1
    side = 0
    c = a
    for _ in range(80):
        den = fb - fa
        if den == 0.0:
            c = 0.5 * (a + b)
        else:
            c = (a * fb - b * fa) / den
        if c <= a or c >= b:
            c = 0.5 * (a + b)
        fc = _f(h, arrest, c)
        if fc == 0.0 or (b - a) < tol * (1.0 + abs(c)):
            break
        if fc > 0.0:
            a = c
            fa = fc
            if side == 1:
                fb *= 0.5
            side = 1
        else:
            b = c
            fb = fc
            if side == -1:
                fa *= 0.5
            side = -1
        if abs(fc) < 1e-9:
            break
    _f(h, arrest, c)
    return c, 0


def heart_params(p, cp: dict, h: HeartCtx) -> None:
    """Fill the chamber parameters of h from the patient's current state."""
    cv = p.cv
    lv = cp["lv"]
    rv = cp["rv"]
    h.hr = cv.hr if cv.hr > 1.0 else 1.0
    ff = fill_factor(h.hr, cp)
    if cv.rhythm == Rhythm.AF:
        ff *= cp["af_fill_mult"]
    h.ff = ff
    con = cv.contractility
    if con < 0.02:
        con = 0.02
    h.emax_l = lv["emax"] * con
    h.emax_r = rv["emax"] * con
    h.a_l = cv.lv_a
    h.a_r = cv.rv_a
    h.k_l = lv["k"]
    h.k_r = rv["k"]
    h.v0d_l = lv["v0d"]
    h.v0d_r = rv["v0d"]
    h.v0s_l = lv["v0s"]
    h.v0s_r = rv["v0s"]
    h.c_pp = cv.c_pp
    h.fmap = map_form(h.hr, cp)
    h.pes_frac = cp["pes_frac_sbp"]
    h.pa_sys = cp["pa_sys_per_mean"]
    h.r_pa = cv.r_pa
    h.r_pv = cv.r_pv
    h.atr_v0 = cp["atria"]["v0"]
    h.atr_c = cp["atria"]["c"]


def step(p, w, dt: float, lk: Leaks) -> float:
    """Advance the systemic network by dt and solve the cardiac block (implicit)."""
    data = w.data
    ci = data.circ
    cp = data.t("circulation/cardio")
    cv = p.cv
    au = p.autonomic
    vol = cv.vol
    c_base = cv.c
    v0b = cv.v0b
    nreg = len(ci.regions)
    ncomp = len(vol)
    ag = data.t("circulation/autonomic")  # one lookup, reused below (bit-identical)
    s0 = ag["s0"]
    pit = p.resp.p_it
    pext_h = pit + cv.p_peri
    # hydrostatic offsets (pose). The pose is a discrete enum, but a real postural change (standing
    # up, or collapsing) redistributes blood and lets the baroreflex catch up over seconds, not
    # instantly. Stepping pose_hydro directly makes a collapse snap the orthostatic load off in one
    # tick, so the baroreflex sees MAP jump and withdraws sympathetic tone -- the patient's HR/BP
    # transiently overshoot and they look recovered. Lerp a continuous fraction toward the pose
    # target (tau ~ 8 s) so the load ramps in/out smoothly and that artifact disappears.
    hydro_tgt = cp["pose_hydro"][p.pose]
    if cv.pose_hydro_f < 0.0:
        cv.pose_hydro_f = hydro_tgt  # seed on first step (no transient at spawn)
    else:
        a = dt / (cp["pose_hydro_tau_s"] + dt)
        cv.pose_hydro_f += (hydro_tgt - cv.pose_hydro_f) * a
    ph = cv.pose_hydro_f * cp["standing_pool_frac"] * cp["mmhg_per_m_blood"]
    # effective unstressed volume, compliance and previous pressure for each compartment
    v0 = [0.0] * ncomp
    ce = [0.0] * ncomp
    pold = [0.0] * ncomp
    ext = [0.0] * ncomp
    thor = ci.thoracic
    cmult = cp["collapse_c_mult"]
    total_old = 0.0
    for k in range(ncomp):
        v0[k] = v0b[k]
        ext[k] = pit if thor[k] else 0.0
        total_old += vol[k]
    tone_v = au.tone_v
    rg = ag["venous_recruit_gain"]
    cg = ag["venous_compliance_gain"]
    for i in range(nreg):
        bi = ci.bed[i]
        vi = ci.ven[i]
        dsv = tone_v[i] - s0
        f = 1.0 - ci.symp_v[i] * rg * dsv
        if f < 0.4:
            f = 0.4
        if f > 1.4:
            f = 1.4
        v0[vi] = v0b[vi] * f
        hh = -ci.hydro[i] * ph
        ext[bi] = -hh
        ext[vi] = -hh
    for k in range(ncomp):
        c = c_base[k]
        if c <= 0.0:
            continue
        if vol[k] < v0[k]:
            c = c * cmult
        ce[k] = c
        pold[k] = (vol[k] - v0[k]) / c + ext[k]
    for i in range(nreg):
        vi = ci.ven[i]
        dsv = tone_v[i] - s0
        f = 1.0 - ci.symp_v[i] * cg * dsv
        if f < 0.6:
            f = 0.6
        if f > 1.3:
            f = 1.3
        if vol[vi] >= v0[vi]:
            ce[vi] *= f
            pold[vi] = (vol[vi] - v0[vi]) / ce[vi] + ext[vi]
    idt = 1.0 / dt
    # ---- regional elimination: flows affine in (MAP, Pc) --------------------------------
    qa_m = [0.0] * nreg
    qa_c = [0.0] * nreg
    qa_0 = [0.0] * nreg
    qo_m = [0.0] * nreg
    qo_c = [0.0] * nreg
    qo_0 = [0.0] * nreg
    co_a = [0.0] * (3 * nreg)
    co_b = [0.0] * (3 * nreg)
    co_v = [0.0] * (3 * nreg)
    g1s = [0.0] * nreg
    gds = [0.0] * nreg
    wfs = [0.0] * nreg
    wfon = [False] * nreg
    tone_r = au.tone_r
    gain_a = ag["arterial_gain"]
    rmax = cp["max_resistance_mult"]
    rmin = cp["min_resistance_mult"]
    pfd = cp["conduit_pf_default"]
    vcol = cp["venous_collapse_mmhg"]
    icp = p.neuro.icp
    psvc_prev = cv.p[ci.svc] if cv.p else 4.5
    brain_i = ci.region_index.get("brain", -1)
    sbp_prev = cv.sbp
    dbp_prev = cv.dbp
    for i in range(nreg):
        bi = ci.bed[i]
        vi = ci.ven[i]
        ra0 = cv.ra0[i]
        m = 1.0 + gain_a * ci.symp_r[i] * (tone_r[i] - s0)
        m *= cv.auto[i] * cv.region_r[i]
        if m < rmin:
            m = rmin
        if m > rmax:
            m = rmax
        ra = ra0 * m
        sg = lk.site_g[i]
        pf = lk.site_pf[i] if sg > 0.0 else pfd
        r1 = (1.0 - pf) * ra0
        if r1 < 1e-4 * ra0:
            r1 = 1e-4 * ra0
        r2 = ra - r1
        if r2 < 0.05 * ra0:
            r2 = 0.05 * ra0
        g1 = 1.0 / r1
        g2 = 1.0 / r2
        gv = 1.0 / cv.rv[i]
        gd = 1.0 / cv.rd[i]
        wf = 0.0
        wfo = False
        cuff = cv.cuff_p[i]
        if cuff > 0.0:
            ppl = sbp_prev - dbp_prev
            if cuff >= sbp_prev:
                fa = 0.0
            elif cuff <= dbp_prev or ppl <= 0.0:
                fa = 1.0
            else:
                fa = (sbp_prev - cuff) / ppl
            g1 *= fa
            if fa <= 0.0:
                gd = 0.0
            elif cuff > psvc_prev:
                if cv.ven_p and cv.ven_p[i] >= cuff - 1.0:
                    wf = cuff
                    wfo = True
                else:
                    gd = 0.0
        if i == brain_i and icp > psvc_prev and icp > wf:
            wf = icp
            wfo = True
        # extrathoracic veins collapse where they enter the thorax once the central
        # pressure falls below the surrounding (atmospheric) pressure: the plateau of
        # the venous return curve
        if ci.inlet[i] and gd > 0.0 and psvc_prev < vcol and vcol > wf:
            if cv.ven_p and cv.ven_p[i] < vcol:
                gd = 0.0
                wfo = False
            else:
                wf = vcol
                wfo = True
        g1s[i] = g1
        gds[i] = gd
        wfs[i] = wf
        wfon[i] = wfo
        kb = ce[bi] * idt
        kv = ce[vi] * idt
        # vein node
        dv = gv + gd + lk.ven_g[i] + kv
        av = gv / dv
        if wfo:
            bv = 0.0
            cvv = (lk.ven_l[i] + kv * pold[vi] + gd * wf) / dv
        else:
            bv = gd / dv
            cvv = (lk.ven_l[i] + kv * pold[vi]) / dv
        # bed node
        db = g2 + gv * (1.0 - av) + lk.bed_g[i] + kb
        ab = g2 / db
        bb = gv * bv / db
        cb = (gv * cvv + lk.bed_l[i] + kb * pold[bi]) / db
        # arterial site node
        da = g1 + g2 * (1.0 - ab) + sg
        aa = g1 / da
        ba = g2 * bb / da
        ca = (g2 * cb + lk.site_l[i]) / da
        j = 3 * i
        co_a[j] = aa
        co_a[j + 1] = ba
        co_a[j + 2] = ca
        pbm = ab * aa
        pbc = ab * ba + bb
        pb0 = ab * ca + cb
        co_b[j] = pbm
        co_b[j + 1] = pbc
        co_b[j + 2] = pb0
        pvm = av * pbm
        pvc = av * pbc + bv
        pv0 = av * pb0 + cvv
        co_v[j] = pvm
        co_v[j + 1] = pvc
        co_v[j + 2] = pv0
        qa_m[i] = g1 * (1.0 - aa)
        qa_c[i] = -g1 * ba
        qa_0[i] = -g1 * ca
        if wfo:
            qo_m[i] = gd * pvm
            qo_c[i] = gd * pvc
            qo_0[i] = gd * (pv0 - wf)
        else:
            qo_m[i] = gd * pvm
            qo_c[i] = gd * (pvc - 1.0)
            qo_0[i] = gd * pv0
    # ---- central 4x4 system: x = [MAP, Psvc, Pia, Pit]; rhs columns [1, Q, RAP] ---------
    ao = ci.aorta
    sv_ = ci.svc
    ia = ci.ivc_abd
    it = ci.ivc_thor
    kao = ce[ao] * idt
    ksv = ce[sv_] * idt
    kia = ce[ia] * idt
    kit = ce[it] * idt
    gsvc = 1.0 / (cv.r_svc * cv.caval_mult)
    gia = 1.0 / cv.r_ivca
    git = 1.0 / (cv.r_ivct * cv.caval_mult)
    # abdominal IVC collapses at the diaphragm when the thoracic IVC pressure falls
    # below intra-abdominal pressure (waterfall); no flow once it is below it itself
    pcol_a = cv.iap
    ia_wf = False
    if cv.p and cv.p[it] < pcol_a:
        if cv.p[ia] < pcol_a:
            gia = 0.0
        else:
            ia_wf = True
    a00 = kao + lk.ao_gm
    a01 = 0.0
    a02 = 0.0
    r0c = kao * pold[ao] + lk.ao_l
    a10 = 0.0
    a11 = ksv + gsvc + lk.svc_g
    r1c = ksv * pold[sv_] + lk.svc_l
    a20 = 0.0
    a22 = kia + gia + lk.ia_g
    r2c = kia * pold[ia] + lk.ia_l
    if ia_wf:
        r2c += gia * pcol_a
    for i in range(nreg):
        a00 += qa_m[i]
        r0c -= qa_0[i]
        if ci.drain[i] == sv_:
            a01 += qa_c[i]
            a10 -= qo_m[i]
            a11 -= qo_c[i]
            r1c += qo_0[i]
        else:
            a02 += qa_c[i]
            a20 -= qo_m[i]
            a22 -= qo_c[i]
            r2c += qo_0[i]
    a32 = -gia
    if ia_wf:
        a23 = 0.0
        a33 = kit + git + lk.it_g
        r3c = kit * pold[it] + lk.it_l - gia * pcol_a
    else:
        a23 = -gia
        a33 = kit + gia + git + lk.it_g
        r3c = kit * pold[it] + lk.it_l
    # rows: (a00 a01 a02 0 | r0c, 1, 0) (a10 a11 0 0 | r1c, 0, gsvc)
    #       (a20 0 a22 a23 | r2c, 0, 0) (0 0 a32 a33 | r3c, 0, git)
    # eliminate x3 from row 2 using row 3: x3 = (r3 - a32 x2)/a33
    f3 = a23 / a33
    a22p = a22 - f3 * a32
    r2c_p = r2c - f3 * r3c
    r2r_p = -f3 * git
    # x2 = (r2 - a20 x0)/a22p ; x1 = (r1 - a10 x0)/a11
    # row 0: a00 x0 + a01 x1 + a02 x2 = r0
    d0 = a00 - a01 * a10 / a11 - a02 * a20 / a22p
    m0 = (r0c - a01 * r1c / a11 - a02 * r2c_p / a22p) / d0
    mq = 1.0 / d0
    mr = (-a01 * gsvc / a11 - a02 * r2r_p / a22p) / d0
    s1c = (r1c - a10 * m0) / a11
    s1q = -a10 * mq / a11
    s1r = (gsvc - a10 * mr) / a11
    s2c = (r2c_p - a20 * m0) / a22p
    s2q = -a20 * mq / a22p
    s2r = (r2r_p - a20 * mr) / a22p
    s3c = (r3c - a32 * s2c) / a33
    s3q = -a32 * s2q / a33
    s3r = (git - a32 * s2r) / a33
    vr0 = gsvc * s1c + git * s3c
    vrq = gsvc * s1q + git * s3q
    vrr = gsvc * (s1r - 1.0) + git * (s3r - 1.0)
    # ---- cardiac block ---------------------------------------------------------------------
    h = HeartCtx()
    heart_params(p, cp, h)
    h.pext = pext_h
    h.pit = pit
    pa_i = ci.pa
    pv_i = ci.pv
    h.v0_pa = v0[pa_i]
    h.v0_pv = v0[pv_i]
    h.c_pa = c_base[pa_i]
    h.c_pv = c_base[pv_i]
    h.m0 = m0
    h.mq = mq
    h.mr = mr
    h.rap_prev = cv.cvp
    h.vr0 = vr0
    h.vrq = vrq
    h.vrr = vrr
    h.valg_old = vol[ci.heart] + vol[pa_i] + vol[pv_i]
    h.dt = dt
    h.pa_g = lk.pa_g
    h.pa_l = lk.pa_l
    h.pv_g = lk.pv_g
    h.pv_l = lk.pv_l
    h.ht_g = lk.ht_g
    h.ht_l = lk.ht_l
    h.ht_frac = data.t("circulation/hemorrhage")["heart_source_frac_map"]
    h.qcpr = cv.cpr_quality * cp["cpr"]["co_frac_good"] * cv.q0 if cv.cpr_active else 0.0
    pumping = cv.rhythm in PUMP_RHYTHMS
    q = 0.0
    if pumping:
        q, st = root_decreasing(h, False, cv.q if cv.q > 0.5 else 0.5 * cv.q0, 0.0, 30.0 * cv.q0, 1e-10)
        if st == -1:
            pumping = False
    cv.rosc_map_est = 0.0
    if not pumping and cv.rhythm == Rhythm.PEA:
        # pseudo-PEA: the pressure the heart would make if it beat at its sinus rate now
        # (the cause reversed: volume back, tension or tamponade relieved)
        hr_s = h.hr
        ff_s = h.ff
        fm_s = h.fmap
        hrt = p.autonomic.hr_target
        h.hr = hrt if hrt > 1.0 else 1.0
        h.ff = fill_factor(h.hr, cp)
        h.fmap = map_form(h.hr, cp)
        if _f_active(h, 0.0) > 0.0:
            qt, st = root_decreasing(h, False, 0.5 * cv.q0, 0.0, 30.0 * cv.q0, 1e-8)
            if st != -1:
                cv.rosc_map_est = h.m0 + h.mq * qt + h.mr * h.rap
        h.hr = hr_s
        h.ff = ff_s
        h.fmap = fm_s
    if not pumping:
        rap, st = root_decreasing(h, True, cv.cvp, -40.0, 200.0, 1e-10)
        q = h.qcpr
    cv.pumping = pumping
    rap = h.rap
    mapv = m0 + mq * q + mr * rap
    if mapv < 0.0:
        # Arteries collapse rather than hold a negative transmural pressure: once the
        # stressed volume is gone there is nothing left to generate pressure against
        # atmosphere. Without this floor an exsanguinated casualty reports a negative
        # blood pressure and drives reversed flow through the back-substitution.
        mapv = 0.0
    psvc = s1c + s1q * q + s1r * rap
    pia = s2c + s2q * q + s2r * rap
    pitv = s3c + s3q * q + s3r * rap
    # ---- back-substitution: pressures, volumes, flows -------------------------------------
    pr = cv.p
    pr[ao] = mapv
    pr[sv_] = psvc
    pr[ia] = pia
    pr[it] = pitv
    pr[pa_i] = h.ppa
    pr[pv_i] = h.ppv
    pr[ci.heart] = rap
    vsum = 0.0
    for k in (ao, sv_, ia, it):
        vn = v0[k] + ce[k] * (pr[k] - ext[k])
        vol[k] = vn
        vsum += vn
    flows = cv.flows
    leak_total = 0.0
    for i in range(nreg):
        j = 3 * i
        pc = psvc if ci.drain[i] == sv_ else pia
        pa_ = co_a[j] * mapv + co_a[j + 1] * pc + co_a[j + 2]
        pb = co_b[j] * mapv + co_b[j + 1] * pc + co_b[j + 2]
        pvv = co_v[j] * mapv + co_v[j + 1] * pc + co_v[j + 2]
        bi = ci.bed[i]
        vi = ci.ven[i]
        pr[bi] = pb
        pr[vi] = pvv
        cv.art_p[i] = pa_
        cv.bed_p[i] = pb
        cv.ven_p[i] = pvv
        flows[i] = g1s[i] * (mapv - pa_)
        if wfon[i]:
            cv.q_out[i] = gds[i] * (pvv - wfs[i])
        else:
            cv.q_out[i] = gds[i] * (pvv - pc)
        vb = v0[bi] + ce[bi] * (pb - ext[bi])
        vv = v0[vi] + ce[vi] * (pvv - ext[vi])
        vol[bi] = vb
        vol[vi] = vv
        vsum += vb + vv
        leak_total += (lk.site_g[i] * pa_ - lk.site_l[i] + lk.bed_g[i] * pb - lk.bed_l[i]
                       + lk.ven_g[i] * pvv - lk.ven_l[i])
    leak_total += (lk.ao_gm * mapv - lk.ao_l + lk.svc_g * psvc - lk.svc_l
                   + lk.ia_g * pia - lk.ia_l + lk.it_g * pitv - lk.it_l + h.lalg)
    vol[pa_i] = h.vpa
    vol[pv_i] = h.vpv
    vsum += h.vpa + h.vpv
    vol[ci.heart] = total_old - dt * leak_total - vsum
    cv.v_heart_model = h.vheart
    # ---- outputs -------------------------------------------------------------------------
    cv.q = q
    cv.co = q * 0.06
    cv.map = mapv
    cv.cvp = rap
    cv.lap = h.lap
    cv.ppa = h.ppa
    cv.ppv = h.ppv
    cv.esv_l = h.esv_l
    cv.esv_r = h.esv_r
    cv.edv_l = h.edv_l
    cv.edv_r = h.edv_r
    if pumping:
        sv = h.sv
        cv.sv = sv
        pp = sv / cv.c_pp
    else:
        sv = 0.0
        cv.sv = 0.0
        pp = 0.0
        if cv.cpr_active and cv.cpr_quality > 0.0:
            pp = cp["cpr"]["pp_mmhg"] * cv.cpr_quality
    fm = map_form(cv.hr, cp)
    cv.pulse_pressure = pp
    cv.sbp = mapv + (1.0 - fm) * pp
    cv.dbp = mapv - fm * pp
    if cv.dbp < 0.0:
        cv.dbp = 0.0
    if cv.sbp < 0.0:
        cv.sbp = 0.0
    cv.coronary_pp = cv.dbp - cv.lap
    cv.svr = (mapv - rap) / q if q > 1e-6 else 0.0
    cv.shock_index = cv.hr / cv.sbp if cv.sbp > 1.0 else 9.99
    # mean systemic filling pressure (stressed volume over compliance, systemic only)
    sv_num = 0.0
    sv_den = 0.0
    for k in range(ncomp):
        if k == ci.heart or k == pa_i or k == pv_i:
            continue
        sv_num += vol[k] - v0[k]
        sv_den += c_base[k]
    cv.pmsf = sv_num / sv_den if sv_den > 0.0 else 0.0
    cv.leak_rate = leak_total
    return h.phs


def update_autoregulation(p, w, dt: float) -> None:
    """Brain, coronary and renal autoregulation (first-order, exponential relaxation)."""
    data = w.data
    ci = data.circ
    cp = data.t("circulation/cardio")
    ar = cp["autoreg"]
    cv = p.cv
    tau = cp["auto_tau_s"]
    a = 1.0 - math.exp(-dt / tau)
    for name in ("brain", "coronary", "renal"):
        i = ci.region_index.get(name, -1)
        if i < 0:
            continue
        ra0 = cv.ra0[i]
        rrest = cv.rv[i] + cv.rd[i]
        q0 = cv.q0 * ci.flow_frac[i]
        lo = ar[name]["lo"]
        hi = ar[name]["hi"]
        # perfusion pressure against the region's own outflow pressure, as calibrated
        pdown = cv.p[ci.drain[i]]
        if name == "brain":
            if p.neuro.icp > pdown:
                pdown = p.neuro.icp
            perf = cv.map - pdown
            co2 = math.exp(ar["brain"]["co2_slope"] * (p.resp.paco2 - 40.0))
            target_q = q0 * co2 * p.neuro.cbf_demand
            lo = (p.traits.autoreg_lower_mmhg - 10.0) / (cv.map0 - 10.0)
            if lo < 0.3:
                lo = 0.3
        elif name == "coronary":
            perf = cv.map - pdown
            rpp0 = cv.hr0 * (cv.map0 + 0.67 * cv.pp0)
            rpp = cv.hr * cv.sbp
            dem = rpp / rpp0 if rpp0 > 0.0 else 1.0
            if dem < 0.3:
                dem = 0.3
            target_q = q0 * dem
        else:
            perf = cv.map - pdown
            target_q = q0
        if perf < 1.0:
            perf = 1.0
        rtot = perf / target_q if target_q > 0.0 else 1e9
        desired = (rtot - rrest) / ra0
        if desired < lo:
            desired = lo
        if desired > hi:
            desired = hi
        if name == "brain":
            imp = p.neuro.autoreg_impair
            co2f = 1.0 / co2
            desired = desired * (1.0 - imp) + co2f * imp
        cv.auto[i] += (desired - cv.auto[i]) * a


def total_volume(p) -> float:
    s = 0.0
    for v in p.cv.vol:
        s += v
    return s
