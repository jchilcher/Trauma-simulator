// Side-panel views: Roster, Log, Inspector, Trends, Environment. Each is a small module with a
// mount(el, ctx) and update methods. ctx exposes { send, getFocus, setFocus } from app.js.

const TRI = { green: "green", yellow: "yellow", red: "red", black: "black", expectant: "expectant" };

// ---------------------------------------------------------------- Roster
export const Roster = {
  mount(el, ctx) { this.el = el; this.ctx = ctx; this.el.innerHTML = `<div class="hint">No patients yet. Spawn one in Tools.</div>`; },
  update(frames) {
    const sel = this.ctx.getFocus();
    if (!frames.length) { this.el.innerHTML = `<div class="hint">No patients yet. Spawn one in Tools.</div>`; return; }
    this.el.innerHTML = frames.map((f) => {
      const v = f.vitals || {};
      const triName = typeof f.triage === "string" ? f.triage : "black";
      const tri = TRI[triName] || "black";
      const hr = v.hr != null ? Math.round(v.hr) : "—";
      const sbp = v.sbp != null ? Math.round(v.sbp) : "—";
      const spo2 = v.spo2 != null ? Math.round(v.spo2 * 100) : "—";
      return `<div class="rcard ${f.patient_id === sel ? "sel" : ""}" data-id="${f.patient_id}">
        <div class="tri ${tri}"></div>
        <div><div class="who">#${f.patient_id} · ${esc(f.status_label || "")}</div>
        <div class="vit">HR ${hr} · BP ${sbp} · SpO₂ ${spo2}% · ${esc((v.rhythm)||"")}</div></div>
        <div class="vit">${esc(triName)}</div></div>`;
    }).join("");
    this.el.querySelectorAll(".rcard").forEach((c) =>
      c.addEventListener("click", () => this.ctx.setFocus(Number(c.dataset.id))));
  },
};

// ---------------------------------------------------------------- Log
export const Log = {
  mount(el, ctx) {
    this.ctx = ctx; this.events = []; this.filter = 0;
    el.innerHTML = `<div class="row"><label>Min severity</label>
      <select id="logfilter"><option value="0">all</option><option value="2">notable</option>
      <option value="3">warning</option><option value="4">critical</option></select></div>
      <div id="loglist"></div>`;
    this.list = el.querySelector("#loglist");
    el.querySelector("#logfilter").addEventListener("change", (e) => { this.filter = Number(e.target.value); this.render(); });
  },
  add(events) { for (const e of events) this.events.push(e); if (this.events.length > 4000) this.events.splice(0, 2000); this.render(); },
  reset() { this.events = []; this.render(); },
  render() {
    const rows = this.events.filter((e) => (e.severity || 0) >= this.filter).slice(-400).reverse();
    this.list.innerHTML = rows.map((e) =>
      `<div class="logline sev${e.severity||0}" data-pid="${e.patient_id}" data-var="${esc(e.var||"")}">
        <span class="lt">${clock(e.t)}</span><span class="lx">#${e.patient_id} ${esc(e.text)}</span></div>
      ${e.chain && e.chain.length ? `<div class="logchain">${esc(e.chain.join(" | "))}</div>` : ""}`
    ).join("");
    this.list.querySelectorAll(".logline").forEach((r) => r.addEventListener("click", () => {
      const v = r.dataset.var, pid = Number(r.dataset.pid);
      if (v) this.ctx.explain(pid, v);
    }));
  },
};

// ---------------------------------------------------------------- Inspector
export const Inspector = {
  mount(el) { this.el = el; this.el.innerHTML = `<div class="hint">Focus a patient to inspect.</div>`; },
  update(f) {
    if (!f || !f.vitals) { this.el.innerHTML = `<div class="hint">Focus a patient to inspect.</div>`; return; }
    const v = f.vitals, intl = f.internal || {};
    const kv = (o) => Object.entries(o).map(([k, val]) =>
      `<tr><td>${esc(k)}</td><td>${fmtv(val)}</td></tr>`).join("");
    const groups = [];
    groups.push(sect("Vitals", kv(v)));
    if (Array.isArray(f.bleeding) && f.bleeding.length)
      groups.push(sect("Bleeding", f.bleeding.map((b) =>
        `<tr><td>${esc(b.region||"?")} ${b.controlled?"✓":""}</td><td>${fmtv(b.rate_ml_min)} mL/min ${esc(b.character||"")}</td></tr>`).join("")));
    if (Array.isArray(f.wounds) && f.wounds.length)
      groups.push(sect("Wounds", f.wounds.map((w) =>
        `<tr><td>${esc(w.region||"?")}</td><td>${esc(w.kind||"")} ${fmtv(w.size_mm)}mm${w.visible_bone?" · bone":""}</td></tr>`).join("")));
    if (Array.isArray(f.devices) && f.devices.length)
      groups.push(sect("Devices", f.devices.map((d) =>
        `<tr><td>${esc(d.kind||"?")}</td><td>${esc(d.target||"")} ${esc(d.outcome||"")}</td></tr>`).join("")));
    if (Object.keys(intl).length) groups.push(sect("Internal", kv(flat(intl))));
    this.el.innerHTML = groups.join("");
  },
};

// ---------------------------------------------------------------- Trends
export const Trends = {
  mount(el, ctx) {
    this.ctx = ctx;
    this.vars = { hr: [], map: [], spo2: [], rr: [], etco2: [], core_temp: [] };
    this.sel = "hr"; this.cap = 1800; // ~client-side recent history
    el.innerHTML = `<div class="row"><label>Variable</label><select id="trendvar">
      ${Object.keys(this.vars).map((k) => `<option value="${k}">${k}</option>`).join("")}</select></div>
      <canvas id="trendcanvas" class="trendcanvas"></canvas>
      <div class="hint">Recent client-side history of the focused patient. Snapshot-based rewind lands in M9.</div>`;
    this.canvas = el.querySelector("#trendcanvas"); this.ctx2 = this.canvas.getContext("2d");
    el.querySelector("#trendvar").addEventListener("change", (e) => { this.sel = e.target.value; this.draw(); });
    this._ro = () => this.draw(); window.addEventListener("resize", this._ro);
  },
  push(v) {
    if (!v) return;
    for (const k of Object.keys(this.vars)) {
      if (v[k] != null) { const a = this.vars[k]; a.push(v[k]); if (a.length > this.cap) a.shift(); }
    }
    if (this.canvas && this.canvas.offsetParent) this.draw();
  },
  reset() { for (const k of Object.keys(this.vars)) this.vars[k] = []; if (this.canvas) this.draw(); },
  draw() {
    const c = this.canvas, dpr = Math.min(window.devicePixelRatio || 1, 2);
    const r = c.getBoundingClientRect(); c.width = Math.max(1, r.width * dpr); c.height = Math.max(1, r.height * dpr);
    const ctx = this.ctx2, W = c.width, H = c.height; ctx.clearRect(0, 0, W, H);
    const a = this.vars[this.sel]; if (!a || a.length < 2) return;
    let lo = Infinity, hi = -Infinity; for (const x of a) { if (x < lo) lo = x; if (x > hi) hi = x; }
    if (hi - lo < 1e-6) { hi += 1; lo -= 1; }
    ctx.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#4fd1c5";
    ctx.lineWidth = dpr; ctx.beginPath();
    for (let i = 0; i < a.length; i++) {
      const x = (i / (a.length - 1)) * W, y = H - ((a[i] - lo) / (hi - lo)) * (H - 10) - 5;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }
    ctx.stroke();
    ctx.fillStyle = "#8b97ab"; ctx.font = `${Math.round(11*dpr)}px ui-monospace,monospace`;
    ctx.fillText(`${this.sel}  ${a[a.length-1].toFixed(1)}  [${lo.toFixed(1)}–${hi.toFixed(1)}]`, 6, 14*dpr);
  },
};

// ---------------------------------------------------------------- Environment
export const Env = {
  mount(el, ctx) {
    this.ctx = ctx;
    el.innerHTML = `
    <div class="group"><h3>Environment</h3>
      <div class="row"><label>Air °C</label><input id="e_temp" type="number" value="21" step="1"></div>
      <div class="row"><label>Wind m/s</label><input id="e_wind" type="number" value="0" step="0.5"></div>
      <div class="row"><label>Rain</label><select id="e_rain"><option value="0">none</option><option value="0.5">light</option><option value="1">heavy</option></select></div>
      <div class="row"><label>Immersion</label><select id="e_imm"><option value="false">no</option><option value="true">yes</option></select></div>
      <div class="row"><label>Ground</label><select id="e_ground"><option>dry</option><option>wet</option><option>snow</option><option>metal</option></select></div>
      <div class="row"><label>Altitude m</label><input id="e_alt" type="number" value="0" step="100"></div>
      <div class="row"><button class="btn" id="e_apply">Apply</button></div>
    </div>`;
    el.querySelector("#e_apply").addEventListener("click", () => {
      const params = {
        air_temp_c: num("#e_temp"), wind_mps: num("#e_wind"), rain: num("#e_rain"),
        immersion: el.querySelector("#e_imm").value === "true",
        ground: el.querySelector("#e_ground").value, altitude_m: num("#e_alt"),
      };
      this.ctx.send({ type: "command", cmd: { type: "set_env", params } });
    });
    function num(sel) { return Number(el.querySelector(sel).value); }
  },
};

// ---------------------------------------------------------------- helpers
function sect(title, rowsHtml) {
  return `<div class="group"><h3>${esc(title)}</h3><table class="kv">${rowsHtml || ""}</table></div>`;
}
function flat(o, pre = "") {
  const out = {};
  for (const [k, v] of Object.entries(o)) {
    if (v && typeof v === "object" && !Array.isArray(v)) Object.assign(out, flat(v, pre + k + "."));
    else out[pre + k] = v;
  }
  return out;
}
function fmtv(v) {
  if (v == null) return "—";
  if (typeof v === "number") return Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(2);
  if (Array.isArray(v)) return `[${v.length}]`;
  return esc(String(v));
}
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function clock(t) {
  t = Math.max(0, Math.floor(t || 0));
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = t % 60;
  return (h ? h + ":" : "") + String(m).padStart(h ? 2 : 1, "0") + ":" + String(s).padStart(2, "0");
}
export { clock };
