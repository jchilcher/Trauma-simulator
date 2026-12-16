// Simulation worker (spec 17.2). Loads Pyodide from the vendored runtime, unpacks the Python
// package zip into the virtual filesystem, constructs a traumasim.io.web.Session, and runs the
// deterministic sim loop. All physiology stays in Python; this file only paces wall-clock time,
// relays UI commands, and marshals frames/waveforms/events onto the posted protocol.
//
// Protocol is documented in docs/protocol.md. Keep message shapes in sync with that file and
// with web/js/config.js:PROTOCOL_VERSION.

import { loadPyodide } from "../vendor/pyodide/pyodide.mjs";
import {
  PYODIDE_URL, PKG_ZIP_URL, PROTOCOL_VERSION,
  WAVE_FS, WAVE_MAX_CHUNK_S, LOOP_HZ, ROSTER_HZ, PERF_HZ, WAVE_MAX_SPEED,
} from "./config.js";

let pyodide = null;
let session = null; // PyProxy of the Python Session

const state = {
  booted: false,
  paused: true,
  speed: 1.0,
  focus: -1,
  detail: "full",
  loopTimer: 0,
  lastWall: 0,
  lastRoster: 0,
  lastPerf: 0,
  // perf accumulators
  steps: 0,
  simAccum: 0,
  buildAccumMs: 0,
};

const LOOP_MS = 1000 / LOOP_HZ;
const ROSTER_MS = 1000 / ROSTER_HZ;
const PERF_MS = 1000 / PERF_HZ;

function post(msg, transfer) {
  self.postMessage(msg, transfer || []);
}

function err(where, e) {
  post({ type: "error", where, message: String((e && e.stack) || e) });
}

// ---------------------------------------------------------------------------- boot
async function boot(seed, config) {
  try {
    pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
    const resp = await fetch(PKG_ZIP_URL);
    if (!resp.ok) throw new Error("fetch package zip: HTTP " + resp.status);
    const buf = new Uint8Array(await resp.arrayBuffer());
    pyodide.unpackArchive(buf, "zip"); // extracts traumasim/, data/, schemas/ into cwd (on sys.path)
    const cfgJson = JSON.stringify(config || {});
    const ns = pyodide.globals;
    pyodide.runPython(
      "from traumasim.io.web import Session as _TS_Session\n" +
      "_ts_session = _TS_Session(seed=" + (seed | 0) + ", config_json=" + pyJson(cfgJson) + ")\n"
    );
    session = ns.get("_ts_session");
    // start paused in BOTH the worker loop and the Python clock so the UI's initial state agrees
    // (otherwise the UI shows "running" and never sends the resume the worker loop waits for).
    session.set_paused(true);
    state.booted = true;
    state.lastWall = performance.now();
    const info = JSON.parse(session.info());
    if (info.protocol_version !== PROTOCOL_VERSION) {
      err("boot", "protocol mismatch: py=" + info.protocol_version + " js=" + PROTOCOL_VERSION);
    }
    post({ type: "ready", protocol_version: PROTOCOL_VERSION, info });
    startLoop();
  } catch (e) {
    err("boot", e);
  }
}

// embed a JS string as a Python string literal safely
function pyJson(s) {
  return JSON.stringify(s); // valid Python str literal too (double-quoted, escaped)
}

// ---------------------------------------------------------------------------- loop
function startLoop() {
  if (state.loopTimer) return;
  const tick = () => {
    try {
      step();
    } catch (e) {
      err("loop", e);
    }
    state.loopTimer = setTimeout(tick, LOOP_MS);
  };
  state.loopTimer = setTimeout(tick, LOOP_MS);
}

function step() {
  if (!session) return;
  const now = performance.now();
  let wallDt = (now - state.lastWall) / 1000;
  state.lastWall = now;
  if (wallDt < 0) wallDt = 0;
  if (wallDt > 1.0) wallDt = 1.0; // clamp after tab suspend

  const eff = state.paused ? 0 : state.speed;
  const simDt = wallDt * eff;
  if (simDt > 0) {
    const t0 = performance.now();
    session.advance(simDt);
    state.buildAccumMs += performance.now() - t0;
    state.steps += 1;
    state.simAccum += simDt;
  }

  flushEvents();
  emitClock();

  if (state.focus >= 0) {
    emitFrame();
    emitWaves(wallDt, eff);
  }

  if (now - state.lastRoster >= ROSTER_MS) {
    state.lastRoster = now;
    emitRoster();
  }
  if (now - state.lastPerf >= PERF_MS) {
    emitPerf(now);
  }
}

function flushEvents() {
  const s = session.events();
  const evs = JSON.parse(s);
  if (evs.length) post({ type: "events", events: evs });
}

function emitClock() {
  post({ type: "clock", clock: JSON.parse(session.clock()) });
}

function emitRoster() {
  post({ type: "roster", frames: JSON.parse(session.roster()) });
}

function emitFrame() {
  const f = JSON.parse(session.frame(state.focus, state.detail));
  if (f && f.patient_id !== undefined) post({ type: "frame", detail: state.detail, frame: f });
}

function emitWaves(wallDt, eff) {
  if (eff > WAVE_MAX_SPEED) {
    post({ type: "waveforms", patient_id: state.focus, fast: true, fs: WAVE_FS, kinds: {} });
    return;
  }
  const secs = Math.min(wallDt, WAVE_MAX_CHUNK_S);
  const n = Math.round(WAVE_FS * secs);
  if (n <= 0) return;
  const res = session.waves(state.focus, n, WAVE_FS);
  const obj = res.toJs({ dict_converter: Object.fromEntries });
  res.destroy();
  const kinds = {};
  const transfer = [];
  for (const k of Object.keys(obj)) {
    const arr = Float32Array.from(obj[k]);
    kinds[k] = arr;
    transfer.push(arr.buffer);
  }
  post({ type: "waveforms", patient_id: state.focus, fs: WAVE_FS, kinds }, transfer);
}

function emitPerf(now) {
  const dtWall = (now - state.lastPerf) / 1000;
  state.lastPerf = now;
  const simRate = dtWall > 0 ? state.simAccum / dtWall : 0;
  const msPerStep = state.steps > 0 ? state.buildAccumMs / state.steps : 0;
  post({
    type: "perf",
    perf: {
      sim_rate: simRate,          // sim-seconds advanced per wall-second
      steps: state.steps,
      ms_per_step: msPerStep,
      focus: state.focus,
    },
  });
  state.steps = 0;
  state.simAccum = 0;
  state.buildAccumMs = 0;
}

// ---------------------------------------------------------------------------- commands
function doCommand(cmd, id) {
  const res = JSON.parse(session.submit(JSON.stringify(cmd)));
  // apply_due may have produced events/state; surface them promptly
  flushEvents();
  if (state.focus >= 0) emitFrame();
  emitRoster();
  if (id !== undefined) post({ type: "command_result", id, result: res });
}

function doTime(m) {
  switch (m.action) {
    case "pause":
      state.paused = true;
      session.set_paused(true);
      break;
    case "resume":
      state.paused = false;
      session.set_paused(false);
      state.lastWall = performance.now();
      break;
    case "speed":
      state.speed = Number(m.value) || 1.0;
      session.set_speed(state.speed);
      break;
    case "step": {
      const dt = Number(m.value) || 1.0;
      session.advance(dt);
      flushEvents();
      emitClock();
      emitRoster();
      if (state.focus >= 0) { emitFrame(); }
      break;
    }
    case "run_until": {
      const pid = m.patient_id !== undefined ? m.patient_id : state.focus;
      const r = JSON.parse(session.run_until(pid, m.var, m.op, Number(m.value), Number(m.max_s) || 21600));
      state.paused = true;
      session.set_paused(true);
      flushEvents();
      emitClock();
      emitRoster();
      if (state.focus >= 0) emitFrame();
      post({ type: "run_result", result: r });
      break;
    }
    default:
      break;
  }
}

self.onmessage = (ev) => {
  const m = ev.data || {};
  try {
    switch (m.type) {
      case "init":
        boot(m.seed, m.config);
        break;
      case "command":
        doCommand(m.cmd, m.id);
        break;
      case "subscribe":
        state.focus = m.patient_id;
        state.detail = m.detail || "full";
        if (state.focus >= 0) { emitFrame(); emitWaves(WAVE_MAX_CHUNK_S, state.paused ? 0 : state.speed); }
        break;
      case "time":
        doTime(m);
        break;
      case "catalog":
        post({ type: "catalog", catalog: JSON.parse(session.catalog()) });
        break;
      case "geometry":
        post({ type: "geometry", geometry: JSON.parse(session.geometry()) });
        break;
      case "history":
        post({ type: "history", patient_id: m.patient_id, var: m.var,
               series: JSON.parse(session.history(m.patient_id, m.var, m.t_from || 0, m.t_to || 1e9)),
               snapshots: JSON.parse(session.snapshot_times()) });
        break;
      case "rewind": {
        const r = JSON.parse(session.rewind(Number(m.t)));
        state.paused = true; session.set_paused(true);
        flushEvents(); emitClock(); emitRoster();
        if (state.focus >= 0) emitFrame();
        post({ type: "rewound", result: r });
        break;
      }
      case "explain": {
        const r = JSON.parse(session.explain(m.patient_id, m.var, m.depth || 4));
        post({ type: "explain_result", patient_id: m.patient_id, result: r });
        break;
      }
      case "snapshot":
        post({ type: "snapshot_result", id: m.id, blob: session.snapshot() });
        break;
      case "restore":
        session.restore(m.blob);
        flushEvents();
        emitRoster();
        if (state.focus >= 0) emitFrame();
        post({ type: "restored" });
        break;
      case "hash":
        post({ type: "hash_result", id: m.id, hash: session.state_hash() });
        break;
      default:
        break;
    }
  } catch (e) {
    err("onmessage:" + m.type, e);
  }
};
