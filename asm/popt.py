# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""popt.py: a pin-exact optimizer for assembled pasm programs (fast test branch).

    python3 asm/popt.py asm/programs/i2c_read.pasm         # print the optimized rows
    python3 asm/popt.py --stats                            # rows saved over every program

Every row the engine runs is a time step on the pins, so rows can't be packed or
reordered in time. What can change without moving a single pin edge is which address a
row sits at: two rows that hold the same word and lead to equal rows can be one row. This
is DFA minimisation (partition refinement, Moore / Hopcroft) over the program's rows:

  1. Start with blocks of rows whose words are equal with the jump target masked (for
     jump kinds; for K_LDC0/K_LDC1 the target field is data and stays in the word).
  2. Split blocks until every row in a block has its successors (fall-through and, for
     jumps, the target) in the same blocks.
  3. Keep apart what the fetch rule can tell from its address: a conditional row that
     jumps to itself waits 2 fetch slots less (src/protoemu_engine.v, `need`), so a
     self-jump never merges with a jump elsewhere, and no merge may turn one into the
     other. The error vector rows (.errvec, .errvec.<role>) stay their own block.
  4. Lay the blocks out from the entry (row 0): a row that falls through (K_NEXT, a
     conditional's not-taken path, K_LDC0/1, parity rows) wants its successor next. A
     K_NEXT row whose successor sits elsewhere becomes K_JMP to it: both have one
     successor, so the fetch waits the same (need = 2 slots) and the row's time on the
     pins is unchanged. Any other row whose successor is already placed gets a copy of it.

The rows and their order in time are those of the original program for every input, so
the optimized program drives the same pins on the same clocks. formal/equiv_program.py
checks that on the chip RTL for a bounded number of clocks (original and optimized image
side by side, the same pins and host traffic). What changes: the row numbers, so an
error's latched pc reads as the new number (the map is printed with --map).
"""
import argparse
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import isa  # noqa: E402
import pasm  # noqa: E402

T_LSB, T_W = 31, 8
C_LSB, C_W = 27, 4
TMASK = ((1 << T_W) - 1) << T_LSB
JUMPS = (isa.K_JMP, isa.K_JNZ0, isa.K_JNZ1, isa.K_JF, isa.K_JNF)
CONDS = (isa.K_JNZ0, isa.K_JNZ1, isa.K_JF, isa.K_JNF)
FALLS = (isa.K_NEXT, isa.K_JNZ0, isa.K_JNZ1, isa.K_JF, isa.K_JNF, isa.K_LDC0, isa.K_LDC1,
         isa.K_PARO, isa.K_PARE)


def ctl(w):
    return (w >> C_LSB) & ((1 << C_W) - 1)


def tgt(w):
    return (w >> T_LSB) & ((1 << T_W) - 1)


def set_ctl_tgt(w, c, t):
    w &= ~(((1 << C_W) - 1) << C_LSB) & ~TMASK
    return w | (c << C_LSB) | (t << T_LSB)


def succs(rows, i):
    """(fall-through, jump target) of row i; None where it has none."""
    c = ctl(rows[i])
    ft = i + 1 if c in FALLS and i + 1 < len(rows) else None
    jt = tgt(rows[i]) if c in JUMPS else None
    return ft, jt


def reachable(rows, roots):
    seen, todo = set(), list(roots)
    while todo:
        i = todo.pop()
        if i in seen or i is None or i >= len(rows):
            continue
        seen.add(i)
        todo += [s for s in succs(rows, i) if s is not None]
    return seen


def partition(rows, keep):
    """Blocks of equivalent rows: dict row -> block id. Rows in `keep` stay alone."""
    live = sorted(reachable(rows, [0] + sorted(keep)))

    def sig0(i):
        w = rows[i]
        c = ctl(w)
        if c in JUMPS:
            w &= ~TMASK
        selfj = c in CONDS and tgt(w) == i
        return (w, selfj, ("keep", i) if i in keep else None)

    blk = {}
    ids = {}
    for i in live:
        blk[i] = ids.setdefault(sig0(i), len(ids))
    forced = set()
    while True:
        while True:
            ids = {}
            new = {}
            for i in live:
                ft, jt = succs(rows, i)
                key = (blk[i], blk.get(ft) if ft is not None else None,
                       blk.get(jt) if jt is not None else None,
                       ("alone", i) if i in forced else None)
                new[i] = ids.setdefault(key, len(ids))
            stable = len(set(new.values())) == len(set(blk.values()))
            blk = new
            if stable:
                break
        # a conditional jump elsewhere must not land in its own block (it would become a
        # self-jump, which fetches faster): keep such rows apart and refine again
        bad = {i for i in live if ctl(rows[i]) in CONDS and tgt(rows[i]) != i
               and blk.get(tgt(rows[i])) == blk[i]}
        if not bad - forced:
            return blk
        forced |= bad


def optimize(prog):
    rows = list(prog.rows)
    keep = {prog.errvec} | set(prog.role_errvec.values())
    keep = {k for k in keep if k < len(rows)}
    blk = partition(rows, keep)
    rep = {}                     # block -> first original row (the word we keep)
    for i in sorted(blk):
        rep.setdefault(blk[i], i)

    out, src, addr = [], [], {}  # addr: block -> new row (first placement)
    patches = []                 # (new row, kind, block): targets fixed once all are placed
    newmap = {}                  # original row -> new row it runs as

    def place(b, want_after=None):
        """Emit block b and, while rows fall through, the chain that follows it."""
        while True:
            if len(out) >= 256:
                raise RuntimeError("layout grew past 256 rows")
            i = rep[b]
            n = len(out)
            out.append(rows[i])
            src.append(prog.source[i] if i < len(prog.source) else "")
            addr.setdefault(b, n)
            c = ctl(rows[i])
            ft, jt = succs(rows, i)
            if jt is not None:
                # a self-jump points at its own copy, wherever that copy sits
                patches.append((n, "self" if jt == i else "jt", blk[jt]))
            if ft is None:
                return
            fb = blk[ft]
            if c == isa.K_NEXT and fb in addr:
                patches.append((n, "jmp", fb))   # successor placed: K_NEXT -> K_JMP
                return
            if fb in addr and c != isa.K_NEXT:
                b = fb                           # a fall-through that can't jump: copy
                continue
            b = fb

    order = sorted(set(blk.values()), key=lambda b: rep[b])
    place(blk[0])
    for b in order:
        if b not in addr:
            place(b)
    for n, kind, b in patches:
        if kind == "jmp":
            out[n] = set_ctl_tgt(out[n], isa.K_JMP, addr[b])
        elif kind == "self":
            out[n] = set_ctl_tgt(out[n], ctl(out[n]), n)
        else:
            out[n] = set_ctl_tgt(out[n], ctl(out[n]), addr[b])
    for i in blk:
        newmap[i] = addr[blk[i]]
    return out, src, newmap, addr[blk[prog.errvec]] if prog.errvec in blk else prog.errvec, \
        {r: addr[blk[v]] for r, v in prog.role_errvec.items() if v in blk}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("programs", nargs="*")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--map", action="store_true")
    a = ap.parse_args()
    paths = a.programs or sorted(glob.glob(os.path.join(HERE, "programs", "*.pasm")))
    tot0 = tot1 = 0
    for p in paths:
        prog = pasm.assemble_file(p)
        out, src, m, ev, rev = optimize(prog)
        tot0 += len(prog.rows)
        tot1 += len(out)
        name = os.path.basename(p)
        if a.stats or len(paths) > 1:
            print(f"{name:20s} {len(prog.rows):4d} -> {len(out):4d} rows")
        else:
            for n, (w, s) in enumerate(zip(out, src)):
                print(f"{n:02x}: {w:012x}  ; {s}")
        if a.map:
            print("  map:", " ".join(f"{k}->{v}" for k, v in sorted(m.items())))
    if len(paths) > 1:
        print(f"{'total':20s} {tot0:4d} -> {tot1:4d} rows")


if __name__ == "__main__":
    main()
