"""T0 pulsatile circulation overlay (spec 6.2, 8.4).

Runs only while a patient is in tier T0 (focused, pulsatile). The quasi-steady network
(circulation.step) has already advanced the canonical compartment volumes this master tick
and produced the cycle-mean operating point: MAP, stroke volume, cardiac output, central
venous pressure, systemic resistance and arterial compliance. This overlay adds the
beat-resolved layer on top of that mean and never writes the canonical volumes, so
promotion and demotion conserve blood volume exactly and keep MAP continuous.

Two coupled oscillators advance at the T0 CV sub-step rate (master_dt / t0_cv_substeps):

  * a breath oscillator produces the instantaneous intrathoracic pressure p_it over the
    respiratory cycle (most negative at end-inspiration), its cycle mean equal to the
    breath-averaged pleural pressure already computed by resp.py;

  * a two-element (windkessel) aorta integrates aortic pressure from a time-varying
    ejection. Each beat ejects a stroke volume that is modulated about the canonical mean
    by the respiratory phase: filling falls at end-inspiration and recovers in expiration.
    Pericardial constraint (tamponade) and raised intrathoracic pressure (tension
    pneumothorax) amplify that swing, which is the mechanism of pulsus paradoxus. The
    modulation is zero-mean over a breath, so the cycle-averaged stroke volume equals the
    canonical mean and the aortic pressure averages to MAP.

The overlay publishes beat-resolved systolic/diastolic pressure (cv.sbp, cv.dbp),
instantaneous aortic pressure (cv.t0.p_ao) and the respiratory systolic swing
(cv.t0.paradox_mmhg, cv.resp_var). No I/O, no wall-clock, no globals.
"""
from __future__ import annotations

import math

from traumasim.core.enums import Rhythm

PUMP = (Rhythm.SINUS, Rhythm.AF, Rhythm.VT_PULSE)
_TWO = 2.0


def _breath_dev(phase: float, swing: float, fi: float) -> tuple[float, float]:
    """Instantaneous pleural-pressure deviation and its normalized (-1..+1) form.

    Triangular breath: the pressure falls linearly from the cycle mean to -swing at end
    of inspiration (phase fi), then rises back over expiration. The triangle's mean over
    the breath is -swing/2 for any fi, so the zero-mean deviation used to drive filling is
    s(phase) + swing/2, which is +swing/2 at breath start and -swing/2 at end-inspiration.
    """
    if fi < 0.05:
        fi = 0.05
    if fi > 0.95:
        fi = 0.95
    if phase < fi:
        s = -swing * (phase / fi)
    else:
        s = -swing * (1.0 - (phase - fi) / (1.0 - fi))
    dev = s + 0.5 * swing
    norm = dev / (0.5 * swing) if swing > 1e-6 else 0.0
    return dev, norm


def init_pulsatile(p, w) -> None:
    """Seed the pulsatile sub-state from the canonical mean when a patient enters T0."""
    cv = p.cv
    t0 = cv.t0
    t0.active = True
    hr = cv.hr if cv.hr > 1.0 else 1.0
    t0.beat_period = 60.0 / hr
    t0.t_in_beat = 0.0
    t0.beat_phase = 0.0
    t0.resp_phase = 0.0
    t0.p_ao = cv.map
    t0.pit_inst = p.resp.p_it
    t0.sv_beat = cv.sv
    t0.last_sbp = cv.sbp
    t0.last_dbp = cv.dbp
    t0.last_map = cv.map
    t0.last_sv = cv.sv
    t0.last_co = cv.co
    t0.last_cvp = cv.cvp
    t0.beat_max = cv.sbp
    t0.beat_min = cv.dbp
    t0.beats = 0
    t0.sbp_insp_min = 1e9
    t0.sbp_exp_max = -1e9
    t0.paradox_mmhg = 0.0
    t0.paradox_win_t = 0.0
    t0.acc_t = 0.0
    t0.acc_pao = 0.0
    t0.acc_co = 0.0


def fold_back(p, w) -> None:
    """Leave T0: drop beat resolution. Canonical volumes and MAP are untouched."""
    cv = p.cv
    cv.t0.active = False
    cv.resp_var = 0.0


def step(p, w, dt_master: float) -> None:
    """Advance the beat-resolved overlay across one master tick (several CV sub-steps)."""
    cv = p.cv
    t0 = cv.t0
    data = w.data
    cp = data.t("circulation/cardio")
    tc = cp["t0"]
    nsub = w.config.t0_cv_substeps
    if nsub < 1:
        nsub = 1
    dt = dt_master / nsub

    # Chest compressions are the pump when the heart is not: the beat-resolved overlay runs
    # at the compression rate with the compression flow, so a casualty receiving CPR reads a
    # real compression pressure. Without this the overlay saw no inflow at all and published
    # 0/0 while the slow tier reported a MAP in the twenties -- an impossible pair, and no
    # feedback at all on whether compressions were working.
    cpr = (not (cv.pumping and cv.rhythm in PUMP)) and cv.cpr_active and cv.cpr_quality > 0.0 \
        and cv.cpr_rate > 1.0
    hr = cv.cpr_rate if cpr else (cv.hr if cv.hr > 1.0 else 1.0)
    period = 60.0 / hr
    t0.beat_period = period
    sysf = cp["systole_s_at_rr1"] * math.sqrt(period)
    ts = tc["ejection_frac_of_beat_max"] * period
    if sysf < ts:
        ts = sysf
    if ts < 0.05:
        ts = 0.05

    svr = cv.svr
    if svr < 1e-4:
        svr = 1e-4
    c_ao = cv.c_pp
    if c_ao < 0.05:
        c_ao = 0.05
    p_ven = cv.cvp
    sv_mean = cv.sv
    pumping = cv.pumping and (cv.rhythm in PUMP) and sv_mean > 0.0
    if cpr:
        # volume moved per compression, from the compression flow the slow tier solved
        sv_mean = cv.q * 60.0 / hr
        if sv_mean < 0.0:
            sv_mean = 0.0
    fm = cp["map_form_factor"] + cp["map_form_hr_slope"] * (hr - 60.0)
    if fm < 0.3:
        fm = 0.3
    if fm > 0.5:
        fm = 0.5

    # respiratory swing amplitude and the stroke-volume modulation it drives
    rr = p.resp.rr if p.resp.rr > 0.5 else 0.5
    resp_period = 60.0 / rr
    pit_mean = p.resp.p_it
    swing = tc["pit_swing_base_mmhg"] * (1.0 + tc["pit_swing_effort_gain"] * (p.resp.work - 1.0))
    if swing < tc["pit_swing_base_mmhg"]:
        swing = tc["pit_swing_base_mmhg"]
    if swing > tc["pit_swing_max_mmhg"]:
        swing = tc["pit_swing_max_mmhg"]
    peri_frac = cv.p_peri / tc["peri_ref_mmhg"]
    if peri_frac < 0.0:
        peri_frac = 0.0
    if peri_frac > 1.0:
        peri_frac = 1.0
    tens = (pit_mean + 4.0) / tc["tension_ref_mmhg"]
    if tens < 0.0:
        tens = 0.0
    if tens > 1.0:
        tens = 1.0
    sv_amp = tc["sv_amp_base_ml"] + tc["sv_amp_peri_ml"] * peri_frac + tc["sv_amp_tension_ml"] * tens
    pcomp = 0.0
    if cpr:
        sv_amp = 0.0     # compressions do not vary with the breath
        # The thoracic pump: a compression pressurises the whole chest and that pressure is
        # transmitted to the arterial line, which is why a measured CPR waveform runs about
        # 70/30 on a mean in the forties while each compression only moves ~14 mL. Without
        # it the overlay reported the volume effect alone -- a 5 mmHg pulse pressure.
        pcomp = cp["cpr"]["pp_mmhg"] * cv.cpr_quality

    fi = tc["insp_frac"]
    fin = period
    pr = t0.resp_phase
    tb = t0.t_in_beat
    pao = t0.p_ao
    bmax = t0.beat_max
    bmin = t0.beat_min
    sv_beat = t0.sv_beat
    acc_pao = t0.acc_pao
    acc_t = t0.acc_t
    acc_co = t0.acc_co
    insp_min = t0.sbp_insp_min
    exp_max = t0.sbp_exp_max
    half = math.pi * 0.5

    for _ in range(nsub):
        # advance the breath; detect wrap to finalize the respiratory systolic swing
        pr += dt / resp_period
        wrapped = False
        while pr >= 1.0:
            pr -= 1.0
            wrapped = True
        dev, norm = _breath_dev(pr, swing, fi)
        t0.pit_inst = pit_mean + dev
        if wrapped:
            if exp_max > -1e8 and insp_min < 1e8 and exp_max >= insp_min:
                para = exp_max - insp_min
                sm = tc["paradox_smooth"]
                t0.paradox_mmhg += (para - t0.paradox_mmhg) * sm
            insp_min = 1e9
            exp_max = -1e9

        # advance the beat; at onset pick this beat's stroke volume from the breath phase
        tb += dt
        if tb >= period:
            tb -= period
            if tb >= period:
                tb = 0.0
            # close the beat just finished
            t0.last_sbp = bmax
            t0.last_dbp = bmin
            t0.beats += 1
            if bmax > exp_max:
                exp_max = bmax
            if bmax < insp_min:
                insp_min = bmax
            bmax = -1e9
            bmin = 1e9
            if pumping or cpr:
                sv_beat = sv_mean + sv_amp * norm
                if sv_beat < 0.0:
                    sv_beat = 0.0
            else:
                sv_beat = 0.0

        # windkessel: inflow from ejection (half-sine over ts), runoff to the venous side
        if (pumping or cpr) and tb < ts:
            qin = half * (sv_beat / ts) * math.sin(math.pi * tb / ts)
        else:
            qin = 0.0
        runoff = (pao - p_ven) / svr
        pao += (qin - runoff) / c_ao * dt
        if pao < p_ven:
            pao = p_ven
        pmeas = pao
        if pcomp > 0.0 and tb < ts:
            pmeas += pcomp * math.sin(math.pi * tb / ts)
        if pmeas > bmax:
            bmax = pmeas
        if pmeas < bmin:
            bmin = pmeas
        acc_pao += pao * dt
        acc_co += qin * dt
        acc_t += dt

    t0.resp_phase = pr
    t0.t_in_beat = tb
    t0.beat_phase = tb / period if period > 0.0 else 0.0
    t0.p_ao = pao
    t0.q_ao = 0.0
    t0.beat_max = bmax
    t0.beat_min = bmin
    t0.sv_beat = sv_beat
    t0.acc_pao = acc_pao
    t0.acc_co = acc_co
    t0.acc_t = acc_t
    t0.sbp_insp_min = insp_min
    t0.sbp_exp_max = exp_max

    # publish beat-resolved pressures; MAP/CO/CVP stay the canonical means. Arteries
    # collapse at zero transmural pressure rather than holding a vacuum, so an
    # exsanguinated casualty reads zero, never a negative pressure.
    if pumping or cpr:
        sbp_b = t0.last_sbp if t0.last_sbp > 0.0 else 0.0
        dbp_b = t0.last_dbp if t0.last_dbp > 0.0 else 0.0
    else:
        # Nothing is ejecting: the arterial pressure is simply the decaying windkessel, and
        # the last completed beat is stale. A beat only closes once per period, and in a
        # non-perfusing rhythm that period can be long or never elapse, so the monitor went
        # on showing the pre-arrest pressure for half a minute after the heart stopped.
        sbp_b = pao if pao > 0.0 else 0.0
        dbp_b = sbp_b
    cv.sbp = sbp_b
    cv.dbp = dbp_b
    cv.pulse_pressure = sbp_b - dbp_b
    cv.resp_var = t0.paradox_mmhg / cv.sbp if cv.sbp > 1.0 else 0.0
