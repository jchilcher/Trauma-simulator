// Build-wide pins and constants (spec 17.1). One version of Pyodide, vendored locally so the
// app works offline after first load and in a container with no CDN access. Bump PROTOCOL_VERSION
// only together with docs/protocol.md and traumasim/io/web.py:PROTOCOL_VERSION.

export const PYODIDE_VERSION = "0.27.8"; // Python 3.12.7
export const PYODIDE_URL = new URL("../vendor/pyodide/", import.meta.url).href;
export const PKG_ZIP_URL = new URL("../py/traumasim.zip", import.meta.url).href;

export const PROTOCOL_VERSION = 1;

// Monitor waveforms.
export const WAVE_FS = 250.0;        // sample rate (Hz) of synthesized monitor traces
export const WAVE_WINDOW_S = 4.0;    // seconds of trace held on screen per channel
export const WAVE_MAX_CHUNK_S = 0.2; // cap on sim-seconds of samples generated per worker tick

// Loop pacing (worker wall-clock cadence).
export const LOOP_HZ = 30;           // worker loop target (frames up to this rate)
export const ROSTER_HZ = 2;          // roster mini-frame cadence
export const PERF_HZ = 1;            // perf report cadence

// Time controls (spec 17.3). Effective speed chips.
export const SPEED_CHIPS = [0.25, 1, 2, 5, 10, 30, 60];
export const DEFAULT_SEED = 1;

// Above this effective speed the live waveform is not drawn (it is not meaningful faster than
// a few times real time); the monitor shows a "fast" banner instead.
export const WAVE_MAX_SPEED = 2.0;
