// Main-thread entry (spec 17.3). Boots the sim worker, routes protocol messages to the panels,
// and owns UI-side state: the focused patient, tab selection, and recent trend history. No
// physiology lives here — it only renders frames and sends commands.

import { Bus } from "./bus.js";
import { DEFAULT_SEED } from "./config.js";
import { Monitor } from "./monitor.js";
import { Roster, Log, Inspector, Trends, Env } from "./panels.js";
import { Tools } from "./tools.js";
import { TimeBar } from "./timebar.js";

const bootEl = document.getElementById("boot");
const bootFill = document.getElementById("boot-fill");
const bootMsg = document.getElementById("boot-msg");
const appEl = document.getElementById("app");

function progress(pct, msg) { bootFill.style.width = pct + "%"; if (msg) bootMsg.textContent = msg; }
function bootError(msg) { bootMsg.textContent = msg; bootMsg.classList.add("err"); }

const state = { focus: -1, detail: "full", roster: [] };

const ctx = {
  send: (m, t) => bus.send(m, t),
  getFocus: () => state.focus,
  setFocus: (pid) => setFocus(pid),
  explain: (pid, v) => bus.send({ type: "explain", patient_id: pid, var: v }),
  toast,
};

// --- worker ---
const bus = new Bus(new URL("./worker.js", import.meta.url).href);

bus.on("error", (m) => { bootError("error (" + (m.where || "?") + "): " + m.message); console.error("[worker]", m); });

bus.on("ready", (m) => {
  progress(100, "ready");
  setTimeout(() => { bootEl.hidden = true; appEl.hidden = false; monitor.resize(); }, 150);
  requestCatalog();
});

bus.on("clock", (m) => TimeBar.setClock(m.clock));
bus.on("roster", (m) => { state.roster = m.frames || []; Roster.update(state.roster); if (state.focus < 0 && state.roster.length) setFocus(state.roster[0].patient_id); });
bus.on("frame", (m) => {
  const f = m.frame; if (!f || f.patient_id !== state.focus) return;
  monitor.setVitals(f.vitals);
  Inspector.update(f);
  Trends.push(f.vitals);
});
bus.on("waveforms", (m) => { if (m.patient_id === state.focus) monitor.pushWaves(m); });
bus.on("events", (m) => Log.add(m.events || []));
bus.on("explain_result", (m) => {
  const r = m.result || {};
  if (r.chain && r.chain.length) toast(r.var + ": " + r.chain.join("  |  "), 6000);
  else toast("No explanation recorded for " + (r.var || "?"));
});
bus.on("run_result", (m) => { const r = m.result || {}; toast(r.reached ? ("Reached at " + fmtClock(r.t)) : ("Timeout — " + r.var + " = " + (r.value != null ? r.value.toFixed(1) : "?"))); });
bus.on("perf", (m) => { /* available for an overlay; kept quiet in M7 */ window.__perf = m.perf; });
bus.on("catalog", (m) => { Tools.setCatalog(m.catalog); Tools.setFocus(state.focus); });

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

// tabs
document.getElementById("tabs").addEventListener("click", (e) => {
  const b = e.target.closest(".tab"); if (!b) return;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("is-active", t === b));
  const name = b.dataset.tab;
  document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("is-active", p.dataset.panel === name));
  if (name === "trends") Trends.draw();
});

function setFocus(pid) {
  state.focus = pid;
  bus.send({ type: "subscribe", patient_id: pid, detail: state.detail });
  Roster.update(state.roster);
  Tools.setFocus(pid);
  Trends.reset();
  monitor.reset();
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
