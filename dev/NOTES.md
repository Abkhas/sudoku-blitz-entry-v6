# Development notes — v6

## What changed from v5

Only the propagation policy. v5 branched straight from naked singles; v6 runs
the v2 hidden-single sweep to fixpoint before every branch. The engine around
it — tables, masks, MRV/degree/LCV, forward checking, snapshot/restore — is
v5's.

Kept from v2: the policy itself (`twice |= seen & m; seen |= m`,
`hid = seen & ~twice`, place the first holder of the low bit, per unit, until a
full sweep finds nothing).

Kept from v5: everything else.

## Two changes beyond the literal policy swap

Both are implementation-level, not behavioural; the fixpoint result and the
grid produced are identical.

1. **Rotating sweep start.** `hidden_one` sets `startbox[0]` to the unit of the
   last hit and wraps the 27-unit scan from there. A hidden single in a unit
   frequently exposes another in that same unit, so this finds the next one
   sooner without changing which single gets placed (order within a unit is
   unchanged, and "any hidden single is valid" is what makes the policy
   confluent).

2. **Dropped placement bookkeeping.** v5 kept `rm`/`cm`/`bm` current on every
   placement and restored them from the snapshot. Nothing reads them after the
   candidate masks are built — forward checking goes through `cand` — so they
   are now init-only and out of the snapshot and out of `place`.

Init was also rewritten: `grid = bytearray(puz)` (blanks stay `.`), digit
masks in one pass, candidates in a second, and the second pass tests
`grid[i] == 46` for blanks. That cut init from ~5.0 ms to ~2.35 ms per 88
puzzles. The first attempt kept the v5 `grid[i] == 0` test and mismatched all
153 puzzles; the check is the fix, and it is the one place worth remembering.

## Measurements

Numbers and method are in `README.md`; the short version is p1 0.69, p2 0.38,
p50 0.53 of v2's median, whole-process, alternating within one session.

Methodology worth keeping:

- `time.process_time` on this Windows host is quantised at 15.625 ms — useless
  for 20 ms differences. Everything here is `perf_counter` wall clock.
- One session's absolute times can double from the next (background load), so
  sequential A-then-B sessions prove nothing. `dev/bench_ab.py` alternates the
  two subprocesses per rep; `dev/ab.py`/`dev/quick.py` do the same in-process.
- Spawn cost here is ~38 ms, which dwarfs the solver, so whole-process figures
  subtract a measured null-spawn median.
- Tails are noisy: occasional +30 ms stalls hit either solver at random (null
  spawn alone ranged 34–84 ms). Medians and in-process ranges are the honest
  signal; a single run's max can cross the other solver's min.

## Experiments rejected

- **Resume-unit variants** (`dev/v_row.py`, `v_col.py`, `v_box.py`): resume the
  sweep at the row / column / box containing the last hit instead of its exact
  unit. All correct, all statistically indistinguishable from the same-unit
  version on p1 (67.1 / 60.2 / 59.8 vs 61.1 ms median, host noise ~±7%).
  Same-unit kept: simplest, and no variant was a win.
- **`gc.disable()`** at import (`dev/var_gc.py`): first session suggested 13%,
  repeat gave 2.7% / 1.9% — noise. Not adopted; the stalls are host
  scheduling, not collector pauses.
- **`place` inner-loop rewrites**: XOR-compare (2518 ns) and unconditional
  store (1938 ns) both lose to the current conditional store (1826 ns).
- **`hidden_one` inner-loop rewrites**: listcomp and `map` forms ~1900 ns vs
  1427 ns for the explicit loop.
- **Removing the `if m == 0` early return in init**: the dead cell now reaches
  branching as a zero-candidate cell, MRV picks it, its value list is empty and
  the search fails — same `None`. Verified in the 153-puzzle run.

## Limits

- `mix50.in` / `mix50.ref` from v4 `dev/` do not exist locally and the v4 repo
  is unreachable, so the anti-overfit comparison used the kit's `p50-mixed`
  instead. Flagged in `README.md`.
- Timings are local only; nothing was packaged or submitted.
