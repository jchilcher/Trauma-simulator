// Time bar (spec 17.3): pause/resume, speed chips, run-until menu, effective-speed indicator and
// the sim clock. Emits "time" messages to the worker; the worker owns pacing.

import { SPEED_CHIPS } from "./config.js";
import { clock } from "./panels.js";

export const TimeBar = {
  mount(el, ctx) {
    this.ctx = ctx; this.paused = true; this.speed = 1;
    el.innerHTML = `
      <button class="tb-btn" id="tb_play" title="play/pause">▶</button>
      ${SPEED_CHIPS.map((s) => `<button class="tb-btn chip" data-speed="${s}">${s}×</button>`).join("")}
      <button class="tb-btn" id="tb_run" title="run until a condition">run&nbsp;until…</button>
      <span class="tb-eff" id="tb_eff">0×</span>
      <span class="tb-clock" id="tb_clock">0:00</span>`;
    this.play = el.querySelector("#tb_play");
    this.clockEl = el.querySelector("#tb_clock");
    this.effEl = el.querySelector("#tb_eff");
    this.play.addEventListener("click", () => {
      this.paused = !this.paused;
      this.ctx.send({ type: "time", action: this.paused ? "pause" : "resume" });
      this.syncPlay();
    });
    el.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => {
      this.speed = Number(b.dataset.speed);
      this.ctx.send({ type: "time", action: "speed", value: this.speed });
      if (this.paused) { this.paused = false; this.ctx.send({ type: "time", action: "resume" }); this.syncPlay(); }
      this.syncChips();
    }));
    el.querySelector("#tb_run").addEventListener("click", () => this.runUntil());
    this.syncChips(); this.syncPlay();
  },

  runUntil() {
    const pid = this.ctx.getFocus();
    if (pid < 0) return this.ctx.toast("Focus a patient first");
    const spec = prompt("Run until (examples:  arrested  |  cv.hr < 40  |  cv.sbp < 70):", "cv.sbp < 70");
    if (!spec) return;
    const parts = spec.trim().split(/\s+/);
    let msg;
    if (parts.length === 1) msg = { type: "time", action: "run_until", patient_id: pid, var: parts[0], op: "==", value: 1 };
    else if (parts.length >= 3) msg = { type: "time", action: "run_until", patient_id: pid, var: parts[0], op: parts[1], value: Number(parts[2]) };
    else return this.ctx.toast("Could not parse condition");
    this.ctx.toast("Running…");
    this.ctx.send(msg);
  },

  setClock(c) {
    if (!c) return;
    this.clockEl.textContent = clock(c.t);
    this.paused = !!c.paused;
    this.effEl.textContent = (c.paused ? 0 : (c.effective_speed != null ? c.effective_speed : c.speed)).toFixed(2).replace(/\.00$/, "") + "×";
    this.syncPlay();
  },

  syncPlay() { this.play.textContent = this.paused ? "▶" : "⏸"; this.play.classList.toggle("is-on", !this.paused); },
  syncChips() {
    document.querySelectorAll(".chip").forEach((b) => b.classList.toggle("is-on", Number(b.dataset.speed) === this.speed));
  },
};
