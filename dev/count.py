"""Count search work per solver, by injecting counters into the source in
memory (entry files are not modified).

Usage: python dev/count.py p1 p2
"""
import sys

sys.path.insert(0, "dev")
from bench import load_puzzles  # noqa: E402


def load(path):
    src = open(path, "r", encoding="utf-8").read()
    lines = src.splitlines()
    while lines and lines[-1].strip() == "":
        lines.pop()
    if lines and lines[-1].strip() == "main()":
        lines.pop()
    src = "\n".join(lines) + "\n"
    # every assignment attempt gets counted
    src = src.replace(
        "        grid[i] = 49 + BITIDX[b]",
        "        stats['placements'] += 1\n        grid[i] = 49 + BITIDX[b]",
    )
    # a hidden single found and placed
    src = src.replace(
        "                        if not place(cell, hb):",
        "                        stats['hidden'] += 1\n"
        "                        if not place(cell, hb):",
    )
    # value attempts at a branch
    src = src.replace(
        "        for cnt, b in order:\n            ok = place(best, b)",
        "        stats['nodes'] += 1\n"
        "        stats['guesses'] += len(order)\n"
        "        for cnt, b in order:\n            ok = place(best, b)",
    )
    ns = {"stats": {"placements": 0, "hidden": 0, "nodes": 0, "guesses": 0}}
    exec(compile(src, path, "exec"), ns)
    return ns


def run(path, cases):
    ns = load(path)
    solve = ns["_solve"]
    stats = ns["stats"]
    for case in cases:
        for k in stats:
            stats[k] = 0
        ps = load_puzzles(case)
        for p in ps:
            solve(p)
        print(f"  {case}: " + " ".join(f"{k}={stats[k]}" for k in stats))


for name, path in [("v2", ".v2ref/main.py"), ("v6", "main.py")]:
    print(name)
    run(path, sys.argv[1:] or ["p1", "p2"])
