# Reforger port notes

Notes for the future (iteration 3) port of the reduced-detail **T2** model, interventions and a
signs subset to **Enforce Script** for an Arma Reforger mod. This is written now, during iteration
1, so the portability rules in `SPEC.md` §4 are honoured while the code is fresh. **Nothing here is
to be built in iteration 1**; it records the Python constructs used, their Enforce Script
equivalents, and the risks found.

## What ports

Only the portable core and a thin slice of presentation:

- **L1 core/physio** — the T2 reference model (`SPEC.md` §6, §8.3): quasi-steady circulation,
  blood/fluids, hemorrhage, coagulation, breath-averaged respiration and gas exchange, metabolism,
  rhythm, the neuro/autonomic/thermal subsystems, and the injury generators.
- **L1 interventions / pharm** — the intervention engine and PK/PD.
- **L2 signs** — a compact `PresentationFrame` subset (vitals, triage, motor/breathing/eye
  channels) to drive character animation and UI where the engine allows.

T0 (pulsatile) and T1 are **not** ported; Reforger runs the T2 rate everywhere. The same JSON in
`data/` is loaded verbatim, and the same scenarios in `scenarios/reference/` are the parity
harness.

## Python → Enforce Script mapping

| Python construct (as used here) | Enforce Script equivalent | Notes |
|---|---|---|
| `@dataclass(slots=True)` with typed fields | `class` with declared typed members | Every state class already declares typed fields; no dynamic attributes, no `__getattr__`, no metaclasses/descriptors to translate. |
| `IntEnum` (`traumasim/core/enums.py`) | `enum`/`int` constants | All enums are `IntEnum`, so they are plain ints at runtime. |
| `dict[str, X]` / `dict[int, X]` | `map<string,X>` / `map<int,X>` | Dicts are keyed only by `str` or `int` — no tuple/object keys. |
| `list[float]` and index loops | `array<float>` with `for` loops | Hot paths use plain `for i in range(n)` over lists; translate to indexed `for`. |
| `math.exp/log/sqrt/...` | engine math library | Only standard functions are used. |
| `json` load (loaders only) | engine JSON/config reader | JSON is read only at L3/load; the ported math never parses JSON in the step. |
| status-code returns (`OK`, `ERR_*`) | status-code returns | No exceptions are used for control flow in L1 (see below), so there is nothing to rewrite as try/catch. |
| xoshiro128\*\* on masked 32-bit ints (`rng.py`) | same algorithm on uint32 | Designed for a 32-bit port; see precision note. |

## Confirmed portability properties (audited this milestone)

- **No exceptions for control flow in L1/L2.** Inputs are validated at L3 (`web.py`, `scenario.py`,
  `repl.py`); the core returns status codes (`traumasim/core/commands.py`).
- **No generators, closures, lambdas or recursion in L1/L2.** Audited: zero `yield`, zero `lambda`
  expressions (the only "lambda" occurrences are in comments/docstrings), and the step path is
  plain loops. The explainer deliberately uses a hand-written selection sort "no lambdas in L1".
- **All tunables are in JSON data.** Code holds equations; the only literals are true mathematical
  constants and unit conversions. New constants go in `data/` with a citation in `data/SOURCES.md`.
- **Independent RNG streams** per patient and per purpose (injury, physiology noise, presentation),
  all derived deterministically from the world seed via splitmix32 → xoshiro128\*\*.

## Risks and things to watch at port time

1. **Float precision (the main risk).** Python floats are 64-bit; Enforce Script floats are likely
   32-bit. The circulation and intracranial solvers are written to integrate *deltas* rather than
   subtract large near-equal pressures, which is the formulation most sensitive to float32. Still,
   cross-runtime parity must be **tolerance-based**, not bit-exact — the reference scenarios assert
   ranges, which is the right granularity for this. Re-check the Guyton/Starling cardiac solve and
   the Marmarou ICP exponential first; they carry the largest dynamic range.
2. **Integer width for the RNG.** The RNG masks to 32 bits explicitly, so it maps directly to
   `uint32`. Verify Enforce Script's shift/rotate semantics on unsigned 32-bit words reproduce the
   Python masked-int results (there is a known-vector test in the Python suite to port).
3. **Map iteration order.** The Python code never relies on dict iteration order for physics
   (patients are iterated via the explicit `order` list; compartments/regions via the pre-built
   `circ` index lists). Keep using the ordered lists in the port, not map iteration.
4. **Hit-zone mapping.** Reforger reports character hit zones and damage events; map these to the
   engine's injury commands (entry point, direction, projectile key) and body-graph regions in
   `data/anatomy`. The `aim_points.json` surface targets are the natural mapping anchor.
5. **Animation channels.** The signs layer already separates *what is true* (state) from *what is
   shown* (the `PresentationFrame` motor/breathing/eye channels). Drive Reforger animation
   variables from those channels; replicate only the compact subset the engine can accept.
6. **Scheduler.** Reforger does not need the multi-rate tier machinery — run the T2 step at a fixed
   rate with the existing staggering idea (`entity i` steps when `tick mod k == i mod k`) to spread
   cost across frames.

## Parity harness (iteration 3)

Run the same scenario JSON in Python and in Workbench and compare the sampled series within
tolerances. R1 (rest), R2 (graded hemorrhage), R5 (tension pneumothorax) and R13 (opioid/naloxone)
are good first parity targets because they exercise circulation, hemorrhage, respiration and PK/PD
respectively with well-characterised trajectories.
