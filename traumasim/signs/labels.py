"""Enum-to-text labels for the presentation frame (spec 14). Pure lookups."""
from __future__ import annotations

from traumasim.core.enums import (
    RHYTHM_NAMES, CONSCIOUSNESS_NAMES, LIMB_RESPONSE_NAMES,
)

AVPU_NAMES = ["A", "V", "P", "U"]
POSE_NAMES = ["supine", "prone", "recovery", "sitting", "standing"]
RESP_PATTERN_NAMES = [
    "normal", "tachypneic", "shallow", "kussmaul", "cheyne-stokes", "central-neurogenic",
    "apneustic", "cluster", "ataxic", "agonal", "cold-shock", "apnea",
]
SEIZURE_NAMES = ["none", "aura", "tonic", "clonic", "postictal"]
SKIN_COLOR_NAMES = ["pink", "pale", "ashen", "cyanotic", "mottled", "flushed"]
SKIN_TEMP_NAMES = ["warm", "cool", "cold"]
SKIN_MOISTURE_NAMES = ["dry", "moist", "diaphoretic"]
STATUS_NAMES = ["alive", "arrested", "dead"]


def _idx(names: list, i: int, default: str = "") -> str:
    if 0 <= i < len(names):
        return names[i]
    return default


def rhythm(i: int) -> str:
    return _idx(RHYTHM_NAMES, int(i), "unknown")


def consciousness(i: int) -> str:
    return _idx(CONSCIOUSNESS_NAMES, int(i), "unknown")


def avpu(i: int) -> str:
    return _idx(AVPU_NAMES, int(i), "?")


def pose(i: int) -> str:
    return _idx(POSE_NAMES, int(i), "supine")


def resp_pattern(i: int) -> str:
    return _idx(RESP_PATTERN_NAMES, int(i), "normal")


def seizure(i: int) -> str:
    return _idx(SEIZURE_NAMES, int(i), "none")


def limb_response(i: int) -> str:
    return LIMB_RESPONSE_NAMES.get(int(i), "none")


def skin_color(i: int) -> str:
    return _idx(SKIN_COLOR_NAMES, int(i), "pink")


def skin_temp(i: int) -> str:
    return _idx(SKIN_TEMP_NAMES, int(i), "warm")


def skin_moisture(i: int) -> str:
    return _idx(SKIN_MOISTURE_NAMES, int(i), "dry")


def status(i: int) -> str:
    return _idx(STATUS_NAMES, int(i), "alive")
