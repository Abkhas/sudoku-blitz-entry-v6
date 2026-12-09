# Sudoku Blitz — v6 (hybrid)

[![make.fun · u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7](https://make.fun/badge/u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7.svg)](https://make.fun/bounty/u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7)
[![rank](https://make.fun/badge/u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7/Abkhas/sudoku-blitz-entry-v6/rank.svg)](https://make.fun/bounty/u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7)
[![reward](https://make.fun/badge/u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7/Abkhas/sudoku-blitz-entry-v6/reward.svg)](https://make.fun/bounty/u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7)

Built for the [Sudoku Blitz: Fastest Solver Wins bounty on make.fun](https://make.fun/bounty/u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7).

A fast pure-Python Sudoku solver for the Sudoku Blitz kit format. v6 is v5's
search engine with the **v2 hidden-single propagation policy restored**: after
each batch of naked singles, it sweeps the 27 units for hidden singles and
repeats the two stages until neither places anything, then branches.

Python 3.13, standard library only, single file.

## Running

Same contract as every other entry: read one input file from the input
directory, write the matching answer file to the output directory. Never
stdin/stdout.

```sh
MAKEFUN_INPUT_DIR=in MAKEFUN_OUTPUT_DIR=out python -P -s main.py
```

Input file: first line `t`, then `t` lines of 81 characters (`.` = blank).
Output file: `t` solved lines, same basename with `.out`.

## Algorithm

Static tables (built once at import): peers per cell, the 27 units, a popcount
table for 9-bit candidate masks, and a byte table mapping a single-bit mask to
its digit character.

Per puzzle:

1. **Init** — `grid = bytearray(puz)` keeps givens in place; one pass sets the
   row/column/box digit masks, a second pass fills each empty cell's candidate
   mask and queues cells that are already naked singles.
2. **Propagate to fixpoint** — drain the naked-single queue (each placement
   forward-checks its 20 peers and queues any that drop to one candidate), then
   run the hidden-single sweep. A hidden single is found bitwise per unit:
   `twice |= seen & m; seen |= m`, then `hid = seen & ~twice` leaves digits
   with exactly one remaining place. The first hit is placed and the sweep
   restarts at that unit — a hit in a unit often exposes another there.
   Loop until a sweep finds nothing.
3. **Branch** — MRV over the unsolved list; degree (count of live peers)
   breaks ties, computed on demand so nothing needs bookkeeping. Values are
   ordered least-constraining-first by counting peers that still hold each
   bit. State is snapshotted as four slices (`grid`, `cand`, `uns`, `pos`) and
   restored by slice assignment between value attempts.

Nothing is carried between puzzles except the import-time tables; the output
loop memoises repeated puzzle strings.

## Results (local, Python 3.13.17, Windows)

Correctness: the five kit files — `ex1-brief` (1), `ex2-mixed` (3),
`p1-practice` (88), `p2-hard` (11), `p50-mixed` (50) — 153/153 puzzles, and the
written `.out` files are byte-identical to the kit references for both v6 and
the v2 baseline.

Timing method: this host drifts by up to 2x with background load, so every
number below comes from **alternating both solvers inside one session** and
reporting medians. Whole-process figures are subprocess wall time with a
measured null-spawn baseline (~38 ms here) subtracted.

Whole-process, 16 alternating reps per case:

| case | v2 median | v6 median | v6/v2 | faster |
|------|-----------|-----------|-------|--------|
| p1 (88) | 39.6 ms | 27.4 ms | 0.69 | 31% |
| p2 (11) | 33.7 ms | 12.6 ms | 0.38 | 63% |
| p50 (50) | 51.3 ms | 27.2 ms | 0.53 | 47% |

In-process (module loaded, `_solve` only, no spawn), 15 alternating rounds —
here the ranges separate cleanly:

| case | v2 min–max | v6 min–max | median ratio |
|------|-----------|-----------|--------------|
| p1 | 36.4–43.8 | 23.3–31.0 | 0.66 |
| p2 | 25.2–32.9 | 9.0–11.6 | 0.35 |
| p50 | 46.3–76.2 | 21.7–29.1 | 0.51 |

Worst single puzzle (whole run, spawn amortised): 2.1 ms on p1, 3.7 ms on p2,
5.9 ms on p50 — against caps of 600 / 900 / 900 ms. Whole-process wall time is
~65 ms for p1 including interpreter start.

## Anti-overfit set

The intended control was `mix50.in` / `mix50.ref` from the v4 `dev/`
directory. That repository is not reachable (`Repository not found`), so those
files are not on this machine and **the required mix50 run was not performed**.
The kit's own 50-puzzle mixed file (`p50-mixed`, 900 ms cap) stands in: v6 is
correct on it and 47–56% faster than v2 there, so the hidden-single policy
costs nothing on a mixed set. If `mix50` turns up, the check is
`python dev/bench_ab.py main.py .v2ref/main.py --cases mix50`.

## Repo layout

- `main.py` — the entry.
- `dev/bench.py` — single-solver harness (e2e, in-process, per-puzzle).
- `dev/bench_ab.py` — alternating two-solver harness; the one used above.
- `dev/ab.py`, `dev/quick.py` — in-process interleaved comparisons.
- `dev/NOTES.md` — measurements, experiments and what was rejected.

`.kit/` (kit checkout) and `.v2ref/` (v2 baseline) are git-ignored.
