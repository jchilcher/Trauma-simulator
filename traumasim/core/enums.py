"""All enumerations used by the core (IntEnum for portability)."""
from __future__ import annotations

from enum import IntEnum


class Sex(IntEnum):
    MALE = 0
    FEMALE = 1


class Tier(IntEnum):
    T0 = 0
    T1 = 1
    T2 = 2


class Pose(IntEnum):
    SUPINE = 0
    PRONE = 1
    RECOVERY = 2
    SITTING = 3
    STANDING = 4


class LifeStatus(IntEnum):
    ALIVE = 0
    ARREST = 1
    DEAD = 2


class Rhythm(IntEnum):
    SINUS = 0
    AF = 1
    VT_PULSE = 2
    VT_PULSELESS = 3
    VF = 4
    PEA = 5
    ASYSTOLE = 6


RHYTHM_NAMES = ["sinus", "afib", "vt", "pulseless_vt", "vf", "pea", "asystole"]


class RespPattern(IntEnum):
    NORMAL = 0
    TACHYPNEIC = 1
    SHALLOW = 2
    KUSSMAUL = 3
    CHEYNE_STOKES = 4
    CNH = 5
    APNEUSTIC = 6
    CLUSTER = 7
    ATAXIC = 8
    AGONAL = 9
    COLD_SHOCK = 10
    APNEA = 11
    DIAPHRAGMATIC = 12


RESP_PATTERN_NAMES = [
    "normal", "tachypneic", "shallow", "kussmaul", "cheyne_stokes",
    "central_neurogenic_hyperventilation", "apneustic", "cluster", "ataxic",
    "agonal", "cold_shock_gasp", "apnea", "diaphragmatic",
]


class Consciousness(IntEnum):
    ALERT = 0
    CONFUSED = 1
    DROWSY = 2
    OBTUNDED = 3
    STUPOROUS = 4
    COMATOSE = 5


CONSCIOUSNESS_NAMES = ["alert", "confused", "drowsy", "obtunded", "stuporous", "comatose"]


class AVPU(IntEnum):
    A = 0
    V = 1
    P = 2
    U = 3


class LimbResponse(IntEnum):
    NONE = 1
    EXTENSION = 2
    ABNORMAL_FLEXION = 3
    WITHDRAWAL = 4
    LOCALIZES = 5
    OBEYS = 6


LIMB_RESPONSE_NAMES = {1: "none", 2: "extension", 3: "abnormal_flexion", 4: "withdrawal",
                       5: "localizes", 6: "obeys"}


class Limb(IntEnum):
    ARM_L = 0
    ARM_R = 1
    LEG_L = 2
    LEG_R = 3


LIMB_NAMES = ["arm_L", "arm_R", "leg_L", "leg_R"]


class SeizureState(IntEnum):
    NONE = 0
    FOCAL = 1
    TONIC = 2
    CLONIC = 3
    POSTICTAL = 4


SEIZURE_NAMES = ["none", "focal", "tonic", "clonic", "postictal"]


class Severity(IntEnum):
    INFO = 0
    NOTICE = 1
    WARNING = 2
    CRITICAL = 3


class Immersion(IntEnum):
    NONE = 0
    PARTIAL = 1
    FULL = 2


class Ground(IntEnum):
    DIRT = 0
    GRASS = 1
    CONCRETE = 2
    SNOW = 3
    WATER = 4


GROUND_NAMES = ["dirt", "grass", "concrete", "snow", "water"]


class Fracture(IntEnum):
    NONE = 0
    INCOMPLETE = 1
    SIMPLE = 2
    COMMINUTED = 3


class CordInjury(IntEnum):
    NONE = 0
    INCOMPLETE = 1
    COMPLETE = 2


class ActionStatus(IntEnum):
    IN_PROGRESS = 0
    ACTIVE = 1
    DONE = 2
    FAILED = 3
    REMOVED = 4
