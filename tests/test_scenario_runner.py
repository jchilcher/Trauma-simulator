"""Scenario runner: schema checks, assertion operators, report and CSV output."""
import os

from traumasim.io.scenario import (resolve, run_scenario, validate_scenario, report_md, write_csv,
                                   run_cli)
from traumasim.api import new_world, cmd


def _base():
    return {"name": "t", "seed": 1, "patients": [{"template": "reference_male"}], "sample_s": 5}


def test_schema_rejects_bad_scenarios():
    sc = _base()
    sc["assertions"] = [{"t": 10, "t_range": [0, 5], "patient": 1, "variable": "hr", "op": "<", "value": 1}]
    assert validate_scenario(sc)
    sc["assertions"] = [{"t": 10, "patient": 1, "variable": "hr", "op": "in"}]
    assert any("range" in e for e in validate_scenario(sc))
    sc["assertions"] = [{"t": 10, "patient": 1, "variable": "hr", "op": "~", "value": 1}]
    assert validate_scenario(sc)
    sc = _base()
    sc["bogus"] = 1
    assert validate_scenario(sc)
    del sc["bogus"]
    sc["timeline"] = [{"t": 0, "command": {"type": "nope"}}]
    assert validate_scenario(sc)


def test_operators_and_outputs(tmp_path):
    sc = _base()
    sc["timeline"] = [{"t": 10, "command": {"type": "injure", "patient": 1, "params": {
        "mechanism": "lesion", "type": "controlled_bleed", "volume_ml": 600, "rate_ml_min": 120}}}]
    sc["assertions"] = [
        {"t": 5, "patient": 1, "variable": "blood_lost_ml", "op": "==", "value": 0},
        {"t": 400, "patient": 1, "variable": "blood_lost_ml", "op": "in", "range": [599, 601]},
        {"t_range": [20, 300], "patient": 1, "variable": "bleed_rate", "op": ">", "value": 100, "mode": "any"},
        {"t_range": [0, 400], "patient": 1, "variable": "alive", "op": "==", "value": 1},
        {"patient": 1, "times": [5, 100, 200], "variable": "blood_lost_ml", "op": "increasing"},
        {"t_range": [5, 400], "patient": 1, "variable": "map", "op": "drift", "value": 0.2},
        {"t": 400, "patient": 1, "variable": "cv.hr", "op": ">", "value": 40},
        {"t": 400, "patient": 1, "variable": "metabolic.region_o2[brain]", "op": "<=", "value": 1.0},
        {"t": 400, "patient": 1, "variable": "hr", "op": "<", "value": 0, "description": "deliberately false"},
    ]
    res = run_scenario(sc)
    oks = [c["ok"] for c in res.checks]
    assert oks == [True] * 8 + [False]
    assert not res.passed
    md = report_md(res)
    assert "deliberately false" in md and "not a clinical training device" in md
    path = os.path.join(str(tmp_path), "out.csv")
    write_csv(res, path)
    with open(path) as f:
        head = f.readline().strip().split(",")
    assert head[:2] == ["t", "patient"] and "blood_lost_ml" in head


def test_resolve_paths(data):
    w = new_world(1, data=data)
    w.submit(cmd("spawn", params={"template": "reference_male", "id": 1}))
    w.advance(1.0)
    p = w.patients[1]
    assert resolve(w, p, "hr") == p.cv.hr
    assert resolve(w, p, "cv.vol[aorta]") == p.cv.vol[data.circ.index["aorta"]]
    assert resolve(w, p, "metabolic.ischemia_min[leg_L]") == 0.0
    assert resolve(w, p, "gcs") == 15.0


def test_cli_exit_codes(tmp_path):
    import json
    sc = _base()
    sc["assertions"] = [{"t": 30, "patient": 1, "variable": "spo2", "op": ">", "value": 0.9}]
    path = os.path.join(str(tmp_path), "s.json")
    with open(path, "w") as f:
        json.dump(sc, f)
    rep = os.path.join(str(tmp_path), "r.md")
    assert run_cli(path, rep, None, None) == 0
    assert os.path.exists(rep)
    sc["assertions"][0]["value"] = 1.5
    with open(path, "w") as f:
        json.dump(sc, f)
    assert run_cli(path, None, None, None) == 1


def test_bench_and_batch_run(tmp_path, capsys):
    import json
    from traumasim.io.bench import measure
    from traumasim.io.batch import run_batch
    r = measure(3, 5.0, "T2", True)
    assert r["us_per_patient_step"] > 0.0
    assert set(r["subsystems_us"]) >= {"circulation", "respiration", "metabolism"}
    sc = _base()
    sc["assertions"] = [{"t": 20, "patient": 1, "variable": "spo2", "op": ">", "value": 0.9}]
    path = os.path.join(str(tmp_path), "s.json")
    with open(path, "w") as f:
        json.dump(sc, f)
    out = os.path.join(str(tmp_path), "b.csv")
    assert run_batch(path, 2, True, out) == 0
    with open(out) as f:
        lines = f.read().strip().splitlines()
    assert len(lines) == 3 and lines[1].split(",")[2] == "1"
