#!/usr/bin/env python3
"""Interleaved whole-process A/B for two solvers.

Separate back-to-back sessions are useless on this host: absolute speed
drifts by 2x with background load, so a solver measured five minutes
after its rival looks faster or slower for reasons unrelated to code.
Here both solvers run alternately inside one session, each as a real
`python -P -s main.py` process on the exact kit input, and the reported
times are subprocess wall time minus a measured null-spawn baseline.

Usage:
  python dev/bench_ab.py main.py .v2ref/main.py --cases p1,p2,p50 --reps 12
"""
import argparse
import os
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench import CASES, INPUT, load_reference, run_null  # noqa: E402

PY = sys.executable


def prep(td, case):
    src = os.path.join(INPUT, CASES.get(case, case) + ".in")
    ind = os.path.join(td, "in")
    outd = os.path.join(td, "out")
    os.makedirs(ind)
    os.makedirs(outd)
    import shutil
    shutil.copyfile(src, os.path.join(ind, CASES.get(case, case) + ".in"))
    env = dict(os.environ)
    env["MAKEFUN_INPUT_DIR"] = ind
    env["MAKEFUN_OUTPUT_DIR"] = outd
    return env, outd


def one(solver, env, outd, case):
    case_id = CASES.get(case, case)
    outp = os.path.join(outd, case_id + ".out")
    if os.path.exists(outp):
        os.remove(outp)
    t0 = time.perf_counter()
    p = subprocess.run(
        [PY, "-P", "-s", solver],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        cwd=os.path.dirname(os.path.abspath(solver)),
        env=env,
    )
    w = (time.perf_counter() - t0) * 1000.0
    if p.returncode != 0:
        raise SystemExit("solver failed: " + p.stderr.decode(errors="replace"))
    got = [ln for ln in open(outp, "rb").read().split(b"\n") if ln]
    return w, got


def fmt(xs):
    return (f"min={min(xs):6.1f} med={statistics.median(xs):6.1f} "
            f"max={max(xs):6.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--cases", default="p1,p2,p50")
    ap.add_argument("--reps", type=int, default=12)
    args = ap.parse_args()
    a, b = os.path.abspath(args.a), os.path.abspath(args.b)

    nulls = run_null(max(7, args.reps))
    nmed = statistics.median(nulls)
    print(f"null spawn: {fmt(nulls)}  (subtracted below)")

    for case in args.cases.split(","):
        ref = load_reference(case)
        with tempfile.TemporaryDirectory() as tda, \
                tempfile.TemporaryDirectory() as tdb:
            enva, outa = prep(tda, case)
            envb, outb = prep(tdb, case)
            # warm both before measuring (page cache, AV first-touch)
            one(a, enva, outa, case)
            one(b, envb, outb, case)
            ta, tb = [], []
            oka = okb = True
            for r in range(args.reps):
                order = ((a, enva, outa, ta), (b, envb, outb, tb))
                if r % 2:
                    order = order[::-1]
                for solver, env, outd, acc in order:
                    w, got = one(solver, env, outd, case)
                    acc.append(w - nmed)
                    if solver is a:
                        oka = oka and got == ref
                    else:
                        okb = okb and got == ref
        print(f"[{case}] A={os.path.basename(os.path.dirname(a)) or a}")
        print(f"  A net: {fmt(ta)}  match={oka}")
        print(f"  B net: {fmt(tb)}  match={okb}")
        med_a, med_b = statistics.median(ta), statistics.median(tb)
        print(f"  A/B median = {med_a / med_b:.3f}  "
              f"({(1 - med_a / med_b) * 100:.1f}% faster)")
        print(f"  ranges disjoint: {max(ta) < min(tb)}")


if __name__ == "__main__":
    main()
