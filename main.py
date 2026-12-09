"""Sudoku Blitz entry: a bitmask Sudoku solver.

The program reads one batch file from the input directory and writes the
matching answer file to the output directory.  Standard input and standard
output are never touched.

Each puzzle is solved by one backtracking search:

    init  ->  propagate to fixpoint  ->  branch  ->  propagate again

Propagation has two stages.  The naked-single stage drains a queue of cells
that have been reduced to a single candidate; every placement forward-checks
its 20 peers and queues any peer that drops to one candidate.  The
hidden-single stage sweeps the 27 units for a digit with exactly one place
left in that unit, placing the first one it finds and resuming the sweep at
that unit.  The two stages alternate until a full round places nothing, and
only then does the search branch.

Branching picks the unsolved cell with the fewest candidates (MRV), breaks
ties by degree (how many peers are still unsolved), and tries values
least-constraining first.  The mutable state is snapshotted before the value
loop and restored between attempts.

Every table is built once at import: peers per cell, the 27 units, popcount
for 9-bit candidate masks, and a mask-to-character table.  Nothing is kept
between puzzles except a memo of answers for repeated puzzle strings.

The hot routines take their free variables as default arguments.  That turns
each name into a local (LOAD_FAST) instead of a closure cell (LOAD_DEREF),
which is worth a few percent over the whole batch.
"""

import os

# A grid is 81 cells, one per position in row-major order; a candidate mask
# has one bit per digit, so nine digits fit in a small integer.
CELLS = 81
DIGITS = 9
FULL = 0x1FF
BLANK = 0x2E          # ord(".")
ONE = 0x31            # ord("1")

# POP[mask] is how many digits a candidate mask still allows.
POP = [mask.bit_count() for mask in range(FULL + 1)]

# Cell classification, indexed by cell number.
ROW = [cell // DIGITS for cell in range(CELLS)]
COL = [cell % DIGITS for cell in range(CELLS)]
BOX = [(cell // 27) * 3 + (cell % DIGITS) // 3 for cell in range(CELLS)]


def _build_peers():
    """Return, for each cell, the 20 cells sharing its row, column or box.

    Rows and columns come first, then the box; the cell itself is skipped in
    all three groups so that PEERS[cell] has no self-reference.
    """
    peers = []
    for cell in range(CELLS):
        r, c = ROW[cell], COL[cell]
        group = [r * DIGITS + k for k in range(DIGITS) if k != c]
        group += [k * DIGITS + c for k in range(DIGITS) if k != r]
        band, stack = (r // 3) * 3, (c // 3) * 3
        for dr in range(3):
            for dc in range(3):
                if dr == r % 3 and dc == c % 3:
                    continue
                group.append((band + dr) * DIGITS + stack + dc)
        peers.append(tuple(group))
    return tuple(peers)


def _build_units():
    """Return the 27 units: nine rows, nine columns and nine boxes."""
    units = []
    for r in range(DIGITS):
        units.append(tuple(r * DIGITS + c for c in range(DIGITS)))
    for c in range(DIGITS):
        units.append(tuple(r * DIGITS + c for r in range(DIGITS)))
    for band in range(3):
        for stack in range(3):
            units.append(tuple(
                (band * 3 + dr) * DIGITS + stack * 3 + dc
                for dr in range(3)
                for dc in range(3)
            ))
    return tuple(units)


PEERS = _build_peers()
UNITS = _build_units()

# Digit character for a single-bit mask; 0 stands for "no digit".
CHAR = [0] * (FULL + 1)
for _digit in range(DIGITS):
    CHAR[1 << _digit] = ONE + _digit


def _mask_givens(puz, row_mask, col_mask, box_mask):
    """Fill the row, column and box digit masks from the puzzle's clues.

    Only the clues seed these masks: the solver never needs them again once
    the candidate masks are built, because forward checking works on `cand`.
    """
    for cell in range(CELLS):
        ch = puz[cell]
        if ch != BLANK:
            bit = 1 << (ch - ONE)
            row_mask[ROW[cell]] |= bit
            col_mask[COL[cell]] |= bit
            box_mask[BOX[cell]] |= bit


def _solve(puz):
    """Solve one 81-byte puzzle; return its 81-byte solution, or None."""
    grid = bytearray(puz)       # givens stay in place; blanks stay "."
    cand = [0] * CELLS          # candidate mask per cell, 0 once placed
    row_mask = [0] * DIGITS
    col_mask = [0] * DIGITS
    box_mask = [0] * DIGITS
    _mask_givens(puz, row_mask, col_mask, box_mask)

    uns = []                # unsolved cells, in no particular order
    pos = [-1] * CELLS      # cell -> its index in uns
    stack = []              # naked singles waiting to be placed
    for cell in range(CELLS):
        if grid[cell] == BLANK:
            mask = FULL ^ (row_mask[ROW[cell]]
                           | col_mask[COL[cell]]
                           | box_mask[BOX[cell]])
            cand[cell] = mask
            pos[cell] = len(uns)
            uns.append(cell)
            if mask & (mask - 1) == 0:
                stack.append(cell)

    def place(i, b, cand=cand, grid=grid, pos=pos, uns=uns,
              push=stack.append, PEERS=PEERS, CHAR=CHAR):
        """Assign digit bit `b` to cell `i` and forward-check its peers.

        The cell leaves `uns` by a swap with the last entry, so removal is
        O(1).  Every peer that still allows the digit loses it; a peer left
        with no candidate is a contradiction, and one left with a single
        candidate is queued for the naked-single stage.  Returns False on a
        contradiction, True otherwise.
        """
        grid[i] = CHAR[b]
        cand[i] = 0
        j = pos[i]
        last = uns[-1]
        uns[j] = last
        pos[last] = j
        uns.pop()
        pos[i] = -1
        for p in PEERS[i]:
            cp = cand[p]
            if cp & b:
                cp2 = cp ^ b
                if cp2:
                    cand[p] = cp2
                    if not cp2 & (cp2 - 1):
                        push(p)
                else:
                    return False
        return True

    startbox = [0]

    def hidden_one(units=UNITS, cand=cand, place=place, startbox=startbox):
        """Place one hidden single if any unit has one.

        For a unit, `seen` is the union of its candidates and `twice` holds
        the digits seen in at least two cells, so `seen & ~twice` is exactly
        the set of digits with a single remaining place.  The lowest such
        digit is placed in the cell that holds it.

        The sweep resumes at the unit of the previous hit, because fixing one
        hidden single often exposes another in the same unit.  Any hidden
        single is a forced deduction, so the order of hits does not change
        the solved grid.

        Returns 1 when a digit was placed, 0 when no unit had one, and -1 on
        a contradiction.
        """
        s = startbox[0]
        for k in range(27):
            j = s + k
            if j > 26:
                j -= 27
            unit = units[j]
            seen = 0
            twice = 0
            for cell in unit:
                m = cand[cell]
                if m:
                    twice |= seen & m
                    seen |= m
            hid = seen & ~twice
            if hid:
                hb = hid & -hid
                for cell in unit:
                    if cand[cell] & hb:
                        startbox[0] = j
                        if not place(cell, hb):
                            return -1
                        return 1
        return 0

    def search(POP=POP, PEERS=PEERS, cand=cand, uns=uns, grid=grid, pos=pos,
               place=place, stack=stack, pop=stack.pop,
               hidden_one=hidden_one):
        """Search from the current state; True on a solved grid, False on
        exhaustion.

        The cell scan and the value ordering are written out here rather than
        factored into helpers: they run once per branch node, and the call
        overhead is worth more than the readability on this workload.
        """
        # Propagate to fixpoint: naked singles first, then hidden singles,
        # repeating until a full pass over both stages places nothing.
        while True:
            while stack:
                i = pop()
                m = cand[i]
                if m == 0 or m & (m - 1):
                    continue
                if not place(i, m):
                    return False
            if not uns:
                return True
            h = hidden_one()
            if h == 0:
                break
            if h == -1:
                return False

        # MRV: the unsolved cell with the fewest candidates.  Ties go to the
        # cell with the most unsolved peers (degree).  Counting degree on
        # demand keeps every placement free of per-cell bookkeeping.
        best = -1
        bestn = 10
        bestd = -1
        for i in uns:
            n = POP[cand[i]]
            if n < bestn:
                best = i
                bestn = n
                bestd = -1
            elif n == bestn:
                d = 0
                for p in PEERS[i]:
                    if cand[p]:
                        d += 1
                if d > bestd:
                    best = i
                    bestd = d

        # Least-constraining value: for each candidate digit, count the
        # unsolved peers that still allow it, and try the smallest count
        # first, because that digit removes the least from the rest of the
        # grid.  The list is sorted on (count, bit), which is deterministic.
        m = cand[best]
        order = []
        while m:
            b = m & -m
            m ^= b
            cnt = 0
            for p in PEERS[best]:
                if cand[p] & b:
                    cnt += 1
            order.append((cnt, b))
        order.sort()

        # Snapshot the mutable state once, then restore it before each retry:
        # slice assignment is the cheapest way to put four lists back, and
        # the pending-single stack is simply emptied.
        snap = (grid[:], cand[:], uns[:], pos[:])
        sg, sc, su, sp = snap
        for cnt, b in order:
            ok = place(best, b)
            if ok and search():
                return True
            grid[:] = sg
            cand[:] = sc
            uns[:] = su
            pos[:] = sp
            del stack[:]
        return False

    if search():
        return bytes(grid)
    return None


def _read_batch(path):
    """Read a batch file: a count line, then that many 81-byte puzzles."""
    data = open(path, "rb").read()
    lines = data.split(b"\n")
    total = int(lines[0])
    return [lines[1 + k] for k in range(total)]


def _write_batch(path, answers):
    """Write one answer line per puzzle, each line ending in LF."""
    open(path, "wb").write(b"\n".join(answers) + b"\n")


def main():
    """Solve the batch in the input directory into the output directory."""
    indir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = os.listdir(indir)[0]
    puzzles = _read_batch(indir + "/" + name)

    # A batch may repeat a puzzle; solve each distinct string once.  A grid
    # with no blank is already solved and needs no search.
    memo = {}
    answers = []
    for puz in puzzles:
        sol = memo.get(puz)
        if sol is None:
            if b"." not in puz:
                sol = puz
            else:
                sol = _solve(puz)
            memo[puz] = sol
        answers.append(sol)

    _write_batch(outdir + "/" + name[:-3] + ".out", answers)


main()
