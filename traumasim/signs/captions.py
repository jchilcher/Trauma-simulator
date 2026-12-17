"""Speech captions (spec 14.4): what a patient says, from GCS verbal level and content flags.

Pure and RNG-free: the content flags are read from physiology, the dominant one is chosen by
a fixed priority, and a time-based index rotates through the template list so the line varies
without random state. Dyspnea shortens the phrase; airway fluid adds a gurgle; an intubated or
apnoeic patient says nothing. Templates live in data/signs/speech_templates.json.
"""
from __future__ import annotations

ROTATE_S = 6.0


def _pick(seq: list, w) -> str:
    if not seq:
        return ""
    i = int(w.t / ROTATE_S) % len(seq)
    return seq[i]


def _region_word(p) -> str:
    rb = p.pain.top_region
    return rb.replace("_", " ") if rb else "body"


def _flags(p):
    """Active content flags in priority order, each (name, intensity)."""
    cv = p.cv
    r = p.resp
    n = p.neuro
    out = []
    if cv.map < 60.0 and p.autonomic.symp > 0.6 and n.consciousness > 0.4:
        out.append(("doom", (60.0 - cv.map) / 30.0))
    if r.spo2 < 0.92 or r.rr > 26.0:
        out.append(("dyspnea", max((0.92 - r.spo2) * 10.0, (r.rr - 26.0) / 10.0)))
    if p.pain.perceived > 0.35 and p.pain.top_region:
        out.append(("pain", p.pain.perceived))
    if n.sensory_level < 99 or p.pharm.effects.get("paralysis", 0.0) > 0.5:
        out.append(("numbness", 0.8))
    if n.nausea > 0.35:
        out.append(("nausea", n.nausea))
    if p.thermal.shiver > 0.3 or p.thermal.core_c < 35.0:
        out.append(("cold", max(p.thermal.shiver, (37.0 - p.thermal.core_c) / 5.0)))
    if cv.hr > 100.0 and cv.map < 85.0:
        out.append(("thirst", 0.5))
    if n.eyes and (not n.eyes[0].conjugate or n.eyes[0].nystagmus_freq_hz > 0.5):
        out.append(("vision", 0.5))
    return out


def captions(p, w) -> list:
    """Return the caption line(s) for the patient right now (usually one, or none)."""
    r = p.resp
    n = p.neuro
    if r.protected or r.rr <= 0.0 or n.gcs_v <= 1:
        return []
    tpl = w.data.t("signs/speech_templates")
    v = n.gcs_v
    gurgle = (not r.protected) and (r.obs_blood > 0.3 or r.obs_vomit > 0.3)
    line = ""
    if v == 2:
        line = _pick(tpl["v2"], w)
    elif v == 3:
        line = _pick(tpl["v3"], w)
    elif v == 4:
        v4 = tpl["v4"]
        flags = _flags(p)
        if any(f[0] == "pain" for f in flags):
            line = _pick(v4["pain"], w).replace("{region}", _region_word(p))
        elif n.amnesia or n.concussion > 0.3:
            line = _pick(v4["repeat"], w)
        else:
            line = _pick(v4["wrong"], w)
    else:  # v5 (oriented)
        v5 = tpl["v5"]
        flags = _flags(p)
        if not flags:
            line = _pick(v5["calm"], w)
        else:
            # highest-intensity flag wins; priority order breaks ties (stable)
            best = flags[0]
            for f in flags[1:]:
                if f[1] > best[1]:
                    best = f
            name = best[0]
            if name == "pain" and (r.spo2 < 0.92 or r.rr > 26.0):
                tmpl = v5["pain_short"]
            else:
                tmpl = v5.get(name, v5["calm"])
            line = _pick(tmpl, w).replace("{region}", _region_word(p))
    if not line:
        return []
    if gurgle:
        line = line + tpl["gurgle_suffix"]
    return [line]
