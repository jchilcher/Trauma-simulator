// WebAudio synthesis (spec 17.8): monitor pulse tone whose pitch falls with SpO2, an alarm,
// airway/breath noise (snoring flutter, bubbling gurgle, tonal stridor, agonal gasp) and moans.
// All synthesized — no samples. Master mute plus per-layer gains. The AudioContext is created
// lazily on the first user gesture (browser autoplay policy); until then everything is a no-op.

export class Audio {
  constructor() {
    this.ctx = null;
    this.muted = true;        // starts muted; user toggles on (also satisfies autoplay policy)
    this.master = null;
    this.layers = {};
    this._lastBeat = 0;
    this._breathNodes = null;
  }

  // call from a user gesture
  enable() {
    if (this.ctx) { this.muted = false; this.master.gain.value = 0.9; return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    this.ctx = new AC();
    this.master = this.ctx.createGain();
    this.master.gain.value = 0.9;
    this.master.connect(this.ctx.destination);
    for (const name of ["monitor", "alarm", "breath", "voice"]) {
      const g = this.ctx.createGain(); g.gain.value = name === "alarm" ? 0.5 : 0.6;
      g.connect(this.master); this.layers[name] = g;
    }
    this.muted = false;
  }

  toggle() {
    if (!this.ctx) { this.enable(); return !this.muted; }
    this.muted = !this.muted;
    this.master.gain.value = this.muted ? 0 : 0.9;
    return !this.muted;
  }

  setLayer(name, v) { if (this.layers[name]) this.layers[name].gain.value = v; }

  // called each UI frame with the focused patient's frame
  update(f, nowMs) {
    if (!this.ctx || this.muted || !f || !f.vitals) return;
    const v = f.vitals;
    // pulse beep synced to HR, pitch from SpO2 (classic pulse-ox falling tone)
    const hr = v.hr || 0;
    if (hr > 20) {
      const beatMs = 60000 / hr;
      if (nowMs - this._lastBeat >= beatMs) {
        this._lastBeat = nowMs;
        const spo2 = v.spo2 != null ? v.spo2 : 1;
        const freq = 240 + Math.max(0, Math.min(1, (spo2 - 0.7) / 0.3)) * 640; // 240..880 Hz
        this._beep(freq, 0.06, "monitor");
      }
    }
    // alarm when a vital is critical
    const crit = (v.spo2 != null && v.spo2 < 0.85) || v.sbp < 70 || hr < 35 || hr > 150;
    this._alarm(crit, nowMs);
    // airway / breath noise from audio layers
    this._breath(f.audio && f.audio.layers ? f.audio.layers : {}, f.breathing || {});
  }

  _beep(freq, dur, layer) {
    const o = this.ctx.createOscillator(), g = this.ctx.createGain();
    o.type = "sine"; o.frequency.value = freq;
    const t = this.ctx.currentTime;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.5, t + 0.005);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g); g.connect(this.layers[layer] || this.master);
    o.start(t); o.stop(t + dur + 0.02);
  }

  _alarm(on, nowMs) {
    if (on) {
      if (nowMs - (this._lastAlarm || 0) >= 900) { this._lastAlarm = nowMs; this._beep(1100, 0.12, "alarm"); setTimeout(() => this.ctx && this._beep(880, 0.12, "alarm"), 150); }
    }
  }

  _breath(layers, breathing) {
    // maintain a looping filtered-noise source gated by airway layer intensity + breath phase
    if (!this._noise) {
      const buf = this.ctx.createBuffer(1, this.ctx.sampleRate * 2, this.ctx.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      const src = this.ctx.createBufferSource(); src.buffer = buf; src.loop = true;
      const filt = this.ctx.createBiquadFilter(); filt.type = "bandpass"; filt.frequency.value = 500; filt.Q.value = 0.8;
      const g = this.ctx.createGain(); g.gain.value = 0;
      src.connect(filt); filt.connect(g); g.connect(this.layers.breath);
      src.start();
      this._noise = { src, filt, g };
    }
    const snore = layers.snoring || 0, gurgle = layers.gurgling || 0, stridor = layers.stridor || 0;
    const amp = Math.max(snore, gurgle, stridor);
    const phase = breathing.phase != null ? breathing.phase : 0;
    const insp = phase < 0.5 ? 1 : 0.3; // louder on inspiration
    this._noise.g.gain.value = 0.25 * amp * insp;
    this._noise.filt.frequency.value = stridor > 0.2 ? 1600 : gurgle > 0.2 ? 350 : 220;
    this._noise.filt.Q.value = stridor > 0.2 ? 6 : 0.8;
    // moan: brief vowel-ish tone
    const moan = layers.moaning || 0;
    if (moan > 0.4 && Math.random() < 0.01 * moan) this._beep(180 + Math.random() * 60, 0.5, "voice");
  }
}
