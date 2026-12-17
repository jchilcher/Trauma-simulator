// Tools panel: spawn, injure, treat, give drug, assess, handle. Menus are populated from the
// worker's catalog() (data-driven, never hardcoded). In M7 the injure/treat target is chosen from
// a region menu; M8 adds raycast-on-body targeting. Commands use the spec 15.1 shapes mirrored
// from the text REPL so both front ends drive the engine identically.

function opts(list) { return (list || []).map((x) => `<option value="${x}">${x}</option>`).join(""); }

export const Tools = {
  mount(el, ctx) {
    this.el = el; this.ctx = ctx; this.cat = null;
    el.innerHTML = `<div class="hint">Loading catalog…</div>`;
  },

  setCatalog(cat) {
    this.cat = cat;
    const c = cat;
    const el = this.el;
    el.innerHTML = `
    <div class="group"><h3>Spawn</h3>
      <div class="row"><label>Template</label><select id="t_tmpl">${opts(c.templates)}</select></div>
      <div class="row"><button class="btn" id="t_spawn">Spawn patient</button></div>
    </div>

    <div class="group"><h3>Injure · #<span id="t_tgt">—</span></h3>
      <div class="row"><label>Mechanism</label><select id="i_mech">${opts(c.mechanisms)}</select></div>
      <div class="row"><label>Region</label><select id="i_region">${opts(c.regions)}</select></div>
      <div id="i_params"></div>
      <div class="row"><button class="btn bad" id="t_injure">Apply injury</button></div>
    </div>

    <div class="group"><h3>Treat · #<span id="t_tgt2">—</span></h3>
      <div class="row"><label>Action</label><select id="r_action">${opts(c.interventions)}</select></div>
      <div class="row"><label>Target</label><select id="r_target"><option value="">(auto)</option>${opts(c.regions)}</select></div>
      <div class="row"><label>Param</label><input id="r_param" type="text" placeholder="e.g. rate_bpm=12 tightness=0.9"></div>
      <div class="row"><button class="btn" id="t_treat">Apply treatment</button></div>
    </div>

    <div class="group"><h3>Drug · #<span id="t_tgt3">—</span></h3>
      <div class="row"><label>Drug</label><select id="g_drug">${opts(c.drugs)}</select></div>
      <div class="row"><label>Dose mg</label><input id="g_dose" type="number" value="1" step="0.1"></div>
      <div class="row"><label>Route</label><select id="g_route">${opts(c.routes)}</select></div>
      <div class="row"><button class="btn" id="t_give">Give</button></div>
    </div>

    <div class="group"><h3>Assess / Handle · #<span id="t_tgt4">—</span></h3>
      <div class="row"><label>Exam</label><select id="a_kind">${opts(c.assess_kinds)}</select>
        <button class="btn secondary" id="t_assess">Assess</button></div>
      <div class="row"><label>Move</label><select id="m_move"><option>roll</option><option>log_roll</option><option>drag</option><option>carry</option><option>sit_up</option></select>
        <button class="btn secondary" id="t_move">Handle</button></div>
    </div>`;

    this.renderInjureParams();
    this.el.querySelector("#i_mech").addEventListener("change", () => this.renderInjureParams());

    const send = (cmd) => this.ctx.send({ type: "command", cmd });
    // Spawn standing (pose 4): an alert casualty is on their feet. The engine collapses
    // them to supine when they lose consciousness (orthostatic syncope), so a femoral bleed
    // drops them instead of leaving them standing and talking while they exsanguinate.
    this.el.querySelector("#t_spawn").addEventListener("click", () =>
      send({ type: "spawn", params: { template: val("#t_tmpl"), pose: 4 } }));

    this.el.querySelector("#t_injure").addEventListener("click", () => {
      const pid = this.ctx.getFocus(); if (pid < 0) return this.ctx.toast("Spawn and focus a patient first");
      send({ type: "injure", patient_id: pid, params: this.injureParams() });
    });
    this.el.querySelector("#t_treat").addEventListener("click", () => {
      const pid = this.ctx.getFocus(); if (pid < 0) return this.ctx.toast("Focus a patient first");
      const params = { action: val("#r_action") };
      const tgt = val("#r_target"); if (tgt) params.target = tgt;
      kvInto(val("#r_param"), params);
      send({ type: "treat", patient_id: pid, params });
    });
    this.el.querySelector("#t_give").addEventListener("click", () => {
      const pid = this.ctx.getFocus(); if (pid < 0) return this.ctx.toast("Focus a patient first");
      send({ type: "give_drug", patient_id: pid, params: { drug: val("#g_drug"), dose_mg: Number(val("#g_dose")), route: val("#g_route") } });
    });
    this.el.querySelector("#t_assess").addEventListener("click", () => {
      const pid = this.ctx.getFocus(); if (pid < 0) return this.ctx.toast("Focus a patient first");
      send({ type: "assess", patient_id: pid, params: { kind: val("#a_kind") } });
    });
    this.el.querySelector("#t_move").addEventListener("click", () => {
      const pid = this.ctx.getFocus(); if (pid < 0) return this.ctx.toast("Focus a patient first");
      send({ type: "move_patient", patient_id: pid, params: { move: val("#m_move") } });
    });

    function val(sel) { return el.querySelector(sel).value; }
  },

  setFocus(pid) {
    for (const id of ["#t_tgt", "#t_tgt2", "#t_tgt3", "#t_tgt4"]) {
      const e = this.el.querySelector(id); if (e) e.textContent = pid < 0 ? "—" : pid;
    }
  },

  // preload the injure or treat form with a region picked from the 3D body
  targetRegion(tool, region) {
    if (!this.cat) return;
    if (tool === "injure") {
      const sel = this.el.querySelector("#i_region");
      if (sel && [...sel.options].some((o) => o.value === region)) sel.value = region;
    } else if (tool === "treat") {
      const sel = this.el.querySelector("#r_target");
      if (sel && [...sel.options].some((o) => o.value === region)) sel.value = region;
    }
  },

  renderInjureParams() {
    const mech = this.el.querySelector("#i_mech").value;
    const box = this.el.querySelector("#i_params");
    const c = this.cat;
    const field = (label, html) => `<div class="row"><label>${label}</label>${html}</div>`;
    if (mech === "gsw")
      box.innerHTML = field("Caliber", `<select id="p_caliber">${opts(c.projectiles)}</select>`);
    else if (mech === "stab")
      box.innerHTML = field("Blade", `<select id="p_blade">${opts(c.blades)}</select>`) +
        field("Depth cm", `<input id="p_depth" type="number" value="10" step="1">`);
    else if (mech === "blast")
      box.innerHTML = field("Charge kg", `<input id="p_kg" type="number" value="1" step="0.5">`) +
        field("Distance m", `<input id="p_dist" type="number" value="3" step="0.5">`);
    else if (mech === "fall")
      box.innerHTML = field("Height m", `<input id="p_h" type="number" value="4" step="0.5">`) +
        field("Surface", `<select id="p_surf"><option>concrete</option><option>grass</option><option>water</option></select>`) +
        field("Orientation", `<select id="p_orient"><option>feet</option><option>head</option><option>side</option><option>back</option></select>`);
    else if (mech === "impact")
      box.innerHTML = field("Energy J", `<input id="p_e" type="number" value="300" step="50">`);
    else if (mech === "burn")
      box.innerHTML = field("Source", `<select id="p_src"><option>flame</option><option>scald</option><option>contact</option></select>`) +
        field("TBSA %", `<input id="p_tbsa" type="number" value="18" step="1">`);
    else box.innerHTML = "";
  },

  injureParams() {
    const el = this.el, mech = el.querySelector("#i_mech").value;
    const p = { mechanism: mech, at: el.querySelector("#i_region").value };
    const g = (s) => el.querySelector(s);
    if (mech === "gsw") p.caliber = g("#p_caliber").value;
    else if (mech === "stab") { p.blade = g("#p_blade").value; p.depth_cm = Number(g("#p_depth").value); }
    else if (mech === "blast") { p.charge_kg = Number(g("#p_kg").value); p.distance_m = Number(g("#p_dist").value); }
    else if (mech === "fall") { p.height_m = Number(g("#p_h").value); p.surface = g("#p_surf").value; p.orientation = g("#p_orient").value; }
    else if (mech === "impact") p.energy_j = Number(g("#p_e").value);
    else if (mech === "burn") { p.source = g("#p_src").value;
      // the field is a percentage; the engine command takes a fraction of body surface
      p.tbsa = Number(g("#p_tbsa").value) / 100; }
    return p;
  },
};

function kvInto(str, obj) {
  for (const tok of String(str || "").trim().split(/\s+/)) {
    if (!tok.includes("=")) continue;
    const [k, v] = tok.split("=");
    const n = Number(v);
    obj[k] = v === "true" ? true : v === "false" ? false : (v !== "" && !Number.isNaN(n) ? n : v);
  }
}
