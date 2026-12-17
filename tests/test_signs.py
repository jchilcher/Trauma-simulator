"""Signs layer, waveforms, captions, assessment and the causal explainer (spec 14).

Schema and direction-of-effect tests: the frame carries the documented sections and sane
values, waveforms are finite and bounded, captions and assessments reflect state, and the
explainer walks a real causal chain.
"""
import math

from traumasim import api
from traumasim.signs import waveforms as wf
from traumasim.core.enums import Rhythm


def _w(explain=False):
    w = api.new_world(7, headless=True, default_focus=1, explain=explain)
    w.submit(api.cmd("spawn", t=0.0, params={"id": 1, "template": "reference_male"}))
    w.submit(api.cmd("focus", 1, t=0.0))
    w.advance(2.0)
    return w, w.patients[1]


def _femoral(w, t=3.0):
    w.submit(api.cmd("injure", 1, t=t, params={
        "mechanism": "lesion", "type": "vessel",
        "vessel": "superficial_femoral_artery_L", "lumen": 0.85}))


# ---- frame schema ----------------------------------------------------------------------

def test_mini_frame_has_vitals_and_triage():
    w, p = _w()
    f = w.frame(1, "mini")
    for key in ("frame_version", "patient_id", "t", "tier", "status", "vitals", "triage"):
        assert key in f, key
    v = f["vitals"]
    for key in ("hr", "rhythm", "sbp", "dbp", "map", "spo2", "rr", "etco2", "core_temp"):
        assert key in v, key
    assert f["triage"] in ("green", "yellow", "red", "black")


def test_full_frame_has_all_sections():
    w, p = _w()
    f = w.frame(1, "full")
    for key in ("pose", "gcs", "avpu", "consciousness", "pupils", "eyes", "motor",
                "breathing", "skin", "bleeding", "wounds", "devices", "face", "behavior",
                "audio", "captions", "findings"):
        assert key in f, key
    assert f["gcs"]["total"] == 15
    assert 0.0 <= f["pupils"]["left_mm"] <= 9.0
    assert set(f["motor"]["limbs"].keys()) == {"arm_L", "arm_R", "leg_L", "leg_R"}
    assert isinstance(f["captions"], list)


def test_inspector_frame_adds_internal():
    w, p = _w()
    f = w.frame(1, "inspector")
    assert "internal" in f
    for key in ("blood_ph", "lactate", "hb", "icp", "cpp", "pao2", "paco2"):
        assert key in f["internal"], key


def test_hemorrhage_escalates_triage_and_shows_bleeding():
    w, p = _w()
    _femoral(w)
    w.advance(300.0)
    f = w.frame(1, "full")
    assert f["triage"] in ("yellow", "red")
    assert any(b["character"] == "arterial" for b in f["bleeding"])
    assert any(b["rate_ml_min"] > 0.0 for b in f["bleeding"])


# ---- waveforms -------------------------------------------------------------------------

def _finite(seq):
    return all(math.isfinite(x) for x in seq)


def test_waveforms_finite_and_bounded():
    w, p = _w()
    fs = 125.0
    ecg, ph1 = wf.ecg_chunk(p, w, 125, fs, 0.0)
    ecg2, ph2 = wf.ecg_chunk(p, w, 125, fs, ph1)
    assert _finite(ecg) and _finite(ecg2)
    assert max(ecg) > 0.5  # an R wave
    art, _ = wf.art_chunk(p, w, 125, fs, 0.0)
    assert _finite(art)
    assert min(art) > 20.0 and max(art) < 250.0
    pleth, _ = wf.pleth_chunk(p, w, 125, fs, 0.0)
    assert _finite(pleth)
    assert 0.0 <= min(pleth) and max(pleth) <= 1.0
    capno, _ = wf.capno_chunk(p, w, 125, fs, 0.0)
    assert _finite(capno)
    assert max(capno) <= p.resp.etco2 + 1.0


def test_arrest_arterial_is_flat():
    w, p = _w()
    p.cv.rhythm = Rhythm.VF
    p.cv.pumping = False
    art, _ = wf.art_chunk(p, w, 125, 125.0, 0.0)
    assert max(art) - min(art) < 1e-6  # no pulse in VF
    ecg, _ = wf.ecg_chunk(p, w, 125, 125.0, 0.0)
    assert _finite(ecg)  # chaotic but finite


def test_ecg_phase_advances():
    w, p = _w()
    _, ph = wf.ecg_chunk(p, w, 60, 125.0, 0.0)
    assert 0.0 <= ph < 1.0
    assert ph > 0.0  # some HR advanced the phase


# ---- captions --------------------------------------------------------------------------

def test_dyspnea_caption_on_hypoxia():
    w, p = _w()
    w.submit(api.cmd("injure", 1, t=3.0, params={
        "mechanism": "lesion", "type": "pneumothorax", "side": "R", "tension": True, "rate": 0.02}))
    w.advance(220.0)
    caps = w.frame(1, "full")["captions"]
    low = caps[0].lower() if caps else ""
    assert caps and ("breath" in low or "air" in low or "chest" in low)


def test_intubated_patient_is_silent():
    w, p = _w()
    p.resp.protected = True
    p.pain.perceived = 1.0
    p.neuro.gcs_v = 5
    assert w.frame(1, "full")["captions"] == []


# ---- assessment ------------------------------------------------------------------------

def _assess(w, kind):
    before = w.event_log.seq
    w.submit(api.cmd("assess", 1, t=w.t, params={"kind": kind}))
    w.apply_due()
    return [e.text for e in w.event_log.events if e.kind == "assess" and e.seq > before]


def test_assess_kinds_report_findings():
    w, p = _w()
    for kind in ("vitals", "pulses", "cap_refill", "gcs", "penlight", "breath_sounds",
                 "palpation", "oculocephalic"):
        lines = _assess(w, kind)
        assert lines, kind


def test_assess_pulses_lost_in_arrest():
    w, p = _w()
    p.cv.rhythm = Rhythm.ASYSTOLE
    p.cv.pumping = False
    p.cv.sbp = 0.0
    lines = _assess(w, "pulses")
    assert any("absent" in ln for ln in lines)


def test_palpation_imparts_handling():
    w, p = _w()
    w.submit(api.cmd("assess", 1, t=w.t, params={"kind": "palpation"}))
    w.apply_due()
    assert p.handling > 0.0  # a noxious exam disturbs the patient


# ---- causal explainer ------------------------------------------------------------------

def test_explain_cpp_chain_follows_icp_when_raised():
    from traumasim.core.explain import chain
    from traumasim.physio import explainrec
    w, p = _w(explain=True)
    w.advance(5.0)
    # force a raised-ICP state and record
    p.neuro.icp = 42.0
    p.neuro.cpp = p.cv.map - 42.0
    if p.neuro.hem_epidural:
        p.neuro.hem_epidural[1] = 55.0
    explainrec.record(p, w)
    ch = chain(p.explain, "cpp", 4)
    assert any("ICP" in s for s in ch)
    assert any("hematoma" in s for s in ch)


def test_explain_gcs_m_is_multilevel():
    from traumasim.core.explain import chain
    w, p = _w(explain=True)
    w.advance(5.0)
    ch = chain(p.explain, "gcs_m", 4)
    assert len(ch) >= 3  # GCS M -> hemisphere function -> perfusion -> ...
