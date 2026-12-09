#!/usr/bin/env python3
"""Quick interleaved in-process CPU timing of solver variants.

Usage: python dev/quick.py solvers/main.py [more.py ...] [--cases p1,p2] [--reps 9]

Each rep measures every solver back-to-back on the same case, so machine
noise hits all variants. Wall time, interleaved.
"""
import argparse
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench  # noqa: E402
import time  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("solvers", nargs="+")
    ap.add_argument("--cases", default="p1,p2")
    ap.add_argument("--reps", type=int, default=9)
    args = ap.parse_args()
    cases = args.cases.split(",")
    mods = []
    for path in args.solvers:
        ns = bench.load_solver(path)
        mods.append((os.path.basename(path), ns["_solve"]))
    for c in cases:
        ps = bench.load_puzzles(c)
        refs = bench.load_reference(c)
        for _, solve in mods:
            for p in ps:
                solve(p)
        times = {name: [] for name, _ in mods}
        for _ in range(args.reps):
            for name, solve in mods:
                t0 = time.perf_counter()
                outs = [solve(p) for p in ps]
                times[name].append((time.perf_counter() - t0) * 1000.0)
        print(f"[{c}]")
        for name, _ in mods:
            ts = times[name]
            ok = all(o is not None and bytes(o) == r for o, r in zip(outs, refs))
            print(f"  {name:24s} med={statistics.median(ts):6.1f} "
                  f"min={min(ts):6.1f} max={max(ts):6.1f} ok={ok} "
                  f"all={[round(t, 1) for t in ts]}")


if __name__ == "__main__":
    main()
