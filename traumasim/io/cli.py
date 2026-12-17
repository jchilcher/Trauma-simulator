"""Command-line entry: python -m traumasim {repl,run,batch,bench}."""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="traumasim",
                                 description="TraumaSim sandbox (entertainment/education only; "
                                             "not medical guidance)")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("repl", help="interactive text game")
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--scenario", default=None)
    rn = sub.add_parser("run", help="run a scenario file with assertions")
    rn.add_argument("scenario")
    rn.add_argument("--report", default=None)
    rn.add_argument("--csv", default=None)
    rn.add_argument("--seed", type=int, default=None)
    b = sub.add_parser("batch", help="batch runs with seed variation")
    b.add_argument("scenario")
    b.add_argument("--runs", type=int, default=10)
    b.add_argument("--vary-seed", action="store_true")
    b.add_argument("--out", default="batch.csv")
    bn = sub.add_parser("bench", help="micro-benchmarks")
    bn.add_argument("--patients", type=int, default=50)
    bn.add_argument("--seconds", type=float, default=60.0)
    args = ap.parse_args(argv)
    if args.cmd == "repl" or args.cmd is None:
        from traumasim.io.repl import run_repl
        return run_repl(getattr(args, "seed", 1), getattr(args, "scenario", None))
    if args.cmd == "run":
        from traumasim.io.scenario import run_cli
        return run_cli(args.scenario, args.report, args.csv, args.seed)
    if args.cmd == "batch":
        from traumasim.io.batch import run_batch
        return run_batch(args.scenario, args.runs, args.vary_seed, args.out)
    if args.cmd == "bench":
        from traumasim.io.bench import run_bench
        return run_bench(args.patients, args.seconds)
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
