#!/usr/bin/env python3
"""Local benchmark for the Sudoku Blitz kit, Windows-friendly.

Measures a solver two ways on the exact kit puzzles:

  e2e  - runs `python -P -s <solver>` per batch like the grader (subprocess
         wall time, interpreter start included), N reps.
  inproc - loads the solver module with its trailing main() call stripped and
         times repeated _solve() passes with process_time (pure solver CPU,
         no interpreter start / file I/O).

Usage:
  python dev/bench.py <solver.py> [--cases p1,p2,p50] [--reps 9] [--inproc-reps 7]
"""
import argparse
import os
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(
    ROOT, ".kit", "u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7-kit"
)
INPUT = os.path.join(KIT, "examples", "input")
REF = os.path.join(KIT, "examples", "reference")
PY = sys.executable

CASES = {
    "ex1": "ex1-brief",
    "ex2": "ex2-mixed",
    "p1": "p1-practice",
    "p2": "p2-hard",
    "p50": "p50-mixed",
}


def load_puzzles(case):
    path = os.path.join(INPUT, CASES.get(case, case) + ".in")
    data = open(path, "rb").read()
    lines = data.split(b"\n")
    t = int(lines[0])
    return [lines[1 + k] for k in range(t)]


def load_reference(case):
    path = os.path.join(REF, CASES.get(case, case) + ".out")
    lines = open(path, "rb").read().split(b"\n")
    return [ln for ln in lines if ln]


def load_solver(path):
    src = open(path, "r", encoding="utf-8").read()
    lines = src.splitlines()
    # drop the trailing bare main() call (keeps the module importable)
    while lines and lines[-1].strip() == "":
        lines.pop()
    if lines and lines[-1].strip() == "main()":
        lines.pop()
    ns = {"__name__": "benchmod"}
    exec(compile("\n".join(lines) + "\n", path, "exec"), ns)
    return ns


def run_null(reps):
    """Wall time of a do-nothing entry, same spawn settings: the fixed cost."""
    with tempfile.TemporaryDirectory() as td:
        nullp = os.path.join(td, "null.py")
        open(nullp, "w").write("")
        walls = []
        for _ in range(reps):
            t0 = time.perf_counter()
            subprocess.run(
                [PY, "-P", "-s", nullp],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=td,
            )
            walls.append((time.perf_counter() - t0) * 1000.0)
    return walls


def run_e2e(solver, case, reps):
    case_id = CASES.get(case, case)
    src = os.path.join(INPUT, case_id + ".in")
    with tempfile.TemporaryDirectory() as td:
        ind = os.path.join(td, "in")
        outd = os.path.join(td, "out")
        os.makedirs(ind)
        os.makedirs(outd)
        import shutil
        shutil.copyfile(src, os.path.join(ind, case_id + ".in"))
        env = dict(os.environ)
        env["MAKEFUN_INPUT_DIR"] = ind
        env["MAKEFUN_OUTPUT_DIR"] = outd
        walls = []
        for _ in range(reps):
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
            walls.append(w)
        # correctness, from the leftover output file
        outp = os.path.join(outd, case_id + ".out")
        got = [ln for ln in open(outp, "rb").read().split(b"\n") if ln]
        ref = load_reference(case)
        ok = got == ref
        return walls, ok


def run_inproc(solver, case, reps):
    ns = load_solver(solver)
    solve = ns["_solve"]
    puzzles = load_puzzles(case)
    ref = load_reference(case)
    # warm-up (build any lazy state)
    for p in puzzles:
        solve(p)
    times = []
    for _ in range(reps):
        t0 = time.perf_counter()
        outs = [solve(p) for p in puzzles]
        times.append((time.perf_counter() - t0) * 1000.0)
    ok = all(bytes(o) == r if o is not None else False for o, r in zip(outs, ref))
    # per-puzzle timing (single pass) for the slowest-puzzle picture
    per = []
    for p in puzzles:
        t0 = time.perf_counter()
        solve(p)
        per.append((time.perf_counter() - t0) * 1000.0)
    return times, ok, per


def stats(xs):
    return min(xs), statistics.median(xs), max(xs)


def fmt(name, xs):
    lo, med, hi = stats(xs)
    return f"{name}: min={lo:.1f} med={med:.1f} max={hi:.1f} ms"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("solver")
    ap.add_argument("--cases", default="p1,p2")
    ap.add_argument("--reps", type=int, default=9)
    ap.add_argument("--inproc-reps", type=int, default=7)
    args = ap.parse_args()
    args.solver = os.path.abspath(args.solver)
    cases = args.cases.split(",")
    print(f"solver={args.solver} python={sys.version.split()[0]}")
    nulls = run_null(max(7, args.reps))
    print(f"[null] {fmt('wall', nulls)}")
    for case in cases:
        walls, ok_e = run_e2e(args.solver, case, args.reps)
        net = [w - statistics.median(nulls) for w in walls]
        print(f"[{case}] e2e   {fmt('wall', walls)} net={fmt('wall', net)} match={ok_e}")
        ip, ok_i, per = run_inproc(args.solver, case, args.inproc_reps)
        per_sorted = sorted(per, reverse=True)
        print(f"[{case}] inproc {fmt('cpu ', ip)} match={ok_i} "
              f"top5={[round(x, 2) for x in per_sorted[:5]]} "
              f"sum={sum(per):.1f} n={len(per)}")


if __name__ == "__main__":
    main()
