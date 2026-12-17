"""World: the root of simulation state. State = f(seed, config, command log)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import ClassVar

from traumasim.core import serialize
from traumasim.core.clock import Clock
from traumasim.core.commands import (Command, CommandResult, COMMAND_TYPES, STATEFUL, OK,
                                     ERR_UNKNOWN_TYPE, ERR_UNKNOWN_PATIENT, command_to_dict)
from traumasim.core.config import Config
from traumasim.core.data import Data
from traumasim.core.environment import Environment
from traumasim.core.events import EventLog
from traumasim.core.history import HistoryStore, SnapshotStore
from traumasim.core.patient import Patient
from traumasim.core.rng import Rng
from traumasim.core import scheduler

SNAPSHOT_VERSION = 1


@dataclass(slots=True)
class World:
    TRANSIENT: ClassVar[tuple] = ("data", "history", "snapshots", "patients")
    seed: int = 0
    clock: Clock = field(default_factory=Clock)
    rng_root: Rng = field(default_factory=Rng)
    environment: Environment = field(default_factory=Environment)
    patients: dict[int, Patient] = field(default_factory=dict)
    order: list[int] = field(default_factory=list)
    focus_ids: list[int] = field(default_factory=list)
    command_log: list[Command] = field(default_factory=list)
    pending: list[Command] = field(default_factory=list)
    event_log: EventLog = field(default_factory=EventLog)
    history: HistoryStore = field(default_factory=HistoryStore)
    snapshots: SnapshotStore = field(default_factory=SnapshotStore)
    config: Config = field(default_factory=Config)
    data: Data = field(default_factory=Data)
    next_patient_id: int = 1
    cmd_seq: int = 0
    next_history_tick: int = 0
    next_snapshot_tick: int = 0
    touched_t: dict[int, float] = field(default_factory=dict)
    steps: int = 0

    # ----------------------------------------------------------------- API
    @staticmethod
    def create(seed: int, config: Config, data: Data) -> "World":
        w = World()
        w.seed = seed
        w.config = config
        w.data = data
        w.clock = Clock(0, config.master_dt, 1.0, False, 1.0)
        w.rng_root = Rng.from_seed(seed)
        w.next_snapshot_tick = 0
        return w

    @property
    def t(self) -> float:
        return self.clock.tick * self.clock.master_dt

    @property
    def speed(self) -> float:
        return self.clock.speed

    def submit(self, cmd: Command) -> CommandResult:
        if cmd.type not in COMMAND_TYPES:
            return CommandResult(ERR_UNKNOWN_TYPE, "unknown command type: " + cmd.type)
        if cmd.t < self.t:
            cmd.t = self.t
        if cmd.type in ("injure", "treat", "give_drug", "assess", "set_pose", "move_patient",
                        "despawn", "remove_device"):
            if cmd.patient_id not in self.patients and not self._pending_spawn(cmd.patient_id):
                return CommandResult(ERR_UNKNOWN_PATIENT, "no patient %d" % cmd.patient_id)
        self.cmd_seq += 1
        cmd.seq = self.cmd_seq
        # insertion keeps pending sorted by (t, seq)
        i = len(self.pending)
        while i > 0 and self.pending[i - 1].t > cmd.t:
            i -= 1
        self.pending.insert(i, cmd)
        return CommandResult(OK, "queued", {"seq": cmd.seq, "t": cmd.t})

    def _pending_spawn(self, pid: int) -> bool:
        for c in self.pending:
            if c.type == "spawn" and int(c.params.get("id", -1)) == pid:
                return True
        return False

    def advance(self, dt: float) -> None:
        target = self.clock.tick + self.clock.ticks_for(dt)
        scheduler.run_until_tick(self, target)

    def apply_due(self) -> list:
        """Apply queued commands whose time has arrived, without advancing the clock.

        A command submitted for the current time (the interactive case) is otherwise not
        applied until the clock next moves; this lets a front end apply it at once so a
        follow-up command sees its effect. Stepping (run_until_tick) is unchanged.

        Returns one (seq, status, messages) entry per command applied, so an interactive
        caller can report what actually happened instead of only that the command was
        queued. A command that fails its preconditions is otherwise indistinguishable
        from one that worked.
        """
        from traumasim.core.apply import apply_command
        tnow = self.t
        applied = False
        out: list[tuple[int, int, list[str]]] = []
        while self.pending and self.pending[0].t <= tnow + 1e-9:
            c = self.pending.pop(0)
            e0 = self.event_log.seq
            st = apply_command(self, c)
            out.append((c.seq, st, [e.text for e in self.event_log.since(e0)]))
            applied = True
        if applied:
            scheduler.update_tiers(self, self.clock.tick)
        return out

    def frame(self, patient_id: int, detail: str) -> dict:
        from traumasim.signs.present import present
        p = self.patients.get(patient_id)
        if p is None:
            return {}
        return present(p, self, detail)

    # --------------------------------------------------------- persistence
    def to_plain(self) -> dict:
        d = serialize.to_plain(self)
        d["snapshot_version"] = SNAPSHOT_VERSION
        pats = []
        for pid in self.order:
            pats.append(patient_to_plain(self.patients[pid]))
        d["patients"] = pats
        return d

    def snapshot(self) -> str:
        return json.dumps(self.to_plain(), sort_keys=True, separators=(",", ":"))

    @staticmethod
    def restore(blob: str, data: Data) -> "World":
        d = json.loads(blob)
        w = World()
        serialize.fill(w, d)
        w.data = data
        w.patients = {}
        for pd in d["patients"]:
            p = patient_from_plain(pd, data)
            w.patients[p.id] = p
        return w

    def state_hash(self) -> str:
        return hashlib.sha256(self.snapshot().encode("utf-8")).hexdigest()

    def log_command(self, cmd: Command) -> None:
        if cmd.type in STATEFUL or (cmd.type == "time" and "speed" in cmd.params):
            self.command_log.append(cmd)

    def replay_log(self) -> list[dict]:
        return [command_to_dict(c) for c in self.command_log]


def patient_to_plain(p: Patient) -> dict:
    d = serialize.to_plain(p)
    touched = {}
    for sid in p.body.structures:
        s = p.body.structures[sid]
        if s.touched:
            touched[sid] = serialize.to_plain(s)
    d["body"] = {"touched": touched}
    return d


def patient_from_plain(d: dict, data: Data) -> Patient:
    from traumasim.anatomy.graph import build_body
    p = Patient()
    body_d = d.get("body", {})
    dd = dict(d)
    dd.pop("body", None)
    serialize.fill(p, dd)
    p.body = build_body(data, p.demographics.height_m)
    touched = body_d.get("touched", {})
    for sid in touched:
        s = p.body.structures.get(sid)
        if s is not None:
            serialize.fill(s, touched[sid])
            if s.touched:
                p.body.touched_ids.append(sid)
    return p
