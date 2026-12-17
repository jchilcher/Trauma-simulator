# Web app (iteration 1, milestone M7)

A touch-first, offline-capable PWA that runs the full Python engine in the browser under Pyodide.
No build step for the app itself: plain ES modules and an import map. The only generated artifact
is the Python package zip.

## Architecture

```
web/
  index.html            layout shell + import map + PWA hooks
  css/app.css           phone-first styles; landscape = 3D left / panels right
  js/
    config.js           pins (Pyodide version/path, protocol version, loop rates, speed chips)
    bus.js              typed client over the worker
    worker.js           module Web Worker: loads Pyodide, unpacks the zip, runs the sim loop
    app.js              main thread: routes protocol messages to panels, owns focus/tab state
    monitor.js          vitals numerics + scrolling multi-trace waveform canvas
    panels.js           Roster, Log, Inspector, Trends, Environment
    tools.js            Injure / Treat / Give drug / Assess / Handle (menus from catalog())
    timebar.js          pause, speed chips, run-until, effective-speed indicator, sim clock
  py/traumasim.zip      built by tools/build_web.py (traumasim/ + data/ + schemas/)
  vendor/pyodide/       vendored Pyodide 0.27.8 runtime (see below)
  vendor/three/         reserved for the M8 3D scene (import-map slot; unused in M7)
  assets/               icons + 3D asset-slot manifest (M8)
  manifest.webmanifest  PWA manifest
  sw.js                 service worker: precache shell + zip + Pyodide for offline use
```

The Python side is driven through one facade, `traumasim/io/web.py` (`Session`), which keeps all
loop/physiology logic in Python so the browser only paces wall-clock time and relays input. The
message contract is documented in `docs/protocol.md`.

Pyodide is **vendored locally** rather than loaded from a CDN (the build/test environment has no
CDN access, and local hosting is what makes the PWA work offline). The core imports only the
standard library (`math, dataclasses, enum, typing, json, hashlib`), so no `micropip`/`numpy`
download is needed and boot is fast.

## Build the Python package

```
python tools/build_web.py
```

Writes `web/py/traumasim.zip` deterministically (sorted entries, fixed timestamps). Re-run it
whenever `traumasim/`, `data/` or `schemas/` change, and bump `CACHE` in `web/sw.js` so cached
clients pick up the new zip.

## Serve it

From the repo root:

```
python tools/serve.py          # serves web/ on http://localhost:8000
```

Then open `http://localhost:8000/`. On a phone without a PC, run the same command in Termux and
open `http://localhost:8000` on-device. Any static host (e.g. GitHub Pages) works too.

Use `tools/serve.py` rather than a bare `python -m http.server`: the built-in server mislabels
`.mjs` (and, on Windows, sometimes `.js`) with a non-JavaScript MIME type, so the browser refuses
to load the ES modules and the app hangs at "unpacking simulation". `tools/serve.py` forces the
correct types (`text/javascript`, `application/wasm`, …). Any server that sets those types works.

## Smoke test (spec 16.5)

Automated (Node + Playwright + Chromium present):

```
node tests/web/smoke.cjs
```

It starts an internal static server, loads the app headless, waits for the Pyodide worker to report
`ready`, confirms the data-driven catalog populated, spawns a patient, applies a gunshot wound,
confirms focused frames flow and the sim clock advances after resuming, and fails on any console or
page error. Prints a one-line `PASS:`/`FAIL:` summary and exits non-zero on failure.

### Manual checklist (fallback when Node/Chromium are unavailable)

Load the app on a phone (Android Chrome) and a desktop browser and verify:

1. The boot overlay appears, then clears to the app within a few seconds (Pyodide loaded, zip
   unpacked, `Session` created).
2. Tools → Spawn adds a patient; a card appears in Roster with triage colour and vitals.
3. Tapping a Roster card focuses the patient; the monitor shows numerics and a live ECG trace.
4. Time bar: pressing a speed chip starts the clock; it advances and the effective-speed indicator
   tracks it; pause stops it.
5. Tools → Injure (gsw, a region) produces events in the Log and changing vitals; bleeding and
   wounds show in Inspector.
6. Tools → Treat (e.g. tourniquet) and Give drug (e.g. TXA) apply and are logged.
7. Tools → Assess (each exam) writes findings to the Log.
8. Log: tapping a line with a causal variable shows its explanation chain.
9. Trends: selecting a variable draws its recent history for the focused patient.
10. Environment: changing air temperature and applying is reflected over time (e.g. cooling).
11. Rotate to landscape: the view moves to a 3D-left / panels-right layout.
12. Reload with the network disabled after one online load: the app still starts (service worker
    served the shell, zip and Pyodide from cache).

The 3D scene is a placeholder in M7 (full body, x-ray, shaders, wounds and animation are M8); the
center view shows a body silhouette and a note directing the user to the Tools panel.
