# Architecture

TraumaSim is a deterministic trauma-physiology engine with a thin presentation layer and two front
ends (a terminal REPL and a web PWA). This document describes how the pieces fit together, the
layering that keeps the engine portable, the multi-rate scheduler, and the determinism contract.

## Layers

The code is organised into strict layers. Dependencies point downward only; a lower layer never
imports a higher one.

| Layer | Package | Responsibility | May use |
|-------|---------|----------------|---------|
| **L0** | `data/`, `schemas/` | Every physiological constant and body definition as JSON, validated against JSON Schema. No code. | — |
| **L1** | `traumasim/core`, `traumasim/physio`, `traumasim/injury`, `traumasim/anatomy`, `traumasim/interventions`, `traumasim/pharm` | The simulation: world state, scheduler, RNG, and all physiology/injury/intervention/pharmacology math. | `math`, `dataclasses`, `enum`, `typing`; `json`/`hashlib` only at the edges |
| **L2** | `traumasim/signs` | Turns raw state into what an observer perceives: vitals, waveforms, motor/breathing/eye channels, triage, captions. Read-only over state. | same as L1 |
| **L3** | `traumasim/io` | I/O and glue: REPL, scenario runner, batch, bench, the data loader, and the web facade (`web.py`). | anything in the stdlib |
| **L4** | `web/js/worker.js` + Pyodide | Runs L1–L3 in a Web Worker; paces wall-clock time; marshals the protocol. | browser APIs |
| **L5** | `web/js/*` (main thread), Three.js | UI: monitor, panels, time bar, and the 3D scene. Renders frames and sends commands. | browser APIs |

**L1 and L2 are the portable core.** They obey the portability rules in `SPEC.md` §4 so they can
be mechanically translated to Enforce Script for the future Arma Reforger port (see
[`reforger_port_notes.md`](reforger_port_notes.md)): no exceptions for control flow (status codes
instead), `@dataclass(slots=True)`, `IntEnum` enums, dicts keyed only by `int`/`str`, no
generators/closures/lambdas/recursion in hot paths, and no `numpy` or `random`.

## The world and the step order

A `World` (`traumasim/core/world.py`) holds the clock, the RNG root, the command queue, the event
log, the trend history and snapshot stores, and the patients. Each `Patient` carries all of its
physiological sub-state (`cv`, `blood`, `resp`, `neuro`, `thermal`, `pharm`, …).

Every patient is advanced by `traumasim/physio/step.py::step_patient` in the fixed order of
`SPEC.md` §6.3:

1. Commands applied (by the scheduler, before the step)
2. Injury progression and device effects
3. Fluids and blood composition
4. Circulation (quasi-steady network; bleeding solved inside it)
5. Respiration and gas exchange
6. Metabolism, acid–base, cardiac rhythm
7. Intracranial pressure, brain regions, cord/nerves, seizures, eyes
8. Autonomic integration
9. Thermal and skin appearance
10. Coagulation
11. Pharmacokinetics / pharmacodynamics
12. Pain
13. Ischemia accounting (inside metabolism)
14. Event detection

## Tiers and the multi-rate scheduler

Not every patient needs the same fidelity. `traumasim/core/scheduler.py` places each patient in a
tier and steps them at the matching rate:

| Tier | Who | Circulation | Respiration | Rate |
|------|-----|-------------|-------------|------|
| **T0 Focus** | up to `max_focus` focused patients | pulsatile, beat-resolved | breath-resolved | every master tick (0.01 s) |
| **T1 Near** | focused beyond T0, pinned, or recently touched | quasi-steady | breath-resolved | fast group 10 Hz, rest 1 Hz |
| **T2 Background** | everyone else (the Reforger reference model) | quasi-steady, stable to dt ≈ 5 s | breath-averaged | 2 Hz; thermal 0.2 Hz |

Promotion/demotion is hysteretic. Focusing a patient promotes it to T0; a patient drops back to T2
30 s after it was last touched. **T2 updates are staggered** across master ticks (`patient i`
updates when `tick mod k == i mod k`) so a crowd of background patients does not all step on the
same frame — this keeps frame cost smooth at scale. Speed management auto-lowers T2's rate and, at
high speed, demotes T0 to keep real-time-equivalent throughput.

## Determinism

Determinism is the first design priority. Given a seed and an ordered list of commands with their
times, the engine reproduces the same state bit-for-bit, checked by a SHA-256 `state_hash` over the
canonical JSON snapshot.

- **RNG:** xoshiro128\*\* seeded via splitmix32 (`traumasim/core/rng.py`). Per-patient streams are
  derived deterministically. No use of Python's `random`, no `numpy`.
- **No wall-clock, no threads, no globals** in L1/L2. Wall-clock time lives only in the front ends
  (the worker paces the loop; the engine just advances by `dt`).
- **Canonical serialization** (`traumasim/core/serialize.py`): `to_plain` emits sorted-key JSON.
  Transient, non-physical state (`data`, `history`, `snapshots`) is excluded from the hash; the
  command log, event log and scheduler cursors are included.

This is what makes the reference scenarios (`scenarios/reference/`) a reliable test suite and what
makes **rewind** correct: a snapshot plus the serialized command/pending queues fully determines a
past state, so restoring it and re-advancing reproduces the timeline exactly.

## Rewind (spec 17.6)

The world records a 1 Hz trend history (`HistoryStore`, 6 h ring) and periodic full-world snapshots
(`SnapshotStore`). To rewind to time *t*, `web.py::rewind` restores the nearest snapshot at or
before *t*, replays any commands submitted *after* that snapshot (deduplicated by sequence number
against the commands the snapshot already captured in its pending queue), and advances forward to
*t*. Because the snapshot is self-contained and the replay is deterministic, the reconstructed
state is bit-identical to the original forward run.

## Front ends

Both front ends drive the **same** engine; neither contains physiology.

- **Terminal** (`traumasim/io/repl.py`, `cli.py`): an interactive game plus `run`/`batch`/`bench`.
- **Web** (`web/`): the main thread sends command messages to the worker; the worker runs the
  Pyodide engine through the single `Session` facade in `web.py` and posts back frames, events,
  waveforms, history and geometry. The protocol is versioned and documented in
  [`protocol.md`](protocol.md); the scene is documented in [`web.md`](web.md).

The facade is the one boundary between JS and Python, which is what lets iteration 2 swap the
worker for a native CPython WebSocket backend behind the same protocol without touching the UI.
