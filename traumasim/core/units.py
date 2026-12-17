"""Unit conversions and true mathematical/physical constants only."""
from __future__ import annotations

MMHG_PER_KPA = 7.50062
KPA_PER_MMHG = 1.0 / MMHG_PER_KPA
ML_S_TO_L_MIN = 0.06
L_MIN_TO_ML_S = 1.0 / 0.06
G = 9.80665
R_GAS = 8.314462618
KELVIN = 273.15
PATM_SEA_MMHG = 760.0
WATER_VAPOR_37_MMHG = 47.0
SECONDS_PER_MIN = 60.0
SECONDS_PER_HOUR = 3600.0


def c_to_f(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


def f_to_c(f: float) -> float:
    return (f - 32.0) * 5.0 / 9.0


def barometric_mmhg(altitude_m: float) -> float:
    """International standard atmosphere barometric pressure (mmHg)."""
    return PATM_SEA_MMHG * (1.0 - 2.25577e-5 * altitude_m) ** 5.25588


def clamp(x: float, lo: float, hi: float) -> float:
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def fmt_clock(t: float) -> str:
    s = int(t)
    return "%02d:%02d:%02d" % (s // 3600, (s // 60) % 60, s % 60)
