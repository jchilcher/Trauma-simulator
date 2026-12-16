# TraumaSim

A trauma physiology sandbox: injure simulated patients, watch them respond, and try
interventions. It runs as a text game in a terminal and as a touch-first 3D web app that works
offline on a phone.

> **TraumaSim is an entertainment/education sandbox, not a clinical training device.** Its drug
> and dose data, intervention outcomes and physiology are simplified simulation parameters and
> must never be used as medical guidance or for real patient care.

## Play in the browser (phone or desktop)

The web app is plain ES modules with a vendored, pinned Pyodide and Three.js — **no build step to
run it**. It only needs a static file server (ES modules and the Web Worker will not load from a
`file://` URL). The one generated artifact is the Python package zip, which is committed, so a
fresh checkout serves as-is.

```
# from the repo root
python tools/serve.py           # serves web/ on http://localhost:8000
# then open http://localhost:8000
```

> Use `tools/serve.py`, not a bare `python -m http.server`: the built-in server mislabels `.mjs`
> (and, on Windows, sometimes `.js`) with a non-JavaScript MIME type, and browsers then refuse to
> load the ES modules — the app hangs at "unpacking simulation". `tools/serve.py` forces the right
> types. To reach it from a phone on the same Wi-Fi, use `http://<this-computer-LAN-IP>:8000`.

First load fetches the Python runtime and unpacks the engine (a few seconds; a progress bar
shows it). After that the PWA caches the shell, the engine zip and the runtime, so it **works
fully offline** and can be installed to the home screen (Add to Home Screen / Install app).

### On a phone with no PC

Install [Termux](https://termux.dev), then:

```
pkg install python
git clone <this repo> && cd Trauma-simulator
python tools/serve.py
```

Open `http://localhost:8000` in the phone's browser. Or host `web/` on any static host (for
example GitHub Pages) and open the URL — no server process needed.

### Using it

Portrait layout: a compact monitor strip on top (HR, BP, SpO₂, RR, EtCO₂, temp, GCS, rhythm) with
a scrolling waveform, the 3D body in the middle (orbit, pinch-zoom, double-tap a region to focus),
and a bottom sheet with tabs: **Tools** (injure / treat / give drug / assess), **Inspector**,
**Log**, **Trends**, **Roster**, **Environment**. Landscape puts the 3D view on the left and the
panels on the right. The time bar pauses, sets speed, and runs-until a condition. **Trends** charts
each patient's 1 Hz history and lets you scrub back and **rewind the whole world** to any time
(snapshot markers show where rewinds land). Tapping a **Log** line with a ◎ marker highlights the
referenced body region in the 3D scene and switches on x-ray.

If you change any Python under `traumasim/` or `data/`, rebuild the engine zip:

```
python tools/build_web.py        # writes web/py/traumasim.zip (deterministic)
```

## Play in a terminal

Python 3.11+ with no third-party packages (PyYAML is optional, only for YAML scenarios).

```
python -m traumasim repl [--seed N] [--scenario file]   # interactive text game
python -m traumasim run scenarios/reference/R3_femoral_gsw_tourniquet.json --report out.md --csv out.csv
python -m traumasim batch scenario.json --runs 20 --vary-seed --out batch.csv
python -m traumasim bench                                # µs per patient-step by tier and subsystem
python -m pytest -q                                      # test suite
```

In the REPL, `watch <var>` streams a variable and `explain <var>` prints the causal chain that is
driving it right now.

## Layout

```
traumasim/core    world, clock, scheduler, RNG (xoshiro128**), commands, events, serialization
traumasim/physio  circulation, blood, fluids, hemorrhage, coagulation, respiration, gas exchange,
                  metabolism, rhythm, neuro (intracranial/cord/seizure/eyes), autonomic, thermal,
                  pain, MSK, skin, burns — no I/O, no wall-clock, no globals
traumasim/signs   presentation layer: vitals, waveforms, motor/breathing/eye channels, triage
traumasim/injury  penetrating / blast / blunt / burns / environment generators on a capsule body
traumasim/anatomy body graph, spatial index, capsule geometry
traumasim/interventions, traumasim/pharm   treatment devices and the PK/PD engine
traumasim/io      REPL, scenario runner, batch, bench, data loader, and the web facade (web.py)
data/             every physiological constant as JSON, with citations in data/SOURCES.md
schemas/          JSON Schemas for data tables and scenarios
scenarios/reference/   validation scenarios R1–R20 with assertions (the physics test suite)
web/              the PWA (see docs/web.md)
tools/            build_web.py and other helpers
docs/             architecture.md, protocol.md, data_format.md, reforger_port_notes.md, web.md
```

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — the layered design (L0–L5), tiers, determinism.
- [`docs/web.md`](docs/web.md) — the web app's structure, boot sequence and offline model.
- [`docs/protocol.md`](docs/protocol.md) — the worker ⇄ UI message protocol (`protocol_version`).
- [`docs/data_format.md`](docs/data_format.md) — how `data/` is organised and how to add constants.
- [`docs/reforger_port_notes.md`](docs/reforger_port_notes.md) — notes for the future Enforce
  Script (Arma Reforger) port of the T2 reference model.
- `PROGRESS.md` — milestone status and performance numbers. `DECISIONS.md` — design choices.
- `SPEC.md` — the full specification this implementation follows.

## Determinism

Same seed and same ordered commands always produce the same state, bit-for-bit (verified by the
state hash in the test suite). The RNG is xoshiro128\*\* seeded via splitmix32; the core uses no
wall-clock time, no threads and no global mutable state. This is what makes rewind, replay and the
reference scenarios reliable.
