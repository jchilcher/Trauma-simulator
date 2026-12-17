# Data format

Every physiological constant, threshold, drug parameter and body definition lives in `data/` as
JSON — never hard-coded in the engine. This keeps the physics inspectable and editable without
touching code, and it is what the future Reforger port loads verbatim. Non-obvious constants are
cited in [`data/SOURCES.md`](../data/SOURCES.md).

## Where tables live and how they are named

Files are grouped by subsystem:

```
data/
  anatomy/        structures.json  hull.json  aim_points.json
  circulation/    cardio.json  blood.json  compartments.json  autonomic.json  coag.json ...
  physiology/     intracranial.json  metabolism.json  cord.json  eyes.json  seizure.json ...
  injury/         projectiles.json  bleeding.json  blast.json  blunt.json  burns.json ...
  interventions/  kit.json
  drugs/          pkpd.json  direct.json
  patients/       templates.json  baselines.json  clothing.json
  signs/          assess.json  speech_templates.json
  thresholds/     events.json  neuro.json
  SOURCES.md
```

The loader (`traumasim/io/datastore.py`) reads every `data/<sub>/<name>.json` and registers it
under the key **`"<sub>/<name>"`**. Code reads a table with `w.data.t("<sub>/<name>")`, which
returns the parsed object (treated as immutable after load). For example:

```python
cp = w.data.t("circulation/cardio")        # -> dict from data/circulation/cardio.json
thr = w.data.t("thresholds/events")["events"]
```

The circulation index (compartment/region ordering, resistances, compliances) is pre-built once at
load into `w.data.circ` from the `circulation/*` tables, so the hot path uses list indices rather
than dict lookups.

## Validation

If a matching JSON Schema exists in `schemas/`, the loader validates the file against it at load
and refuses to start on a violation. The schema filename mirrors the table key with a dot:

- `data/<sub>/<name>.json` → `schemas/<sub>.<name>.schema.json`, or
- `schemas/<sub>.schema.json` as a fallback for a whole subsystem.

Tables without a schema are loaded as-is. Scenario files validate against
`schemas/scenario.schema.json` (see below).

## Adding or changing a constant

1. Edit the relevant `data/<sub>/<name>.json` (or add a new file — it is picked up automatically
   under key `<sub>/<name>`).
2. If the value is not self-evident, add a one-line citation to `data/SOURCES.md` under the
   subsystem's heading (source, and the chosen value or range).
3. If you added a file that should be schema-checked, add `schemas/<sub>.<name>.schema.json`.
4. Run the suite: `python -m pytest -q`. The reference scenarios in `scenarios/reference/` act as
   the physiological regression tests — a constant change that breaks plausibility shows up there.
5. If the change affects the web engine, rebuild the zip: `python tools/build_web.py`.

## Patient templates

`data/patients/templates.json` defines starting patients (sex, age, mass, fitness, traits).
Derived baselines (blood volume, resting HR, Hb, lung volumes, …) are computed at spawn from
`data/patients/baselines.json` using reference equations, so a template only states what varies.
`data/patients/clothing.json` holds insulation/wetness presets used by the thermal model.

## Scenarios

Scenario files (`scenarios/reference/*.json`, and your own) are data too. Each lists patients, an
optional environment and config, a timeline of commands, a `duration_s`, and **assertions** that
make the scenario a self-checking test (`python -m traumasim run scenario.json`). The schema is
`schemas/scenario.schema.json`; the assertion operators (`<`, `in`, `increasing`, `drift`, …) are
implemented in `traumasim/io/scenario.py`. R1–R20 are the validation suite; R20 is the 50-patient
mass-casualty stress scenario.

## Anatomy data

`data/anatomy/structures.json` lists every body structure (bones, vessels, nerves, organs, brain
regions, eyes) with its region, side and capsule shape; `hull.json` gives the body segments and
rig joints; `aim_points.json` names surface targets for injury commands and for the 3D picker.
These feed both the injury/anatomy math (L1) and the 3D scene geometry exposed by `Session.geometry()`.
