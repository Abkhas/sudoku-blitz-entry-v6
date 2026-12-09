"""cProfile the solver on one case.  python dev/prof.py p1"""
import cProfile
import pstats
import sys

sys.path.insert(0, "dev")
from bench import load_puzzles  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else "main.py"
case = sys.argv[2] if len(sys.argv) > 2 else "p1"
src = open(path).read().splitlines()
while src and src[-1].strip() == "":
    src.pop()
if src[-1].strip() == "main()":
    src.pop()
ns = {}
exec(compile("\n".join(src) + "\n", path, "exec"), ns)
solve = ns["_solve"]
puzzles = load_puzzles(case)
for p in puzzles:
    solve(p)
prof = cProfile.Profile()
prof.enable()
for _ in range(3):
    for p in puzzles:
        solve(p)
prof.disable()
pstats.Stats(prof).sort_stats("tottime").print_stats(12)
