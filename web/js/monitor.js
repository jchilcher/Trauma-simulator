// Monitor strip: numeric vitals plus one (expandable) scrolling multi-trace waveform canvas.
// Waveform samples arrive from the worker as Float32Array chunks (spec 17.2); each channel keeps
// a ring buffer sized to WAVE_WINDOW_S and is drawn as a classic left-to-right sweep.

import { WAVE_FS, WAVE_WINDOW_S } from "./config.js";

const CH = [
  { key: "ecg", color: "var(--ecg)", lo: -0.5, hi: 1.6 },
  { key: "art", color: "var(--art)", lo: 20, hi: 160 },
  { key: "pleth", color: "var(--pleth)", lo: 0, hi: 1 },
  { key: "capno", color: "var(--capno)", lo: 0, hi: 50 },
];

function cssColor(v) {
  const m = v.match(/var\((--[\w-]+)\)/);
  if (!m) return v;
  return getComputedStyle(document.documentElement).getPropertyValue(m[1]).trim() || "#fff";
}

export class Monitor {
  constructor(numsEl, canvas, toggleBtn) {
    this.numsEl = numsEl;
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.cap = Math.round(WAVE_FS * WAVE_WINDOW_S);
    this.rings = {};
    this.heads = {};
    this.active = ["ecg"]; // channels with data this session
    this.fast = false;
    for (const c of CH) { this.rings[c.key] = new Float32Array(this.cap); this.heads[c.key] = 0; }
    toggleBtn.addEventListener("click", () => {
      const m = toggleBtn.closest(".monitor");
      const open = m.getAttribute("data-expanded") === "true";
      m.setAttribute("data-expanded", open ? "false" : "true");
      toggleBtn.textContent = open ? "▾" : "▴";
      this.resize();
    });
    this._raf = 0;
    this._loop = this._loop.bind(this);
    window.addEventListener("resize", () => this.resize());
    this.resize();
    requestAnimationFrame(this._loop);
  }

  resize() {
    const r = this.canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.max(1, Math.floor(r.width * dpr));
    this.canvas.height = Math.max(1, Math.floor(r.height * dpr));
  }

  pushWaves(msg) {
    this.fast = !!msg.fast;
    if (this.fast) return;
    const kinds = msg.kinds || {};
    const present = Object.keys(kinds);
    if (present.length) this.active = present;
    for (const k of present) {
      const data = kinds[k];
      const ring = this.rings[k];
      let h = this.heads[k];
      for (let i = 0; i < data.length; i++) { ring[h] = data[i]; h = (h + 1) % this.cap; }
      this.heads[k] = h;
    }
  }

  setVitals(v) {
    if (!v) return;
    const cells = [
      ["HR", fmt(v.hr, 0), alarm(v.hr, 50, 120, 40, 140)],
      ["BP", `${fmt(v.sbp,0)}/${fmt(v.dbp,0)}`, alarm(v.map, 65, 110, 55, 130)],
      ["SpO₂", v.spo2 != null && v.spo2_valid !== false ? Math.round(v.spo2 * 100) + "%" : "—",
        v.spo2_valid === false ? "" : alarm(v.spo2, 0.92, 1.01, 0.85, 1.01)],
      ["RR", fmt(v.rr, 0), alarm(v.rr, 10, 24, 6, 34)],
      ["EtCO₂", fmt(v.etco2, 0), alarm(v.etco2, 30, 45, 20, 60)],
      ["Temp", fmt(v.core_temp, 1) + "°", alarm(v.core_temp, 35.5, 38.2, 34, 39.5)],
      ["Rhythm", v.rhythm || "—", ""],
      ["Glu", fmt(v.glucose, 0), alarm(v.glucose, 70, 180, 50, 300)],
    ];
    this.numsEl.innerHTML = cells.map(([l, val, cls]) =>
      `<div class="num ${cls}"><div class="lbl">${l}</div><div class="val">${val}</div></div>`
    ).join("");
  }

  _loop() {
    this._draw();
    requestAnimationFrame(this._loop);
  }

  _draw() {
    const ctx = this.ctx, W = this.canvas.width, H = this.canvas.height;
    ctx.clearRect(0, 0, W, H);
    // grid
    ctx.strokeStyle = "rgba(255,255,255,.05)"; ctx.lineWidth = 1;
    const gstep = Math.max(1, Math.floor(W / 12));
    for (let x = 0; x < W; x += gstep) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    if (this.fast) {
      ctx.fillStyle = cssColor("var(--dim)");
      ctx.font = `${Math.round(13 * (window.devicePixelRatio||1))}px ui-monospace,monospace`;
      ctx.fillText("waveform paused — speed > 2×", 10, H / 2);
      return;
    }
    const chans = CH.filter((c) => this.active.includes(c.key));
    if (!chans.length) return;
    const lane = H / chans.length;
    chans.forEach((c, idx) => {
      const ring = this.rings[c.key], head = this.heads[c.key];
      const top = idx * lane + 4, bot = (idx + 1) * lane - 4;
      ctx.strokeStyle = cssColor(c.color); ctx.lineWidth = Math.max(1, (window.devicePixelRatio||1));
      ctx.beginPath();
      for (let i = 0; i < this.cap; i++) {
        const v = ring[(head + i) % this.cap];
        const nrm = (v - c.lo) / (c.hi - c.lo);
        const y = bot - Math.max(0, Math.min(1, nrm)) * (bot - top);
        const x = (i / (this.cap - 1)) * W;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.stroke();
      ctx.fillStyle = cssColor(c.color); ctx.globalAlpha = .8;
      ctx.font = `${Math.round(10 * (window.devicePixelRatio||1))}px ui-monospace,monospace`;
      ctx.fillText(c.key.toUpperCase(), 4, top + 11); ctx.globalAlpha = 1;
    });
  }

  reset() {
    for (const c of CH) { this.rings[c.key].fill(0); this.heads[c.key] = 0; }
    this.active = ["ecg"];
  }
}

function fmt(x, d) { return x == null || Number.isNaN(x) ? "—" : Number(x).toFixed(d); }
function alarm(x, lo, hi, clo, chi) {
  if (x == null || Number.isNaN(x)) return "";
  if (x < clo || x > chi) return "alarm";
  if (x < lo || x > hi) return "warnx";
  return "";
}
