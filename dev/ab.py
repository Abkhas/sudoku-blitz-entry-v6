"""Interleaved A/B timing: v2 and v5 alternate round by round so machine
drift hits both equally.  Times are perf_counter over a full case, in-process.
"""
import statistics
import sys
import time

sys.path.insert(0, "dev")
from bench import load_puzzles, load_solver  # noqa: E402

ROUNDS = 15
SOLVERS = [("v2", ".v2ref/main.py"), ("v5", "main.py")]


def main():
    cases = sys.argv[1:] or ["p1", "p2", "p50"]
    mods = {name: load_solver(path)["_solve"] for name, path in SOLVERS}
    for case in cases:
        ps = load_puzzles(case)
        for f in mods.values():  # warm up
            for p in ps:
                f(p)
        times = {name: [] for name, _ in SOLVERS}
        for _ in range(ROUNDS):
            for name, _ in SOLVERS:
                f = mods[name]
                t0 = time.perf_counter()
                for p in ps:
                    f(p)
                times[name].append((time.perf_counter() - t0) * 1000.0)
        print(f"[{case}] n={len(ps)} rounds={ROUNDS}")
        base = None
        for name, _ in SOLVERS:
            xs = times[name]
            lo, med, hi = min(xs), statistics.median(xs), max(xs)
            if base is None:
                base = med
            print(f"  {name}: min={lo:7.1f} med={med:7.1f} max={hi:7.1f} "
                  f"ms   med/v2={med / base:5.2f}x")
        v2lo = min(times["v2"])
        v5lo = min(times["v5"])
        v2hi = max(times["v2"])
        v5hi = max(times["v5"])
        overlap = not (v5lo > v2hi)
        print(f"  v5 min is {v5lo / v2lo:5.2f}x v2 min; ranges overlap={overlap}")


main()
