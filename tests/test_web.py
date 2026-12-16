"""Web facade (traumasim.io.web.Session) — the contract the Pyodide worker drives (spec 17.2).

These exercise the facade in CPython (no browser): JSON command round-trip, frame/roster/event/
explain projection, the data-driven catalog, waveform chunk continuity and bounds, run-until, and
that driving a world through the facade stays bit-identical to driving the World directly (the
facade adds no physiology and no RNG).
"""
from __future__ import annotations

import json

from traumasim.api import cmd, new_world
from traumasim.io.web import PROTOCOL_VERSION, Session


def _spawn_injure(s: Session) -> None:
    s.submit(json.dumps({"type": "spawn", "params": {"template": "reference_male"}}))
    s.submit(json.dumps({"type": "focus", "patient_id": 1}))
    s.submit(json.dumps({"type": "injure", "patient_id": 1,
                         "params": {"mechanism": "gsw", "at": "thigh_R", "caliber": "762x39",
                                    "dir": [0, 0, 1]}}))


def test_info_and_protocol():
    s = Session(seed=1)
    info = json.loads(s.info())
    assert info["protocol_version"] == PROTOCOL_VERSION
    assert info["seed"] == 1


def test_command_roundtrip_and_roster():
    s = Session(seed=1)
    r = json.loads(s.submit(json.dumps({"type": "spawn", "params": {"template": "adult"}})))
    assert r["status"] == 0
    roster = json.loads(s.roster())
    assert len(roster) == 1
    assert roster[0]["patient_id"] == 1
    assert roster[0]["vitals"]["hr"] > 0


def test_frame_detail_levels():
    s = Session(seed=1)
    _spawn_injure(s)
    s.advance(5.0)
    mini = json.loads(s.frame(1, "mini"))
    full = json.loads(s.frame(1, "full"))
    insp = json.loads(s.frame(1, "inspector"))
    assert "vitals" in mini and "captions" not in mini
    assert "captions" in full and "breathing" in full
    assert "internal" in insp and "internal" not in full


def test_events_cursor_advances():
    s = Session(seed=1)
    _spawn_injure(s)
    first = json.loads(s.events())
    assert any(e["patient_id"] == 1 for e in first)
    # cursor consumed; nothing new until the world changes
    assert json.loads(s.events()) == []
    s.advance(30.0)
    # a bleeding gsw produces threshold-crossing events over time
    assert isinstance(json.loads(s.events()), list)


def test_catalog_is_data_driven():
    s = Session(seed=1)
    cat = json.loads(s.catalog())
    for key in ("templates", "drugs", "interventions", "projectiles", "blades", "regions",
                "mechanisms", "assess_kinds", "routes"):
        assert cat[key], key
    assert "reference_male" in cat["templates"]
    assert "txa" in cat["drugs"]
    assert "tourniquet" in cat["interventions"]
    assert "762x39" in cat["projectiles"]
    assert "thigh_R" in cat["regions"]


def test_geometry_for_scene():
    g = json.loads(Session().geometry())
    assert len(g["hull"]) == 17
    assert len(g["structures"]) > 300
    assert g["aim_points"]
    kinds = {s["kind"] for s in g["structures"]}
    assert {"bone", "vessel", "nerve", "organ", "brain_region", "eye"}.issubset(kinds)
    # every shape is a 7-tuple capsule [x1,y1,z1,x2,y2,z2,r]
    for seg in g["hull"]:
        assert seg["rig"]
        for sh in seg["shapes"]:
            assert len(sh) == 7
    assert any(a["name"] == "thigh_R" or a["name"] == "chest_R" for a in g["aim_points"])


def test_waveforms_bounds_and_continuity():
    s = Session(seed=1)
    _spawn_injure(s)
    s.advance(2.0)
    a = s.waves(1, 64, 250.0)
    assert set(("ecg", "pleth", "capno")).issubset(a.keys())
    for kind, xs in a.items():
        assert len(xs) == 64
        assert all(x == x and abs(x) < 1e6 for x in xs)  # finite
    # pleth is normalized 0..1
    assert all(0.0 <= x <= 1.0 for x in a["pleth"])
    # second chunk continues (phase carried); still finite
    b = s.waves(1, 64, 250.0)
    assert all(x == x for x in b["ecg"])


def test_run_until():
    s = Session(seed=1)
    s.submit(json.dumps({"type": "spawn", "params": {"template": "reference_male"}}))
    s.submit(json.dumps({"type": "focus", "patient_id": 1}))
    r = json.loads(s.run_until(1, "cv.hr", ">", 0.0, 60.0))
    assert r["reached"] is True
    assert r["t"] <= 1.0 + 1e-6


def test_explain_chain():
    s = Session(seed=1)
    _spawn_injure(s)
    s.advance(20.0)
    out = json.loads(s.explain(1, "map"))
    assert out["var"] == "map"
    assert isinstance(out["chain"], list)


def test_facade_matches_direct_world():
    """The facade adds no physiology: driving a World through it is bit-identical to driving the
    World directly the same way. The facade applies each submitted command immediately (apply_due,
    the interactive/REPL path), so the equivalent World path applies them the same way."""
    s = Session(seed=7)
    s.submit(json.dumps({"type": "spawn", "params": {"template": "reference_male"}}))
    s.submit(json.dumps({"type": "injure", "patient_id": 1,
                         "params": {"mechanism": "gsw", "at": "thigh_R", "caliber": "762x39",
                                    "dir": [0, 0, 1]}}))
    s.advance(120.0)

    w = new_world(seed=7)
    w.submit(cmd("spawn", params={"template": "reference_male"}))
    w.apply_due()
    w.submit(cmd("injure", 1, params={"mechanism": "gsw", "at": "thigh_R", "caliber": "762x39",
                                      "dir": [0, 0, 1]}))
    w.apply_due()
    w.advance(120.0)

    assert s.state_hash() == w.state_hash()


def test_facade_deterministic_same_seed():
    """Two sessions, same seed and the same ordered commands, reach the same state hash."""
    def run():
        s = Session(seed=11)
        _spawn_injure(s)
        s.advance(90.0)
        return s.state_hash()
    assert run() == run()
