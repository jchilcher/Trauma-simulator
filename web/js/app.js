// Main-thread entry (spec 17.3). Boots the sim worker, routes protocol messages to the panels,
// and owns UI-side state: the focused patient, tab selection, and recent trend history. No
// physiology lives here — it only renders frames and sends commands.

import { Bus } from "./bus.js";
import { DEFAULT_SEED } from "./config.js";
import { Monitor } from "./monitor.js";
import { Roster, Log, Inspector, Trends, Env } from "./panels.js";
import { Tools } from "./tools.js";
import { TimeBar } from "./timebar.js";
import { Scene3D } from "./scene3d.js";
import { Audio } from "./audio.js";

const bootEl = document.getElementById("boot");
const bootFill = document.getElementById("boot-fill");
const bootMsg = document.getElementById("boot-msg");
const appEl = document.getElementById("app");

function progress(pct, msg) { bootFill.style.width = pct + "%"; if (msg) bootMsg.textContent = msg; }
function bootError(msg) { bootMsg.textContent = msg; bootMsg.classList.add("err"); }

const state = { focus: -1, detail: "inspector", roster: [], geoReady: false };

const ctx = {
  send: (m, t) => bus.send(m, t),
  getFocus: () => state.focus,
  setFocus: (pid) => setFocus(pid),
  explain: (pid, v) => bus.send({ type: "explain", patient_id: pid, var: v }),
  requestHistory: (pid, v) => bus.send({ type: "history", patient_id: pid, var: v, t_from: 0, t_to: 1e9 }),
  rewind: (t) => { toast("Rewinding to " + fmtClock(t) + "…"); bus.send({ type: "rewind", t }); },
  linkRefs: (pid, refs) => {
    if (pid !== state.focus) setFocus(pid);
    const n = scene.built ? scene.highlight(refs) : 0;
    document.getElementById("xray-toggle").classList.toggle("is-on", scene.xray);
    toast(n ? ("Showing " + refs.join(", ")) : ("No body location for: " + refs.join(", ")));
  },
  toast,
};

// --- worker ---
const bus = new Bus(new URL("./worker.js", import.meta.url).href);

bus.on("error", (m) => { bootError("error (" + (m.where || "?") + "): " + m.message); console.error("[worker]", m); });

bus.on("ready", (m) => {
  progress(100, "ready");
  setTimeout(() => { bootEl.hidden = true; appEl.hidden = false; monitor.resize(); scene.resize(); }, 150);
  requestCatalog();
  bus.send({ type: "geometry" });
});

bus.on("clock", (m) => TimeBar.setClock(m.clock));
bus.on("roster", (m) => { state.roster = m.frames || []; Roster.update(state.roster); if (state.focus < 0 && state.roster.length) setFocus(state.roster[0].patient_id); });
bus.on("frame", (m) => {
  const f = m.frame; if (!f || f.patient_id !== state.focus) return;
  monitor.setVitals(f.vitals);
  Inspector.update(f);
  Trends.push(f.vitals, f.t);
  scene.setFrame(f);
  audio.update(f, performance.now());
});
bus.on("waveforms", (m) => { if (m.patient_id === state.focus) monitor.pushWaves(m); });
bus.on("events", (m) => Log.add(m.events || []));
bus.on("explain_result", (m) => {
  const r = m.result || {};
  if (r.chain && r.chain.length) toast(r.var + ": " + r.chain.join("  |  "), 6000);
  else toast("No explanation recorded for " + (r.var || "?"));
});
bus.on("run_result", (m) => { const r = m.result || {}; toast(r.reached ? ("Reached at " + fmtClock(r.t)) : ("Timeout — " + r.var + " = " + (r.value != null ? r.value.toFixed(1) : "?"))); });
bus.on("perf", (m) => { window.__perf = m.perf; updatePerf(m.perf); });
bus.on("catalog", (m) => { Tools.setCatalog(m.catalog); Tools.setFocus(state.focus); });
bus.on("geometry", (m) => {
  scene.build(m.geometry);
  state.geoReady = true;
  document.getElementById("scene-placeholder").hidden = state.focus >= 0;
});
bus.on("history", (m) => Trends.setServer(m));
bus.on("rewound", (m) => {
  const r = m.result || {};
  if (r.ok) {
    toast("Rewound to " + fmtClock(r.t) + (r.from_snapshot != null ? " (snapshot " + fmtClock(r.from_snapshot) + ")" : ""));
    TimeBar.paused = true; TimeBar.syncPlay();
    monitor.reset();
    if (scene.built) scene.clearTransient();
    Trends.request();
  } else {
    toast("Can't rewind: " + (r.reason || "no snapshot yet"));
  }
});

function requestCatalog() { bus.send({ type: "catalog" }); }

// --- UI mount ---
const monitor = new Monitor(
  document.getElementById("monitor-nums"),
  document.getElementById("wave"),
  document.getElementById("monitor-toggle"),
);
Roster.mount(document.getElementById("panel-roster"), ctx);
Log.mount(document.getElementById("panel-log"), ctx);
Inspector.mount(document.getElementById("panel-inspector"), ctx);
Trends.mount(document.getElementById("panel-trends"), ctx);
Env.mount(document.getElementById("panel-env"), ctx);
Tools.mount(document.getElementById("panel-tools"), ctx);
TimeBar.mount(document.getElementById("timebar"), ctx);

// --- 3D scene + audio ---
const scene = new Scene3D(document.getElementById("scene-canvas"), document.getElementById("scene-hint"));
const audio = new Audio();
let sceneTool = "inspect";
window.__scene = scene; // test/debug hook (render check reads scene.built/fps/meshes)

document.getElementById("xray-toggle").addEventListener("click", (e) => {
  scene.setXray(!scene.xray);
  e.currentTarget.classList.toggle("is-on", scene.xray);
});
document.getElementById("scene-tool").addEventListener("change", (e) => { sceneTool = e.target.value; });

// audio toggle button (added to the scene controls)
const audioBtn = document.createElement("button");
audioBtn.className = "scene-btn"; audioBtn.id = "audio-toggle"; audioBtn.textContent = "🔇";
audioBtn.title = "sound on/off";
document.querySelector(".scene-controls").appendChild(audioBtn);
audioBtn.addEventListener("click", () => {
  const on = audio.toggle();
  audioBtn.textContent = on ? "🔊" : "🔇";
  audioBtn.classList.toggle("is-on", on);
});

scene.onPick((region) => {
  const pid = state.focus;
  if (pid < 0) return toast("Focus a patient first");
  if (sceneTool === "inspect") { if (!scene.xray) { scene.setXray(true); document.getElementById("xray-toggle").classList.add("is-on"); } toast("Region: " + region); return; }
  if (sceneTool === "assess") { bus.send({ type: "command", cmd: { type: "assess", patient_id: pid, params: { kind: "palpation", region } } }); toast("Palpating " + region); return; }
  // injure / treat: preload the Tools form with the picked region and jump to it
  Tools.targetRegion(sceneTool, region);
  selectTab("tools");
  toast((sceneTool === "injure" ? "Targeted " : "Treating ") + region + " — set params in Tools, then apply");
});

// tabs
document.getElementById("tabs").addEventListener("click", (e) => {
  const b = e.target.closest(".tab"); if (!b) return;
  selectTab(b.dataset.tab);
});
function selectTab(name) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("is-active", t.dataset.tab === name));
  document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("is-active", p.dataset.panel === name));
  if (name === "trends") { Trends.request(); Trends.draw(); }
}

function setFocus(pid) {
  state.focus = pid;
  bus.send({ type: "subscribe", patient_id: pid, detail: state.detail });
  Roster.update(state.roster);
  Tools.setFocus(pid);
  Trends.reset();
  monitor.reset();
  if (scene.built) scene.clearTransient();
  const ph = document.getElementById("scene-placeholder");
  if (ph) ph.hidden = state.geoReady && pid >= 0;
}

// --- toast ---
let toastTimer = 0;
function toast(msg, ms) {
  let t = document.getElementById("toast");
  if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.appendChild(t);
    t.style.cssText = "position:fixed;left:50%;bottom:68px;transform:translateX(-50%);background:#161c28;border:1px solid #273246;color:#e7edf5;padding:9px 13px;border-radius:9px;font:13px var(--mono);z-index:60;max-width:92vw;box-shadow:0 6px 24px rgba(0,0,0,.5)"; }
  t.textContent = msg; t.style.opacity = "1";
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.style.opacity = "0"; }, ms || 3200);
}
function fmtClock(t) { t = Math.floor(t || 0); const m = Math.floor(t / 60), s = t % 60; return m + ":" + String(s).padStart(2, "0"); }

// --- perf overlay (spec 16.4): sim ms/frame, fps, effective speed, tier counts ---
const perfEl = document.createElement("div");
perfEl.id = "perf"; perfEl.hidden = true;
perfEl.style.cssText = "position:absolute;top:8px;right:8px;z-index:3;background:rgba(7,10,15,.8);" +
  "border:1px solid var(--line);border-radius:7px;padding:5px 8px;font:10.5px var(--mono);color:var(--dim);white-space:pre;line-height:1.35";
document.getElementById("scene").appendChild(perfEl);
let perfLast = { ms: 0, rate: 0 };
function updatePerf(p) { if (p) perfLast = { ms: p.ms_per_step || 0, rate: p.sim_rate || 0 }; }
setInterval(() => {
  if (perfEl.hidden) return;
  const tiers = { T0: 0, T1: 0, T2: 0 };
  for (const f of state.roster) { const k = ["T0", "T1", "T2"][f.tier] || "T2"; tiers[k]++; }
  perfEl.textContent =
    `fps   ${scene.fps || 0}\n` +
    `sim   ${perfLast.ms.toFixed(2)} ms/step\n` +
    `rate  ${perfLast.rate.toFixed(1)}x real\n` +
    `pts   ${state.roster.length}  T0:${tiers.T0} T1:${tiers.T1} T2:${tiers.T2}`;
}, 500);
// toggle perf overlay by tapping the sim clock
document.getElementById("timebar").addEventListener("dblclick", () => { perfEl.hidden = !perfEl.hidden; });
window.__togglePerf = () => { perfEl.hidden = !perfEl.hidden; };

// --- boot sequence ---
progress(15, "loading Python runtime…");
bus.send({ type: "init", seed: DEFAULT_SEED, config: {} });
setTimeout(() => { if (!appEl.hidden) return; progress(60, "unpacking simulation…"); }, 1200);

// --- PWA service worker ---
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register(new URL("../sw.js", import.meta.url).href).catch((e) => console.warn("sw:", e));
  });
}
