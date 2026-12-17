"""Web-front-end facade (spec 17.2): the single Python boundary the Pyodide worker drives.

A ``Session`` wraps one :class:`~traumasim.core.world.World` and exposes JSON-in / JSON-out
methods plus raw ``float`` lists for waveforms. The worker (``web/js/worker.js``) turns the
control messages into the posted protocol and the waveform lists into transferable
``Float32Array`` chunks. Keeping the loop logic here (not in JS) preserves determinism: the
browser contributes only wall-clock pacing and user input.

This is L3 (I/O / presentation glue). It may use JSON and hold per-session display state
(event cursor, waveform phase); it adds no physiology. The protocol version is the contract
shared with iteration 2 (WebSocket) and iteration 3 — bump it only with ``docs/protocol.md``.
"""
from __future__ import annotations

import json

from traumasim.api import new_world, restore_world, cmd
from traumasim.core.commands import STATUS_TEXT
from traumasim.core.explain import chain as explain_chain
from traumasim.core.enums import Tier
from traumasim.io.datastore import load_data
from traumasim.io.scenario import resolve
from traumasim.signs import waveforms as wf

PROTOCOL_VERSION = 1

# scalar overrides a client may set on the Config at construction (whitelist; everything else
# is ignored so a page cannot reach arbitrary attributes)
_CONFIG_KEYS = (
    "t0_enabled", "explain", "history", "history_all", "max_focus", "default_focus",
    "snapshots", "snapshot_interval_s", "temp_unit", "headless",
)

_WAVE_FNS = {
    "ecg": wf.ecg_chunk,
    "art": wf.art_chunk,
    "pleth": wf.pleth_chunk,
    "capno": wf.capno_chunk,
}


class Session:
    def __init__(self, seed: int = 1, config_json: str = "") -> None:
        self._data = load_data()
        cfg = {}
        if config_json:
            raw = json.loads(config_json)
            for k in _CONFIG_KEYS:
                if k in raw:
                    cfg[k] = raw[k]
        self.world = new_world(seed, data=self._data, **cfg)
        self.seed = seed
        self._event_seq = 0
        self._phase: dict = {}

    # ------------------------------------------------------------------ meta
    def protocol_version(self) -> int:
        return PROTOCOL_VERSION

    def info(self) -> str:
        return json.dumps({
            "protocol_version": PROTOCOL_VERSION,
            "seed": self.seed,
            "master_dt": self.world.clock.master_dt,
            "t": self.world.t,
        })

    def geometry(self) -> str:
        """Static rest-pose geometry for the 3D scene (spec 17.4): the skin hull segments and the
        internal structures, as capsule shapes ``[x1,y1,z1,x2,y2,z2,r]`` in the rig frame. Same for
        every reference-rig patient, so the UI fetches it once and instances per patient."""
        t = self._data.tables
        hull = t["anatomy/hull"]
        segs = []
        for h in hull["segments"]:
            segs.append({
                "id": h["id"], "rig": h.get("rig", h["id"]), "shapes": h["shapes"],
                "thermal": h.get("thermal", 0),
            })
        structs = []
        for s in t["anatomy/structures"]["structures"]:
            structs.append({
                "id": s["id"], "kind": s["kind"], "region": s["region"], "side": s.get("side", "mid"),
                "group": s.get("group", ""), "shapes": s["shapes"],
            })
        aim = []
        for name, pt in t["anatomy/aim_points"]["points"].items():
            aim.append({"name": name, "origin": pt["origin"], "dir": pt.get("dir", [0, 0, -1])})
        return json.dumps({
            "frame": hull.get("meta", {}).get("frame", ""),
            "reference_height_m": hull.get("meta", {}).get("reference_height_m", 1.75),
            "hull": segs,
            "structures": structs,
            "aim_points": aim,
        })

    def catalog(self) -> str:
        """Menu contents for the UI tools, taken from the loaded data so they never drift."""
        t = self._data.tables
        drugs = sorted(set(t["drugs/pkpd"]["drugs"]) | set(t["drugs/direct"]["drugs"]))
        iv = t["interventions/kit"]["interventions"]
        interventions = list(iv) if isinstance(iv, dict) else [x.get("id") for x in iv]
        return json.dumps({
            "templates": list(t["patients/templates"]["templates"]),
            "drugs": drugs,
            "interventions": interventions,
            "projectiles": list(t["injury/projectiles"]["projectiles"]),
            "blades": list(t["injury/projectiles"]["blades"]),
            "regions": list(t["anatomy/aim_points"]["points"]),
            "mechanisms": ["gsw", "stab", "blast", "fall", "impact", "burn"],
            "assess_kinds": [
                "vitals", "pulses", "cap_refill", "gcs", "penlight",
                "breath_sounds", "palpation", "oculocephalic", "log_roll",
            ],
            "routes": ["iv", "io", "im", "ivp"],
        })

    # --------------------------------------------------------------- commands
    def submit(self, cmd_json: str) -> str:
        """Submit one UI command (spec 15.1 JSON) and apply any that are due now."""
        c = json.loads(cmd_json)
        command = cmd(
            str(c.get("type", "")),
            int(c.get("patient_id", -1)),
            float(c.get("t", -1.0)),
            dict(c.get("params") or {}),
        )
        r = self.world.submit(command)
        if r.status != 0:
            return json.dumps({"status": r.status, "message": r.message, "data": r.data})
        # Report what the command actually did, not merely that it was accepted into the
        # queue: a treatment whose preconditions are unmet, or an injury aimed at a name
        # that is not a region, would otherwise come back indistinguishable from success.
        data = dict(r.data or {})
        status, message = r.status, r.message
        for seq, st, msgs in self.world.apply_due():
            if seq != command.seq:
                continue
            status = st
            data["messages"] = msgs
            message = STATUS_TEXT.get(st, "error %d" % st) if st != 0 else (
                msgs[0] if msgs else "done")
        return json.dumps({"status": status, "message": message, "data": data})

    # ------------------------------------------------------------------- time
    def advance(self, dt: float) -> None:
        self.world.advance(float(dt))

    def set_speed(self, x: float) -> None:
        self.world.clock.speed = float(x)

    def set_paused(self, flag: bool) -> None:
        self.world.clock.paused = bool(flag)

    def clock(self) -> str:
        c = self.world.clock
        return json.dumps({
            "t": self.world.t,
            "speed": c.speed,
            "paused": c.paused,
            "effective_speed": c.effective_speed,
        })

    def run_until(self, pid: int, var: str, op: str, value: float, max_s: float = 21600.0) -> str:
        """Advance in 1 s sim steps until ``var op value`` holds for ``pid`` or ``max_s`` elapses.

        Determinism is identical to the REPL ``run until`` command; the worker calls this instead
        of looping in JS so the stepping granularity is fixed in one place.
        """
        p = self.world.patients.get(int(pid))
        if p is None:
            return json.dumps({"reached": False, "reason": "no_patient", "t": self.world.t})
        t_cap = self.world.t + float(max_s)
        reached = False
        while self.world.t < t_cap:
            self.world.advance(1.0)
            if _cmp(resolve(self.world, p, var), op, float(value)):
                reached = True
                break
        return json.dumps({
            "reached": reached, "t": self.world.t, "var": var,
            "value": resolve(self.world, p, var),
        })

    # ----------------------------------------------------------------- frames
    def roster(self) -> str:
        out = []
        for pid in self.world.order:
            out.append(self.world.frame(pid, "mini"))
        return json.dumps(out)

    def frame(self, pid: int, detail: str = "full") -> str:
        return json.dumps(self.world.frame(int(pid), detail))

    # ----------------------------------------------------------------- events
    def events(self) -> str:
        evs = self.world.event_log.since(self._event_seq)
        out = []
        for e in evs:
            self._event_seq = e.seq
            out.append({
                "seq": e.seq, "t": e.t, "patient_id": e.patient_id, "kind": e.kind,
                "severity": e.severity, "text": e.text, "var": e.var, "new": e.new,
                "chain": list(e.chain), "refs": list(e.refs),
            })
        return json.dumps(out)

    def explain(self, pid: int, var: str, depth: int = 4) -> str:
        p = self.world.patients.get(int(pid))
        if p is None:
            return json.dumps({"var": var, "chain": []})
        ch = explain_chain(p.explain, var, int(depth))
        if not ch or (len(ch) == 1 and ch[0] == var):
            return json.dumps({"var": var, "chain": []})
        return json.dumps({"var": var, "chain": ch})

    # -------------------------------------------------------------- waveforms
    def waves(self, pid: int, n: int, fs: float) -> dict:
        """Synthesize ``n`` samples at ``fs`` Hz of each monitor trace for ``pid``.

        Returns a plain dict of ``kind -> list[float]``. Phase is tracked per (patient, kind)
        so successive chunks join seamlessly; a patient change resets its own phases lazily.
        The arterial trace is emitted only when the patient is pulsatile (tier T0) or carries an
        arterial-line device flag, matching the monitor rule (spec 17.6).
        """
        pid = int(pid)
        n = int(n)
        fs = float(fs)
        p = self.world.patients.get(pid)
        if p is None:
            return {}
        kinds = ["ecg", "pleth", "capno"]
        if p.tier == Tier.T0 or ("art_line" in p.flags):
            kinds.insert(1, "art")
        out: dict = {}
        for kind in kinds:
            key = (pid, kind)
            phase = self._phase.get(key, 0.0)
            samples, nxt = _WAVE_FNS[kind](p, self.world, n, fs, phase)
            self._phase[key] = nxt
            out[kind] = samples
        return out

    # -------------------------------------------------------------- history
    def history(self, pid: int, var: str, t_from: float, t_to: float) -> str:
        """1 Hz trend history for one variable (spec 17.6): restored snapshot-independent series
        the Trends panel charts and scrubs. Returns {t0, dt, values}."""
        t0, vals = self.world.history.get(int(pid), var, float(t_from), float(t_to))
        return json.dumps({"t0": t0, "dt": 1.0, "values": vals})

    def snapshot_times(self) -> str:
        return json.dumps(list(self.world.snapshots.times))

    def rewind(self, t_target: float) -> str:
        """Rewind to ``t_target`` (spec 17.6): restore the nearest snapshot at or before it, re-apply
        the stateful commands logged after that snapshot, and re-simulate forward to the target.
        Deterministic: the restore is exact (RNG, command log and event log are all serialized) and
        the same commands are replayed at the same times, so the reconstructed state matches."""
        t_target = float(t_target)
        snaps = self.world.snapshots
        idx = snaps.nearest_before(t_target)
        if idx < 0:
            return json.dumps({"ok": False, "reason": "no_snapshot", "t": self.world.t})
        ts = snaps.times[idx]
        blob = snaps.blobs[idx]
        hist, snapstore = self.world.history, self.world.snapshots
        neww = restore_world(blob, data=self._data)
        # The snapshot is self-contained: it serializes both the command_log (already-applied
        # commands) and the pending queue (commands submitted before ts but scheduled for later).
        # So restoring and advancing re-fires those pending commands at their times by itself. What
        # the snapshot cannot hold is a command SUBMITTED after ts — an interactive edit made later
        # in the original timeline. Those we replay from the current command_log, skipping any whose
        # seq the snapshot already knows (else a command captured in pending would apply twice).
        known = set()
        for c in neww.command_log:
            known.add(c.seq)
        for c in neww.pending:
            known.add(c.seq)
        for c in self.world.command_log:
            if c.seq not in known and ts + 1e-9 < c.t <= t_target + 1e-9:
                neww.submit(cmd(c.type, c.patient_id, c.t, dict(c.params)))
        # carry the trend history and snapshot stores forward, truncated to the snapshot time so the
        # replay re-fills them identically up to the target
        hist.truncate_after(ts)
        snapstore.truncate_after(ts)
        neww.history = hist
        neww.snapshots = snapstore
        neww.advance(max(0.0, t_target - ts))
        self.world = neww
        self._event_seq = self.world.event_log.seq
        self._phase = {}
        return json.dumps({"ok": True, "t": self.world.t, "from_snapshot": ts})

    # ------------------------------------------------------------ persistence
    def snapshot(self) -> str:
        return self.world.snapshot()

    def restore(self, blob: str) -> None:
        self.world = restore_world(blob, data=self._data)
        self._event_seq = 0
        self._phase = {}

    def state_hash(self) -> str:
        return self.world.state_hash()


def _cmp(v: float, op: str, ref: float) -> bool:
    if op == "<":
        return v < ref
    if op == ">":
        return v > ref
    if op == "<=":
        return v <= ref
    if op == ">=":
        return v >= ref
    if op == "==":
        return v == ref
    if op == "!=":
        return v != ref
    return False
