"""Sudoku Blitz entry: a bitmask Sudoku solver.

One batch file is read from the input directory, and one answer file is
written to the output directory.  Standard input and standard output are
never used.

Each puzzle is solved by a single backtracking search:

    set up  ->  propagate to fixpoint  ->  pick a cell  ->  propagate again

Propagation alternates two stages.  Naked singles come off a queue: placing
one digit forward-checks the cell's 20 peers, and any peer reduced to a
single candidate joins the queue.  Hidden singles come from a sweep of the
27 units: a digit that still has exactly one possible cell in a unit must go
there, so it is placed at once and the sweep resumes from that unit.  The two
stages repeat until a whole round places nothing; only then does the search
branch.

The branch cell is the unsolved cell with the fewest candidates (MRV), with
ties broken by degree, the count of peers still unsolved.  Its candidates are
tried least-constraining first.  The mutable state is copied once before the
value loop and put back before each retry.

Tables are built at import: peers per cell, the 27 units, a popcount lookup
for nine-bit candidate masks, and a mask-to-character lookup.  Between
puzzles nothing survives except a memo of answers for repeated puzzle lines.

The hot routines bind their free names as default arguments.  That turns each
name into a local load rather than a closure lookup, which is worth a few
percent over a whole batch.
"""

import os

# 81 cells in row-major order; a candidate mask has one bit per digit, so
# nine digits fit in a small integer.
CELLS = 81
DIGITS = 9
FULL = 0x1FF
EMPTY = 0x2E          # ord(".")
DIGIT_BASE = 0x31     # ord("1")

# BITS[mask] counts the digits that a candidate mask still allows.
BITS = [mask.bit_count() for mask in range(FULL + 1)]

# Cell classification, indexed by cell number.
CELL_ROW = [cell // DIGITS for cell in range(CELLS)]
CELL_COL = [cell % DIGITS for cell in range(CELLS)]
CELL_BOX = [(cell // 27) * 3 + (cell % DIGITS) // 3 for cell in range(CELLS)]


def _peer_table():
    """Return, per cell, the 20 cells in its row, column and box.

    Rows and columns are listed first, then the box; the cell itself is left
    out of all three groups, so no entry contains its own index.
    """
    table = []
    for cell in range(CELLS):
        r, c = CELL_ROW[cell], CELL_COL[cell]
        group = [r * DIGITS + k for k in range(DIGITS) if k != c]
        group += [k * DIGITS + c for k in range(DIGITS) if k != r]
        band, stack = (r // 3) * 3, (c // 3) * 3
        for dr in range(3):
            for dc in range(3):
                if dr == r % 3 and dc == c % 3:
                    continue
                group.append((band + dr) * DIGITS + stack + dc)
        table.append(tuple(group))
    return tuple(table)


def _unit_table():
    """Return the 27 units: nine rows, then nine columns, then nine boxes."""
    table = []
    for r in range(DIGITS):
        table.append(tuple(r * DIGITS + c for c in range(DIGITS)))
    for c in range(DIGITS):
        table.append(tuple(r * DIGITS + c for r in range(DIGITS)))
    for band in range(3):
        for stack in range(3):
            table.append(tuple(
                (band * 3 + dr) * DIGITS + stack * 3 + dc
                for dr in range(3)
                for dc in range(3)
            ))
    return tuple(table)


PEERS = _peer_table()
UNITS = _unit_table()

# Character for a single-bit mask; 0 means "no digit".
DIGIT_CHAR = [0] * (FULL + 1)
for _d in range(DIGITS):
    DIGIT_CHAR[1 << _d] = DIGIT_BASE + _d


def _seed_masks(puz, rows, cols, boxes):
    """Mark every clue's digit as used in its row, column and box.

    The clues are needed only to build the candidate masks.  After that the
    search works from candidate masks alone and never consults these three
    tables again.
    """
    for cell in range(CELLS):
        ch = puz[cell]
        if ch != EMPTY:
            bit = 1 << (ch - DIGIT_BASE)
            rows[CELL_ROW[cell]] |= bit
            cols[CELL_COL[cell]] |= bit
            boxes[CELL_BOX[cell]] |= bit


def _solve(puz):
    """Solve one 81-byte puzzle; return its 81-byte solution, or None."""
    board = bytearray(puz)      # clues stay put; blanks stay empty
    allowed = [0] * CELLS       # candidate mask per cell, 0 once placed
    rows = [0] * DIGITS
    cols = [0] * DIGITS
    boxes = [0] * DIGITS
    _seed_masks(puz, rows, cols, boxes)

    open_cells = []         # unsolved cells, in no particular order
    slot = [-1] * CELLS     # cell -> index in open_cells
    queue = []              # cells reduced to a single candidate
    for cell in range(CELLS):
        if board[cell] == EMPTY:
            mask = FULL ^ (rows[CELL_ROW[cell]]
                           | cols[CELL_COL[cell]]
                           | boxes[CELL_BOX[cell]])
            allowed[cell] = mask
            slot[cell] = len(open_cells)
            open_cells.append(cell)
            if mask & (mask - 1) == 0:
                queue.append(cell)

    def assign(i, bit, allowed=allowed, board=board, slot=slot,
               open_cells=open_cells, push=queue.append, PEERS=PEERS,
               DIGIT_CHAR=DIGIT_CHAR):
        """Place digit `bit` at cell `i`, then forward-check its peers.

        The cell leaves open_cells by swapping places with the last entry,
        which keeps removal constant time.  Each peer that still allowed the
        digit loses it: a peer with no candidate left is a contradiction, and
        a peer with just one left joins the queue.  Returns False on a
        contradiction.
        """
        board[i] = DIGIT_CHAR[bit]
        allowed[i] = 0
        j = slot[i]
        last = open_cells[-1]
        open_cells[j] = last
        slot[last] = j
        open_cells.pop()
        slot[i] = -1
        for p in PEERS[i]:
            cp = allowed[p]
            if cp & bit:
                left = cp ^ bit
                if left:
                    allowed[p] = left
                    if not left & (left - 1):
                        push(p)
                else:
                    return False
        return True

    last_unit = [0]

    def hidden_single(units=UNITS, allowed=allowed, assign=assign,
                      last_unit=last_unit):
        """Place one hidden single, if some unit has one.

        In a unit, `seen` unions the candidates of its cells and `twice`
        keeps the digits that appear in at least two cells, so what is left
        in `seen & ~twice` is exactly the digits with one possible cell.  The
        lowest of them is placed where it belongs.

        The sweep restarts at the unit of the previous hit, because a hidden
        single often uncovers another one in the same unit.  Every hidden
        single is forced, so the visiting order cannot change the answer.

        Returns 1 after placing, 0 when nothing is found, and -1 when the
        placement contradicts.
        """
        base = last_unit[0]
        for k in range(27):
            j = base + k
            if j > 26:
                j -= 27
            unit = units[j]
            seen = 0
            twice = 0
            for cell in unit:
                m = allowed[cell]
                if m:
                    twice |= seen & m
                    seen |= m
            hidden = seen & ~twice
            if hidden:
                bit = hidden & -hidden
                for cell in unit:
                    if allowed[cell] & bit:
                        last_unit[0] = j
                        if not assign(cell, bit):
                            return -1
                        return 1
        return 0

    def descend(BITS=BITS, PEERS=PEERS, allowed=allowed,
                open_cells=open_cells, board=board, assign=assign,
                queue=queue, pop=queue.pop, hidden_single=hidden_single):
        """Search from here: True once solved, False when exhausted.

        The cell scan and the value ordering stay written out rather than
        becoming helpers.  They run at every branch node, and on this
        workload the call overhead costs more than the readability buys.
        """
        # Propagate until a whole round of both stages is silent: naked
        # singles to drain the queue, then one hidden-single check.
        while True:
            while queue:
                i = pop()
                m = allowed[i]
                if m == 0 or m & (m - 1):
                    continue
                if not assign(i, m):
                    return False
            if not open_cells:
                return True
            h = hidden_single()
            if h == 0:
                break
            if h == -1:
                return False

        # MRV with degree as the tie-break: fewest candidates wins, and among
        # equals the cell with the most unsolved peers.  Degree is counted on
        # the spot, so placements carry no extra bookkeeping.
        best = -1
        fewest = 10
        degree = -1
        for i in open_cells:
            n = BITS[allowed[i]]
            if n < fewest:
                best = i
                fewest = n
                degree = -1
            elif n == fewest:
                d = 0
                for p in PEERS[i]:
                    if allowed[p]:
                        d += 1
                if d > degree:
                    best = i
                    degree = d

        # Least-constraining value: try the digits that fewer unsolved peers
        # still accept before the rest, since the first attempt then removes
        # the least.  Sorting on (count, bit) keeps the order deterministic.
        m = allowed[best]
        order = []
        while m:
            bit = m & -m
            m ^= bit
            among = 0
            for p in PEERS[best]:
                if allowed[p] & bit:
                    among += 1
            order.append((among, bit))
        order.sort()

        # One snapshot of the mutable state, restored before every retry:
        # slice assignment is the cheapest way to put the lists back, and the
        # queue is simply emptied.
        snap = (board[:], allowed[:], open_cells[:], slot[:])
        sb, sa, so, ss = snap
        for among, bit in order:
            ok = assign(best, bit)
            if ok and descend():
                return True
            board[:] = sb
            allowed[:] = sa
            open_cells[:] = so
            slot[:] = ss
            del queue[:]
        return False

    if descend():
        return bytes(board)
    return None


def _load_batch(path):
    """Read a batch file: a count line, then that many 81-byte puzzles."""
    lines = open(path, "rb").read().split(b"\n")
    count = int(lines[0])
    return [lines[1 + k] for k in range(count)]


def _save_batch(path, answers):
    """Write one answer per line, each line ending in LF."""
    open(path, "wb").write(b"\n".join(answers) + b"\n")


def main():
    """Solve the batch in the input directory into the output directory."""
    indir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = os.listdir(indir)[0]
    puzzles = _load_batch(indir + "/" + name)

    # A batch can repeat a puzzle line, so each distinct line is solved once;
    # a line with no blank is already an answer.
    memo = {}
    answers = []
    for puz in puzzles:
        answer = memo.get(puz)
        if answer is None:
            if b"." not in puz:
                answer = puz
            else:
                answer = _solve(puz)
            memo[puz] = answer
        answers.append(answer)

    _save_batch(outdir + "/" + name[:-3] + ".out", answers)


main()
