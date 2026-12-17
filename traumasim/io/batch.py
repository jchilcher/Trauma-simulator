"""Batch runs of one scenario (spec 15.5): per-run assertion results to CSV plus a
summary of pass rates and of the observed values (L3)."""
from __future__ import annotations

import math

from traumasim.io.scenario import load_scenario, run_scenario


def _num(s: str) -> float:
    try:
        return float(s.split()[0].split(",")[0])
    except (ValueError, IndexError):
        return float("nan")


def run_batch(path: str, runs: int, vary_seed: bool, out: str) -> int:
    sc = load_scenario(path)
    base = int(sc.get("seed", 1))
    rows = []
    labels: list[str] = []
    for i in range(runs):
        seed = base + i if vary_seed else base
        res = run_scenario(sc, seed)
        if not labels:
            labels = ["%d:%s%s" % (k, c["variable"], c["op"]) for k, c in enumerate(res.checks)]
        rows.append((i, seed, res.passed, [c["ok"] for c in res.checks], [c["observed"] for c in res.checks]))
        print("run %3d seed %6d %s" % (i, seed, "PASS" if res.passed else "FAIL"))
    with open(out, "w", encoding="utf-8") as f:
        f.write("run,seed,passed," + ",".join(labels) + "," + ",".join("obs " + x for x in labels) + "\n")
        for i, seed, ok, oks, obs in rows:
            f.write("%d,%d,%d," % (i, seed, 1 if ok else 0) + ",".join("1" if x else "0" for x in oks) + ","
                    + ",".join('"%s"' % o.replace('"', "'") for o in obs) + "\n")
    print("\n%d runs, %d passed" % (runs, sum(1 for r in rows if r[2])))
    for k, lab in enumerate(labels):
        vals = [_num(r[4][k]) for r in rows]
        vals = [v for v in vals if not math.isnan(v)]
        rate = sum(1 for r in rows if r[3][k]) / len(rows)
        if vals:
            m = sum(vals) / len(vals)
            sd = math.sqrt(sum((v - m) ** 2 for v in vals) / len(vals))
            print("  %-40s pass %5.1f%%  observed mean %.4g sd %.3g min %.4g max %.4g" % (
                lab, 100.0 * rate, m, sd, min(vals), max(vals)))
        else:
            print("  %-40s pass %5.1f%%" % (lab, 100.0 * rate))
    print("wrote %s" % out)
    return 0
