"""Scenario files (spec 15.4): load, validate, run with assertions, report (L3).

A scenario names a seed, an environment, the patients to spawn (ids 1..n in order), a
timeline of commands and a list of assertions. Assertions make scenarios the validation
suite: `python -m traumasim run scenario.json [--report out.md] [--csv out.csv]`.

Assertion forms (all take `patient` and `variable`):
  {"t": 600, "op": "<", "value": 90}                 value at one time
  {"t": 600, "op": "in", "range": [80, 100]}         inclusive range at one time
  {"t_range": [0, 3600], "op": "in", "range": [..]}  holds at every sample ("mode": "all")
  {"t_range": [120, 600], "op": ">=", "value": 3, "mode": "any"}   holds at some sample
  {"t_range": [60, 3600], "op": "drift", "value": 0.03}   max |v - v(t0)| / |v(t0)|
  {"t": 3000, "op": "increasing", "patients": [1, 2, 3, 4]}   strictly increasing across
      patients; "times": [t1, t2, ...] instead compares one patient across times
Variables are aliases (see VARIABLES) or dotted paths into the patient ("cv.hr",
"metabolic.ischemia_min[leg_L]", list items by region name or integer index).
"""
from __future__ import annotations

import json
import math
import os

from traumasim import api
from traumasim.io.datastore import default_schema_dir
from traumasim.io.validate import validate

OPS = ("<", "<=", ">", ">=", "==", "!=", "in", "out", "drift", "increasing", "decreasing")


def _bleed_rate(p) -> float:
    r = 0.0
    for b in p.bleeds:
        if b.active and b.rate_ml_s > 0.0:
            r += b.rate_ml_s
    return r * 60.0


def _ext_bleed_rate(p) -> float:
    r = 0.0
    for b in p.bleeds:
        if b.active and b.destination == "external" and b.rate_ml_s > 0.0:
            r += b.rate_ml_s
    return r * 60.0


def _blood_volume(p) -> float:
    s = 0.0
    for v in p.cv.vol:
        s += v
    return s


def _loss_frac(p) -> float:
    b = p.blood
    return (b.lost_external_ml + b.lost_internal_ml) / b.initial_ml if b.initial_ml > 0.0 else 0.0


def _core(p) -> float:
    return p.thermal.blood_c


def _brain_function(p) -> float:
    rg = p.neuro.regions
    if not rg:
        return 1.0
    s = 0.0
    for r in rg:
        s += r.function
    return s / len(rg)


VARIABLES = {
    "hr": lambda p: p.cv.hr,
    "sbp": lambda p: p.cv.sbp,
    "dbp": lambda p: p.cv.dbp,
    "map": lambda p: p.cv.map,
    "pulse_pressure": lambda p: p.cv.pulse_pressure,
    "pulsus": lambda p: p.cv.t0.paradox_mmhg,
    "resp_var": lambda p: p.cv.resp_var,
    "shock_index": lambda p: p.cv.hr / p.cv.sbp if p.cv.sbp > 1.0 else 99.0,
    "co": lambda p: p.cv.co,
    "sv": lambda p: p.cv.sv,
    "cvp": lambda p: p.cv.cvp,
    "contractility": lambda p: p.cv.contractility,
    "rhythm": lambda p: float(p.cv.rhythm),
    "rr": lambda p: p.resp.rr,
    "vt": lambda p: p.resp.vt,
    "resp_pattern": lambda p: float(p.resp.pattern),
    "spo2": lambda p: p.resp.spo2,
    "sao2": lambda p: p.resp.sao2,
    "pao2": lambda p: p.resp.pao2,
    "paco2": lambda p: p.resp.paco2,
    "etco2": lambda p: p.resp.etco2,
    "ph": lambda p: p.blood.ph,
    "lactate": lambda p: p.blood.lactate,
    "base_deficit": lambda p: p.blood.base_deficit,
    "hb": lambda p: p.blood.hb,
    "hct": lambda p: p.blood.hct,
    "ica": lambda p: p.blood.ica,
    "k": lambda p: p.blood.k,
    "glucose": lambda p: p.blood.glucose,
    "inr": lambda p: p.coag.inr,
    "core_temp": _core,
    "blood_volume": _blood_volume,
    "blood_loss_frac": _loss_frac,
    "blood_lost_ml": lambda p: p.blood.lost_external_ml + p.blood.lost_internal_ml,
    "bleed_rate": _bleed_rate,
    "external_bleed_rate": _ext_bleed_rate,
    "gcs": lambda p: float(p.neuro.gcs_e + p.neuro.gcs_v + p.neuro.gcs_m),
    "level": lambda p: float(p.neuro.level),
    "consciousness": lambda p: p.neuro.consciousness,
    "status": lambda p: float(p.status),
    "alive": lambda p: 0.0 if p.status == 2 else 1.0,
    "arrested": lambda p: 1.0 if p.status >= 1 else 0.0,
    "symp": lambda p: p.autonomic.symp,
    "tremor": lambda p: p.autonomic.tremor,
    "sweat": lambda p: p.autonomic.sweat_drive,
    "gcs_e": lambda p: float(p.neuro.gcs_e),
    "gcs_v": lambda p: float(p.neuro.gcs_v),
    "gcs_m": lambda p: float(p.neuro.gcs_m),
    "gcs_m_nt": lambda p: 1.0 if p.neuro.gcs_m_nt else 0.0,
    "icp": lambda p: p.neuro.icp,
    "cpp": lambda p: p.neuro.cpp,
    "pupil_l": lambda p: p.neuro.eyes[0].pupil_mm if p.neuro.eyes else 4.0,
    "pupil_r": lambda p: p.neuro.eyes[1].pupil_mm if len(p.neuro.eyes) > 1 else 4.0,
    "pupil_asymmetry": lambda p: abs(p.neuro.eyes[0].pupil_mm - p.neuro.eyes[1].pupil_mm) if len(p.neuro.eyes) > 1 else 0.0,
    "herniation": lambda p: max(p.neuro.hern) if p.neuro.hern else 0.0,
    "brain_function": _brain_function,
    "motor_best": lambda p: max(p.neuro.limb_power) if p.neuro.limb_power else 1.0,
    "motor_arm_L": lambda p: p.neuro.limb_power[0] if p.neuro.limb_power else 1.0,
    "motor_arm_R": lambda p: p.neuro.limb_power[1] if p.neuro.limb_power else 1.0,
    "motor_leg_L": lambda p: p.neuro.limb_power[2] if p.neuro.limb_power else 1.0,
    "motor_leg_R": lambda p: p.neuro.limb_power[3] if p.neuro.limb_power else 1.0,
    "sensory_level": lambda p: float(p.neuro.sensory_level),
    "seizing": lambda p: 1.0 if 2 <= p.neuro.seizure <= 3 else 0.0,
    "seizure_phase": lambda p: float(p.neuro.seizure),
    "seizure_total_s": lambda p: p.neuro.seizure_total_s,
    "shiver": lambda p: p.thermal.shiver,
    "hypothermia_stage": lambda p: float(p.thermal.stage),
    "cooling_rate": lambda p: p.thermal.cooling_rate_c_h,
    "mean_skin_temp": lambda p: p.thermal.mean_skin_c,
    "cold_shock": lambda p: p.resp.cold_shock,
    "arrhythmia_hazard": lambda p: p.cv.arrhythmia_hazard,
    "coag_competence": lambda p: p.coag.competence,
    "myoglobin": lambda p: p.blood.myoglobin,
    "potassium": lambda p: p.blood.k,
    "pain": lambda p: p.pain.perceived,
    "burn_leak": lambda p: p.flags.get("burn_leak", 0.0),
    "burn_tbsa": lambda p: p.flags.get("burn_tbsa", 0.0),
    "resp_depression": lambda p: p.pharm.effects.get("resp_depression", 0.0),
    "analgesia": lambda p: p.pharm.effects.get("analgesia", 0.0),
    "sedation": lambda p: p.pharm.effects.get("sedation", 0.0),
}


def _index(w, seq, key: str):
    if key.lstrip("-").isdigit():
        return seq[int(key)]
    ci = w.data.circ
    if key in ci.region_index and len(seq) == len(ci.regions):
        return seq[ci.region_index[key]]
    if key in ci.index and len(seq) == len(ci.names):
        return seq[ci.index[key]]
    raise KeyError(key)


def resolve(w, p, var: str) -> float:
    """Value of a scenario variable for patient p (alias or dotted path)."""
    f = VARIABLES.get(var)
    if f is not None:
        return float(f(p))
    obj = p
    for part in var.split("."):
        key = ""
        if "[" in part and part.endswith("]"):
            part, key = part[:-1].split("[", 1)
        obj = getattr(obj, part)
        if key:
            if isinstance(obj, dict):
                obj = obj[key]
            else:
                obj = _index(w, obj, key)
    if isinstance(obj, bool):
        return 1.0 if obj else 0.0
    return float(obj)


def load_scenario(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if path.endswith(".yaml") or path.endswith(".yml"):
        try:
            import yaml  # optional (spec 15.4)
        except ImportError:
            raise RuntimeError("YAML scenario needs PyYAML; use JSON") from None
        return yaml.safe_load(text)
    return json.loads(text)


def scenario_schema() -> dict:
    with open(os.path.join(default_schema_dir(), "scenario.schema.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def validate_scenario(sc: dict) -> list[str]:
    errs = validate(sc, scenario_schema())
    for i, a in enumerate(sc.get("assertions", [])):
        if "times" in a:
            if "t" in a or "t_range" in a or "patient" not in a:
                errs.append("$.assertions[%d]: times needs patient and no t or t_range" % i)
        elif ("t" in a) == ("t_range" in a):
            errs.append("$.assertions[%d]: give exactly one of t, t_range" % i)
        op = a.get("op", "")
        if op in ("in", "out") and "range" not in a:
            errs.append("$.assertions[%d]: op %s needs range" % (i, op))
        if op in ("<", "<=", ">", ">=", "==", "!=", "drift") and "value" not in a:
            errs.append("$.assertions[%d]: op %s needs value" % (i, op))
        if op == "drift" and "t_range" not in a:
            errs.append("$.assertions[%d]: drift needs t_range" % i)
        if op in ("increasing", "decreasing") and "patients" not in a and "times" not in a:
            errs.append("$.assertions[%d]: %s needs patients or times" % (i, op))
    return errs


class ScenarioResult:
    __slots__ = ("name", "seed", "rows", "columns", "checks", "passed", "events", "duration")

    def __init__(self) -> None:
        self.name = ""
        self.seed = 0
        self.rows: list[list[float]] = []
        self.columns: list[str] = []
        self.checks: list[dict] = []
        self.passed = True
        self.events: list[str] = []
        self.duration = 0.0


def _cmp(v: float, op: str, a: dict) -> bool:
    if v != v:
        return False
    if op == "in":
        lo, hi = a["range"]
        return lo <= v <= hi
    if op == "out":
        lo, hi = a["range"]
        return v < lo or v > hi
    x = a["value"]
    if op == "<":
        return v < x
    if op == "<=":
        return v <= x
    if op == ">":
        return v > x
    if op == ">=":
        return v >= x
    if op == "==":
        return v == x
    return v != x


def build_world(sc: dict, seed: int | None = None, interactive: bool = False, data=None):
    """World set up from a scenario: config, environment, patients and queued timeline.

    Batch runs are headless with every patient in T2 unless the scenario focuses some;
    an interactive world (REPL) keeps the normal tier defaults."""
    cfg = {} if interactive else {"headless": True, "t0_enabled": False, "default_focus": 0}
    cfg.update(sc.get("config", {}))
    w = api.new_world(int(sc.get("seed", 1) if seed is None else seed), data=data, **cfg)
    env = sc.get("environment", {})
    if env:
        w.submit(api.cmd("set_env", t=0.0, params=dict(env)))
    for i, pd in enumerate(sc.get("patients", [])):
        prm = dict(pd)
        prm["id"] = i + 1
        w.submit(api.cmd("spawn", t=0.0, params=prm))
    for f in sc.get("focus", []):
        w.submit(api.cmd("focus", int(f), t=0.0))
    for item in sc.get("timeline", []):
        c = item["command"]
        prm = dict(c.get("params", {}))
        r = w.submit(api.cmd(c["type"], int(c.get("patient", -1)), t=float(item["t"]), params=prm))
        if r.status != 0:
            raise ValueError("timeline command at t=%s rejected: %s" % (item["t"], r.message))
    return w


def run_scenario(sc: dict, seed: int | None = None, record: list[str] | None = None) -> ScenarioResult:
    errs = validate_scenario(sc)
    if errs:
        raise ValueError("invalid scenario: " + "; ".join(errs))
    res = ScenarioResult()
    res.name = sc.get("name", "")
    res.seed = int(sc.get("seed", 1) if seed is None else seed)
    w = build_world(sc, seed)
    sample = float(sc.get("sample_s", 10.0))
    asserts = sc.get("assertions", [])
    dur = float(sc.get("duration_s", 0.0))
    for a in asserts:
        if "t" in a:
            dur = max(dur, float(a["t"]))
        elif "t_range" in a:
            dur = max(dur, float(a["t_range"][1]))
        for t in a.get("times", []):
            dur = max(dur, float(t))
    res.duration = dur
    # sample times: a regular grid plus every assertion time
    marks = set()
    n = int(math.floor(dur / sample + 1e-9))
    for k in range(n + 1):
        marks.add(round(k * sample, 6))
    for a in asserts:
        if "t" in a:
            marks.add(round(float(a["t"]), 6))
        elif "t_range" in a:
            marks.add(round(float(a["t_range"][0]), 6))
            marks.add(round(float(a["t_range"][1]), 6))
        for t in a.get("times", []):
            marks.add(round(float(t), 6))
    times = sorted(marks)
    pids = list(range(1, len(sc.get("patients", [])) + 1))
    vars_ = list(record or ["hr", "sbp", "map", "rr", "spo2", "lactate", "blood_loss_frac", "level", "status"])
    for a in asserts:
        if a["variable"] not in vars_:
            vars_.append(a["variable"])
    res.columns = ["t", "patient"] + vars_
    # series[(pid, var)] = list of (t, value)
    series: dict[str, list[tuple[float, float]]] = {}
    t_now = 0.0
    for t in times:
        if t > t_now:
            w.advance(t - t_now)
            t_now = t
        elif t == 0.0:
            w.advance(0.01)
            t_now = 0.01
        for pid in pids:
            p = w.patients.get(pid)
            row = [t, float(pid)]
            for v in vars_:
                x = resolve(w, p, v) if p is not None else float("nan")
                row.append(x)
                series.setdefault("%d|%s" % (pid, v), []).append((t, x))
            res.rows.append(row)
    for e in w.event_log.events:
        res.events.append("%8.1f  p%d  %s" % (e.t, e.patient_id, e.text))
    for a in asserts:
        chk = _check(a, series)
        res.checks.append(chk)
        if not chk["ok"]:
            res.passed = False
    return res


def _at(ser: list[tuple[float, float]], t: float) -> float:
    best = None
    for tt, v in ser:
        if best is None or abs(tt - t) < abs(best[0] - t):
            best = (tt, v)
    return best[1] if best is not None else float("nan")


def _check(a: dict, series: dict) -> dict:
    op = a["op"]
    var = a["variable"]
    desc = a.get("description", "")
    out = {"variable": var, "op": op, "description": desc, "ok": False, "observed": ""}
    if op in ("increasing", "decreasing"):
        vals: list[float] = []
        if "patients" in a:
            t = float(a["t"])
            for pid in a["patients"]:
                vals.append(_at(series["%d|%s" % (int(pid), var)], t))
            out["patient"] = a["patients"]
            out["when"] = "t=%g" % t
        else:
            pid = int(a["patient"])
            for t in a["times"]:
                vals.append(_at(series["%d|%s" % (pid, var)], float(t)))
            out["patient"] = pid
            out["when"] = "t=" + ",".join("%g" % float(t) for t in a["times"])
        step = float(a.get("min_step", 0.0))
        ok = True
        for i in range(1, len(vals)):
            d = vals[i] - vals[i - 1]
            if op == "decreasing":
                d = -d
            if not d > step:
                ok = False
        out["ok"] = ok
        out["observed"] = ", ".join("%.3g" % v for v in vals)
        return out
    pid = int(a["patient"])
    out["patient"] = pid
    ser = series["%d|%s" % (pid, var)]
    if "t" in a:
        t = float(a["t"])
        v = _at(ser, t)
        out["when"] = "t=%g" % t
        out["ok"] = _cmp(v, op, a)
        out["observed"] = "%.4g" % v
        return out
    t0, t1 = float(a["t_range"][0]), float(a["t_range"][1])
    out["when"] = "t in [%g, %g]" % (t0, t1)
    win = [(t, v) for (t, v) in ser if t0 - 1e-6 <= t <= t1 + 1e-6]
    if not win:
        out["observed"] = "no samples"
        return out
    if op == "drift":
        ref = win[0][1]
        worst = 0.0
        for _t, v in win:
            d = abs(v - ref) / abs(ref) if ref != 0.0 else abs(v)
            if d > worst:
                worst = d
        out["ok"] = worst < float(a["value"])
        out["observed"] = "max drift %.4f" % worst
        return out
    mode = a.get("mode", "all")
    hits = [t for (t, v) in win if _cmp(v, op, a)]
    if mode == "any":
        out["ok"] = len(hits) > 0
        out["observed"] = ("first at t=%g" % hits[0]) if hits else "never (min %.4g, max %.4g)" % (
            min(v for _t, v in win), max(v for _t, v in win))
    else:
        out["ok"] = len(hits) == len(win)
        bad = [(t, v) for (t, v) in win if not _cmp(v, op, a)]
        out["observed"] = "range %.4g..%.4g" % (min(v for _t, v in win), max(v for _t, v in win))
        if bad:
            out["observed"] += "; fails first at t=%g (%.4g)" % bad[0]
    return out


def report_md(res: ScenarioResult) -> str:
    lines = ["# Scenario: %s" % res.name, "",
             "Seed %d, simulated %.0f s. Result: **%s**." % (res.seed, res.duration, "PASS" if res.passed else "FAIL"),
             "", "TraumaSim is an entertainment/education sandbox, not a clinical training device.", "",
             "| ok | patient | variable | check | when | observed | note |",
             "|---|---|---|---|---|---|---|"]
    for c in res.checks:
        a = c["op"]
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            "yes" if c["ok"] else "NO", c.get("patient", ""), c["variable"], a, c.get("when", ""),
            c["observed"], c["description"]))
    lines.append("")
    lines.append("## Events")
    lines.append("")
    lines.append("```")
    lines.extend(res.events)
    lines.append("```")
    return "\n".join(lines) + "\n"


def write_csv(res: ScenarioResult, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(",".join(res.columns) + "\n")
        for r in res.rows:
            f.write(",".join("%.6g" % x for x in r) + "\n")


def run_cli(path: str, report: str | None, csv: str | None, seed: int | None) -> int:
    sc = load_scenario(path)
    res = run_scenario(sc, seed)
    for c in res.checks:
        print("%-4s p%-8s %-22s %-10s %-22s %s %s" % (
            "ok" if c["ok"] else "FAIL", c.get("patient", ""), c["variable"], c["op"], c.get("when", ""),
            c["observed"], ("- " + c["description"]) if c["description"] else ""))
    print("%s: %s" % (res.name, "PASS" if res.passed else "FAIL"))
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(report_md(res))
    if csv:
        write_csv(res, csv)
    return 0 if res.passed else 1
