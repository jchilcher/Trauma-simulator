"""Waveform synthesis (spec 14.3): ECG, arterial pressure, pleth and capnogram.

Each generator is a pure function of patient state plus a phase accumulator the consumer
keeps between chunks (the signs layer holds no state and draws no RNG). ECG uses a sum-of-
Gaussians PQRST morphology after McSharry et al. 2003, parameterised by rhythm, heart rate,
hyperkalaemia (peaked T, widened QRS) and hypothermia (Osborn J wave). Arterial and pleth
come from HR, SBP/DBP and perfusion with respiratory variation; the capnogram from EtCO2 and
RR. Samples are plain floats (the worker packs them into Float32 chunks). 125 Hz, focused
patients only. No I/O, no wall clock, no globals (spec 0).
"""
from __future__ import annotations

import math

from traumasim.core.enums import Rhythm

TWO_PI = 2.0 * math.pi

# McSharry PQRST: (centre angle rad, amplitude mV, width rad)
_PQRST = (
    (-1.222, 0.12, 0.25),   # P
    (-0.262, -0.18, 0.10),  # Q
    (0.000, 1.20, 0.10),    # R
    (0.262, -0.30, 0.10),   # S
    (1.745, 0.30, 0.40),    # T
)


def _wrap(a: float) -> float:
    while a > math.pi:
        a -= TWO_PI
    while a < -math.pi:
        a += TWO_PI
    return a


def _hr_hz(p) -> float:
    hr = p.cv.hr
    if hr < 1.0:
        hr = 1.0
    return hr / 60.0


def _pqrst_value(theta: float, k: float, temp_c: float) -> float:
    # hyperkalaemia peaks and widens the T wave and widens the QRS; hypothermia adds a J wave
    hyperk = 0.0
    if k > 5.5:
        hyperk = min(1.0, (k - 5.5) / 3.0)
    qrs_wide = 1.0 + 0.8 * hyperk
    v = 0.0
    for j, (ang, amp, wid) in enumerate(_PQRST):
        a = amp
        b = wid
        if j in (1, 2, 3):          # Q, R, S widen with hyperkalaemia
            b *= qrs_wide
        if j == 4:                  # T peaks and widens
            a *= 1.0 + 1.6 * hyperk
            b *= 1.0 + 0.3 * hyperk
        d = _wrap(theta - ang)
        v += a * math.exp(-(d * d) / (2.0 * b * b))
    if temp_c < 32.0:
        jmag = min(0.35, (32.0 - temp_c) * 0.04)
        d = _wrap(theta - 0.52)     # Osborn J wave just after the R/S
        v += jmag * math.exp(-(d * d) / (2.0 * 0.08 * 0.08))
    return v


def ecg_chunk(p, w, n: int, fs: float, phase: float) -> tuple[list, float]:
    """n samples of ECG (mV) at fs Hz; returns (samples, next cardiac phase 0..1)."""
    cv = p.cv
    rh = int(cv.rhythm)
    k = p.blood.k
    temp = p.thermal.blood_c
    hz = _hr_hz(p)
    dph = hz / fs
    out = []
    ph = phase
    for i in range(n):
        ph += dph
        if ph >= 1.0:
            ph -= math.floor(ph)
        theta = _wrap(TWO_PI * ph)
        if rh == Rhythm.ASYSTOLE:
            s = 0.02 * math.sin(TWO_PI * 0.2 * (phase + i * dph))
        elif rh == Rhythm.VF:
            # deterministic chaos: incommensurate sines, no RNG
            tt = (phase + i * dph) * 6.0
            s = 0.5 * (math.sin(TWO_PI * 5.1 * tt) + 0.7 * math.sin(TWO_PI * 8.7 * tt + 1.3)
                       + 0.5 * math.sin(TWO_PI * 13.3 * tt + 2.1))
        elif rh in (Rhythm.VT_PULSE, Rhythm.VT_PULSELESS):
            # wide monomorphic sine-ish complexes, no P wave
            s = 1.1 * math.sin(TWO_PI * ph) - 0.3 * math.sin(2.0 * TWO_PI * ph)
        else:
            # sinus / AF / PEA share organised PQRST (AF drops the P wave)
            s = _pqrst_value(theta, k, temp)
            if rh == Rhythm.AF:
                dp = _wrap(theta - (-1.222))
                s -= 0.12 * math.exp(-(dp * dp) / (2.0 * 0.25 * 0.25))
        out.append(s)
    return out, ph


def _pulse_shape(ph: float) -> float:
    """Normalised arterial pressure shape over one cardiac cycle, 0..1."""
    if ph < 0.15:                      # systolic upstroke
        x = ph / 0.15
        return math.sin(0.5 * math.pi * x)
    if ph < 0.35:                      # early diastolic decay to the dicrotic notch
        x = (ph - 0.15) / 0.20
        return 1.0 - 0.45 * x
    if ph < 0.42:                      # dicrotic notch and bump
        x = (ph - 0.35) / 0.07
        return 0.55 + 0.12 * math.sin(math.pi * x)
    x = (ph - 0.42) / 0.58             # diastolic runoff
    return 0.55 * math.exp(-2.1 * x)


def _perfusing(rh: int) -> bool:
    return rh not in (Rhythm.VF, Rhythm.VT_PULSELESS, Rhythm.ASYSTOLE, Rhythm.PEA)


def art_chunk(p, w, n: int, fs: float, phase: float) -> tuple[list, float]:
    """n samples of arterial pressure (mmHg); returns (samples, next cardiac phase)."""
    cv = p.cv
    rh = int(cv.rhythm)
    sbp = cv.sbp
    dbp = cv.dbp
    hz = _hr_hz(p)
    dph = hz / fs
    rr_hz = p.resp.rr / 60.0 if p.resp.rr > 0.0 else 0.0
    out = []
    ph = phase
    if not _perfusing(rh):
        flat = cv.map if cv.map > 0.0 else cv.cvp
        for _ in range(n):
            out.append(flat)
        return out, ph
    for i in range(n):
        ph += dph
        if ph >= 1.0:
            ph -= math.floor(ph)
        resp = 1.0
        if rr_hz > 0.0:
            resp = 1.0 - 0.04 * math.sin(TWO_PI * rr_hz * (phase + i * dph))
        out.append((dbp + (sbp - dbp) * _pulse_shape(ph)) * resp)
    return out, ph


def pleth_chunk(p, w, n: int, fs: float, phase: float) -> tuple[list, float]:
    """n samples of photoplethysmograph (0..1); returns (samples, next cardiac phase)."""
    cv = p.cv
    rh = int(cv.rhythm)
    hz = _hr_hz(p)
    dph = hz / fs
    rr_hz = p.resp.rr / 60.0 if p.resp.rr > 0.0 else 0.0
    perf = p.resp.spo2_quality
    out = []
    ph = phase
    if not _perfusing(rh) or perf <= 0.01:
        for _ in range(n):
            out.append(0.0)
        return out, ph
    for i in range(n):
        ph += dph
        if ph >= 1.0:
            ph -= math.floor(ph)
        resp = 0.08 * math.sin(TWO_PI * rr_hz * (phase + i * dph)) if rr_hz > 0.0 else 0.0
        v = perf * (0.08 + resp + 0.84 * _pulse_shape(ph))
        if v > 1.0:
            v = 1.0
        elif v < 0.0:
            v = 0.0
        out.append(v)
    return out, ph


def capno_chunk(p, w, n: int, fs: float, phase: float) -> tuple[list, float]:
    """n samples of capnogram (mmHg CO2); returns (samples, next respiratory phase)."""
    r = p.resp
    etco2 = r.etco2
    rr = r.bvm_rate if r.bvm_rate > 0.0 else r.rr
    out = []
    ph = phase
    if rr <= 0.0 or (r.ve if hasattr(r, "ve") else 1.0) <= 0.0:
        for _ in range(n):
            out.append(0.0)
        return out, ph
    hz = rr / 60.0
    dph = hz / fs
    for _ in range(n):
        ph += dph
        if ph >= 1.0:
            ph -= math.floor(ph)
        # phase: 0..0.35 inspiration/baseline (~0), 0.35 sharp expiratory upstroke,
        # 0.4..1.0 alveolar plateau rising slightly to EtCO2
        if ph < 0.35:
            v = 0.0
        elif ph < 0.42:
            v = etco2 * (ph - 0.35) / 0.07
        else:
            v = etco2 * (0.96 + 0.04 * (ph - 0.42) / 0.58)
        out.append(v)
    return out, ph
