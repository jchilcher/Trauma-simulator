"""Commands: the only way state changes from outside the core."""
from __future__ import annotations

from dataclasses import dataclass, field

COMMAND_TYPES = (
    "spawn", "despawn", "focus", "injure", "treat", "give_drug", "assess", "set_env",
    "set_pose", "move_patient", "time", "snapshot", "restore", "explain", "set_config",
    "remove_device", "pin",
)

# Commands that change simulation state (logged for replay).
STATEFUL = ("spawn", "despawn", "focus", "injure", "treat", "give_drug", "assess", "set_env",
            "set_pose", "move_patient", "set_config", "remove_device", "pin")

OK = 0
ERR_UNKNOWN_PATIENT = 1
ERR_BAD_PARAMS = 2
ERR_PRECONDITION = 3
ERR_UNKNOWN_TYPE = 4
ERR_DEAD = 5

STATUS_TEXT = {0: "ok", 1: "unknown patient", 2: "bad parameters", 3: "precondition failed",
               4: "unknown command type", 5: "patient is dead"}


@dataclass(slots=True)
class Command:
    t: float = -1.0
    type: str = ""
    patient_id: int = -1
    params: dict = field(default_factory=dict)
    seq: int = 0


@dataclass(slots=True)
class CommandResult:
    status: int = 0
    message: str = ""
    data: dict = field(default_factory=dict)


def command_to_dict(c: Command) -> dict:
    return {"t": c.t, "type": c.type, "patient_id": c.patient_id, "params": c.params}


def command_from_dict(d: dict) -> Command:
    return Command(float(d.get("t", -1.0)), str(d.get("type", "")),
                   int(d.get("patient_id", -1)), dict(d.get("params", {})))
