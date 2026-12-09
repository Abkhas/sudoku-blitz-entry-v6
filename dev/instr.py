import os
STATS = {'places':0,'rems':0,'hcalls':0,'units':0,'cells':0,'hits':0}

# --- static tables, built once at import ---------------------------------
POP = [i.bit_count() for i in range(512)]
BITIDX = [0] * 512
for _d in range(9):
    BITIDX[1 << _d] = _d

ROW = [i // 9 for i in range(81)]
COL = [i % 9 for i in range(81)]
BOX = [(i // 27) * 3 + (i % 9) // 3 for i in range(81)]

PEERS = []
for _i in range(81):
    _r, _c = ROW[_i], COL[_i]
    _ps = [_r * 9 + _k for _k in range(9) if _k != _c]
    _ps += [_k * 9 + _c for _k in range(9) if _k != _r]
    _br, _bc = (_r // 3) * 3, (_c // 3) * 3
    for _dr in range(3):
        if _dr == _r % 3:
            continue
        for _dc in range(3):
            if _dc == _c % 3:
                continue
            _ps.append((_br + _dr) * 9 + _bc + _dc)
    PEERS.append(tuple(_ps))

UNITS = []
for _r in range(9):
    UNITS.append(tuple(_r * 9 + _c for _c in range(9)))
for _c in range(9):
    UNITS.append(tuple(_r * 9 + _c for _r in range(9)))
for _br in range(3):
    for _bc in range(3):
        UNITS.append(tuple((_br * 3 + _dr) * 9 + _bc * 3 + _dc
                           for _dr in range(3) for _dc in range(3)))

FULL = 0x1FF


def _solve(puz):
    grid = bytearray(81)
    cand = [0] * 81
    rm = [0] * 9
    cm = [0] * 9
    bm = [0] * 9
    for i in range(81):
        ch = puz[i]
        if ch != 46:
            grid[i] = ch
            b = 1 << (ch - 49)
            rm[ROW[i]] |= b
            cm[COL[i]] |= b
            bm[BOX[i]] |= b

    uns = []
    pos = [-1] * 81
    stack = []
    for i in range(81):
        if grid[i] == 0:
            m = FULL ^ (rm[ROW[i]] | cm[COL[i]] | bm[BOX[i]])
            if m == 0:
                return None
            cand[i] = m
            pos[i] = len(uns)
            uns.append(i)
            if m & (m - 1) == 0:
                stack.append(i)

    def place(i, b, cand=cand, grid=grid, pos=pos, uns=uns, stack=stack,
              PEERS=PEERS, BITIDX=BITIDX, ROW=ROW, COL=COL, BOX=BOX):
        STATS['places'] += 1
        # assign i, then forward-check its peers
        grid[i] = 49 + BITIDX[b]
        cand[i] = 0
        rm[ROW[i]] |= b
        cm[COL[i]] |= b
        bm[BOX[i]] |= b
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
                STATS['rems'] += 1
                cand[p] = cp2
                if cp2 == 0:
                    return False
                if cp2 & (cp2 - 1) == 0:
                    stack.append(p)
        return True

    startbox = [0]

    def hidden_one(units=UNITS, cand=cand, place=place, startbox=startbox):
        # Scan units for a hidden single (a digit with exactly one place
        # left in a unit). Bitwise: digits seen once = seen & ~twice.
        # Places the first one found. Returns 1 placed, 0 none, -1 dead.
        # Scanning resumes at the unit of the previous hit, where hidden
        # singles tend to cluster after the intervening placements.
        s = startbox[0]
        STATS['hcalls'] += 1
        for k in range(27):
            j = s + k
            if j >= 27:
                j -= 27
            unit = units[j]
            STATS['units'] += 1
            seen = 0
            twice = 0
            for cell in unit:
                STATS['cells'] += 1
                m = cand[cell]
                if m:
                    twice |= seen & m
                    seen |= m
            hid = seen & ~twice
            if hid:
                hb = hid & -hid
                STATS['hits'] += 1
                for cell in unit:
                    if cand[cell] & hb:
                        startbox[0] = j
                        if not place(cell, hb):
                            return -1
                        return 1
        return 0

    def search(POP=POP, PEERS=PEERS, cand=cand, uns=uns, grid=grid,
               place=place, stack=stack, hidden_one=hidden_one):
        # propagate naked singles, then hidden singles, repeating until
        # neither finds anything (the v2 policy), then branch
        while True:
            while stack:
                i = stack.pop()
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

        # MRV, degree as tie-break; degree is counted on demand so no
        # per-placement bookkeeping is needed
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

        # least-constraining value: fewest peers still holding the bit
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

        # snapshot of the whole state, restored between value attempts
        snap = (grid[:], cand[:], rm[:], cm[:], bm[:], uns[:], pos[:])
        sg, sc, srm, scm, sbm, su, sp = snap
        for cnt, b in order:
            ok = place(best, b)
            if ok and search():
                return True
            grid[:] = sg
            cand[:] = sc
            rm[:] = srm
            cm[:] = scm
            bm[:] = sbm
            uns[:] = su
            pos[:] = sp
            del stack[:]
        return False

    if search():
        return bytes(grid)
    return None


def main():
    indir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = os.listdir(indir)[0]
    data = open(indir + "/" + name, "rb").read()
    lines = data.split(b"\n")
    t = int(lines[0])
    memo = {}
    out = []
    for k in range(t):
        puz = lines[1 + k]
        sol = memo.get(puz)
        if sol is None:
            if b"." not in puz:
                sol = puz
            else:
                sol = _solve(puz)
            memo[puz] = sol
        out.append(sol)
    open(outdir + "/" + name[:-3] + ".out", "wb").write(b"\n".join(out) + b"\n")


main()
