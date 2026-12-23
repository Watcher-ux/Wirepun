# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""plan.py: can two protocol programs send their messages over one shared wire at the same moment?

It reads two ordinary .pasm programs. The rows already say who drives each wire, when the other
side looks at it, and what it must see. From that it
  1. unrolls one message of each program, with every data bit kept as an unknown;
  2. turns it into steps on a grid of short time slots: what each wire must show in a slot, or
     that nobody is looking at it;
  3. searches every way to slide the two step lists past each other so that the shared wire never
     has to show two things in one slot.
The result is a plan that holds for every byte, or the rows that clash. Nothing about UART, SPI or
I2C is built in. What it can't read out of a program, it refuses (class Cannot says why)."""
import collections
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "asm"))
import isa   # noqa: E402
import pasm  # noqa: E402

A, B = isa.A, isa.B
NOP, C1, DAT = isa.NOP, isa.C1, isa.DAT
EDGE, FULL, HALF, TRACK = isa.O_EDGE, isa.O_FULL, isa.O_HALF, isa.O_TRACK
PAR = (isa.K_PARO, isa.K_PARE)
WIRES = 4                # pads that engines of both memory blocks can share
STATES = 2000000         # search size after which the tool gives up (which is not a refusal)


class Cannot(Exception):
    """The two can't share a wire, or a program does something the tool can't plan around."""


class TooLong(Cannot):
    """More messages than fit the byte FIFOs: try fewer."""


class GaveUp(Exception):
    """No answer: the search was cut short. Never to be read as a refusal."""


# req: {wire: value} the wire must show: 0, 1, a data bit, or '?' (the other device may hold it low).
# A wire that isn't in req is free. exact: lasts exactly min slots, else min or more.
# drv: who drives each wire. cap: wires on which the talker reads the other device in this step.
Step = collections.namedtuple("Step", "req min exact row drv cap busy", defaults=(None,))


def fields(word):
    f = {name: word >> lsb & ((1 << width) - 1) for name, lsb, width in isa.FIELDS}
    f["ops"] = [(word >> 3 * i & 3, word >> (3 * i + 2) & 1) for i in range(isa.NLANES)]
    return f


def settings(text):
    """The '; prove: key=value' line that formal/prove_program.py also reads."""
    return dict(kv.partition("=")[::2] for line in re.findall(r"^\s*;\s*prove:\s*(.*)$", text, re.M)
                for kv in line.split())


class Program:
    """A .pasm program and the name of the lane it shares. Everything else is worked out here."""

    def __init__(self, path, share, name=None):
        self.path = path
        with open(path) as f:
            self.text = f.read()
        self.name = name or os.path.splitext(os.path.basename(path))[0]
        self.prog = pasm.assemble(self.text)
        self.rows = [fields(w) for w in self.prog.rows]
        self.lsb = self.prog.lsb_first
        used = [i for i in range(isa.NLANES)
                if any(r["ops"][i][0] != NOP or (r["sync_edge"] and r["sync_lane"] == i) for r in self.rows)]
        self.used = used
        if share not in self.prog.lanes or self.prog.lanes.index(share) not in used:
            raise Cannot("%s has no lane called %s; its lanes are %s" % (self.name, share, ", ".join(self.lane(i) for i in used)))
        self.share = self.prog.lanes.index(share)
        self.host_coding()
        self.message()
        self.facts()

    def lane(self, i):
        return self.prog.lanes[i]

    def label(self, pc):
        return re.sub(r"\s+", " ", self.prog.source[pc].split(";")[0].strip())

    def host_coding(self):
        st = settings(self.text)
        if int(st.get("reg15", "0"), 0) or int(st.get("inv", "0"), 16):
            raise Cannot("%s relies on line coding set by the host (NRZI, stuffing or inverted pins), so its rows don't say what the wire shows" % self.name)

    def can_follow(self, pc):
        """Refuse a row on the message's way that the tool can't plan around. (Rows only reached after
        an error don't matter.)"""
        r = self.rows[pc]
        if r["crc"] or r["crcout"] or r["crcchk"]:
            raise Cannot('%s: row "%s" uses the CRC unit, which a plan can\'t follow bit by bit' % (self.name, self.label(pc)))
        if r["ctl"] in (isa.K_JF, isa.K_JNF):
            raise Cannot('%s: row "%s" branches on what it hears, so its timing isn\'t known in advance' % (self.name, self.label(pc)))
        if r["towner"] == B:
            raise Cannot('%s: in row "%s" the other device keeps the time, so the talker can\'t choose the moments' % (self.name, self.label(pc)))

    # one message, row by row ------------------------------------------------------------------
    def run(self, nbytes):
        """Follow the talker from the row where it waits for a message until it is back there.
        Data bits are symbols: ('A' or 'B', byte, bit). Returns the rows, or None if nbytes isn't a
        whole number of messages."""
        loads = any(r["fifo"] == isa.F_LD_A for r in self.rows)
        pc, cnt, lvl = 0, [0, 0], {}
        while loads and self.rows[pc]["fifo"] != isa.F_LD_A:      # one-time rows before the first wait
            for i, (op, _) in enumerate(self.rows[pc]["ops"]):
                if op not in (NOP, DAT):
                    lvl[i] = int(op == C1)
            self.can_follow(pc)
            pc = self.step(pc, cnt)
            if pc == 0:
                raise Cannot("%s never waits for a message" % self.name)
        home = pc
        byte, bit, left = {A: -1 if loads else 0, B: -1}, {A: 0, B: 0}, nbytes
        since = {A: [], B: []}                                     # bits in the parity so far
        sr = {A: [None] * 8, B: [None] * 8}                        # what each side has shifted in
        inst, stores, taken = [], {A: [], B: []}, {A: 0, B: 0}     # taken: bits shifted in so far
        for _ in range(6000):
            r = self.rows[pc]
            self.can_follow(pc)
            if inst and pc == home and (left == 0 or not loads):
                inst.append((pc, r, {}))
                return inst, stores, byte[B] + 1, lvl
            ops = {}
            for i, (op, own) in enumerate(r["ops"]):
                if op == NOP:
                    continue
                if op != DAT:
                    ops[i] = (int(op == C1), own)
                elif r["ctl"] in PAR:
                    ops[i] = (("P", "AB"[own], tuple(since[own]), int(r["ctl"] == isa.K_PARO)), own)
                else:
                    if bit[own] > 7 and r["shift"]:
                        raise Cannot('%s: row "%s" sends more than 8 bits from one byte' % (self.name, self.label(pc)))
                    known = own == B or bit[own] < 8                # after its last bit the talker's lane shows nothing of use
                    ops[i] = (("AB"[own], byte[own], bit[own]) if known else None, own)
            inst.append((pc, r, ops))
            if r["shift"] and r["ctl"] not in PAR:
                for p in (A, B):
                    if any(op == DAT and own == p for op, own in r["ops"]):
                        s = ("AB"[p], byte[p], bit[p])
                        sr[p] = sr[p][1:] + [s] if self.lsb else [s] + sr[p][:-1]
                        since[p].append(s)
                        bit[p] += 1; taken[p] += 1
            if r["ctl"] in (isa.K_LDC0, isa.K_LDC1):
                since = {A: [], B: []}
            if r["fifo"] == isa.F_LD_A:
                if left == 0:
                    return None                                    # wants more bytes in mid-message
                left -= 1
                byte[A] += 1; bit[A] = 0; since[A] = []
            if r["fifo"] == isa.F_LD_B:
                byte[B] += 1; bit[B] = 0; since[B] = []
            for p, op in ((A, isa.F_ST_A), (B, isa.F_ST_B)):
                if r["fifo"] == op or (p == A and r["sta"]):
                    stores[p].append((list(sr[p]), taken[p]))
                    if p == A and not loads:                       # a receive-only program: its stores mark the bytes
                        byte[A] += 1; bit[A] = 0
            if r["ctl"] == isa.K_HALT:
                raise Cannot("%s stops after one message (halt)" % self.name)
            pc = self.step(pc, cnt)
        return None

    def step(self, pc, cnt):
        r = self.rows[pc]
        k, t = r["ctl"], r["target"]
        if k == isa.K_JMP:
            return t
        if k in (isa.K_JNZ0, isa.K_JNZ1):
            cnt[k - isa.K_JNZ0] -= 1
            return t if cnt[k - isa.K_JNZ0] else pc + 1
        if k in (isa.K_LDC0, isa.K_LDC1):
            cnt[k - isa.K_LDC0] = t
        if pc + 1 >= len(self.rows):
            raise Cannot("%s runs off its last row" % self.name)
        return pc + 1

    def message(self):
        loads = any(r["fifo"] == isa.F_LD_A for r in self.rows)
        for n in range(1, 17) if loads else (0,):
            if self.run(n):
                self.per_message = n
                return
        raise Cannot("%s doesn't return to the row where it waits after a message of up to 16 bytes" % self.name)

    # what the rows say about the wires ----------------------------------------------------------
    def facts(self):
        """The clock lanes, the lane whose edges mean START or STOP, and the row lengths."""
        inst = self.run(self.per_message)[0]
        syncs = [(r["sync_lane"], r) for _, r, _ in inst if r["sync_edge"]]
        data = {i for _, _, ops in inst for i, (v, _) in ops.items() if isinstance(v, tuple)}
        start = next((r for _, r in syncs if r["nowdt"]), None)
        waits = {i for i, r in syncs if r["omode"] == EDGE or not (r["nowdt"] or r["omode"] == TRACK)}
        self.start = start["sync_lane"] if start else None
        # a message start seen on a data lane while a clock lane stands still: that lane may then
        # never move in that clock phase, or listeners would see a START or STOP
        self.steady = []
        if start and start["omode"] == EDGE and self.start in data and waits - {self.start}:
            lvl = {}
            for _, r, ops in inst:
                lvl.update({i: v for i, (v, _) in ops.items()})
                if r is start:
                    break
            self.steady = [(self.start, c, lvl.get(c, 1)) for c in waits - data]
            waits = waits - {self.start}
        self.clocks = waits
        P = {k: self.prog.periods.get("P%d" % k, self.prog.periods.get("P0", 0)) + 1 for k in range(3)}
        self.nominal = P
        timed = {r["tsel"] for _, r, ops in inst if r["omode"] != EDGE and (ops or r["sync_edge"])}
        if 3 in timed:
            raise Cannot("%s has a listener that times a row of 3 clocks (t=1)" % self.name)
        self.timed = timed                                         # periods the listener counts by itself
        wire = {r["tsel"] for _, r, ops in inst if ops and r["tsel"] != 3}
        self.unit = min([P[k] for k in (timed or wire)] or [1])    # the shortest row, in its own clocks

    def dur(self, tsel, fine):
        """Slots a row lasts when the shortest one lasts `fine` slots."""
        if tsel == 3:
            return 1
        d = self.nominal[tsel] * fine / self.unit
        if tsel in self.timed:
            if abs(round(d) - d) > 0.02 * d:
                raise Cannot("%s: its periods don't fall on a grid of %d slots" % (self.name, fine))
            return round(d)
        return max(1, math.ceil(d - 1e-9))


class Message:
    """`count` messages of a program, as steps on the slot grid."""

    def __init__(self, program, wires, count, fine, half):
        self.p, self.wires, self.count, self.fine, self.half = program, wires, count, fine, half
        r = program.run(program.per_message * count)
        if r is None:
            raise Cannot("%s: %d messages don't end where they should" % (program.name, count))
        self.inst, self.stores, self.reply_bytes, self.before = r
        self.nbytes = 1 + max([v[1] for _, _, ops in self.inst for v, _ in ops.values()
                               if isinstance(v, tuple) and v[0] == "A"], default=-1)
        if max(self.nbytes, self.reply_bytes) > 16:
            raise TooLong("%s: a message of more than 16 bytes doesn't fit the engine's FIFO" % program.name)
        self.steps = self.build()

    def build(self):
        p, inst, n = self.p, self.inst, len(self.inst)
        lanes, half = p.used, self.half
        lvl, own = {i: self.before.get(i, 1) for i in lanes}, {i: A for i in lanes}
        if not any(i in inst[0][2] for i in lanes) and not self.before:   # no levels given: those a message leaves
            for _, _, ops in inst:
                lvl.update({i: v for i, (v, o) in ops.items() if v in (0, 1) and o == A})
        lvl.update({i: v for i, (v, _) in inst[0][2].items()})
        look = lambda d: (int(math.floor(d / 2 - half)), int(math.ceil(d / 2 + half)))
        out, busy = [], None                                      # busy: rows the listener gets through since the last edge
        for q, (pc, r, ops) in enumerate(inst):
            old, oown = dict(lvl), dict(own)
            for i, (v, o) in ops.items():
                lvl[i], own[i] = v, o
            sl, om = r["sync_lane"], r["omode"]
            edge = bool(r["sync_edge"])
            had = busy
            if edge or om != EDGE and ops:
                busy = 0 if edge and om == EDGE else None
            elif busy is not None:
                busy += 1

            def add(req, mn, exact, cap=()):
                full = {i: lvl[i] for i in lanes if i != p.share and own[i] == A}   # only the shared wire can be borrowed
                full.update(req)
                out.append(Step({i: v for i, v in full.items() if v is not None}, mn, exact, pc, dict(own), tuple(cap)))
            if q in (0, n - 1) or pc == inst[0][0]:                # between messages
                add({i: lvl[i] for i in lanes if i in p.clocks or i == p.start}, 1, False)
                continue
            if not ops and not edge:
                continue                                           # bookkeeping: no wire changes
            nxt = next((x for x in inst[q + 1:] if x[2] or x[1]["sync_edge"]), None)
            reads = [i for i, (v, o) in ops.items() if o == B and (r["shift"] or v in (0, 1) or v and v[0] == "P")]
            if om != EDGE:                                         # the listener times this row by itself
                d = p.dur(r["tsel"], self.fine)
                lo, hi = look(d)
                for t in range(d):
                    q_ = {i: lvl[i] for i in p.clocks if i in lanes}
                    looking = lo <= t < hi or om == HALF and t >= lo
                    for i, (v, o) in ops.items():
                        # an edge must last long enough for a 16x sampler to see it
                        if looking or o == B or edge and i == sl and (t * 10 < self.fine or om == TRACK):
                            q_[i] = v
                    if nxt and nxt[1]["sync_edge"] and t >= d - half and nxt[1]["sync_lane"] in lanes:
                        q_.setdefault(nxt[1]["sync_lane"], lvl[nxt[1]["sync_lane"]])   # an early listener already waits for the next edge
                    add(q_, 1, True, reads if t == d // 2 else ())
                continue
            first, rest = {}, {}
            for i in lanes:
                if i in p.clocks:
                    first[i] = rest[i] = lvl[i]
                elif own[i] == B:                                  # the other device has the lane
                    first[i], rest[i] = lvl[i], (lvl[i] if i in ops else "?")
            for i in lanes:
                if own[i] == A and nxt and i in nxt[2] and nxt[2][i][1] == B and i not in ops:
                    rest[i] = "?"                                  # it may take the lane early
                if own[i] == A and oown[i] == B:
                    first[i] = "?"                                 # or let go late
            if edge:
                for i, (v, o) in ops.items():                      # what the listener samples at the edge
                    if r["shift"] or not isinstance(v, tuple) or v[0] == "P" or o == B:
                        first[i] = v
            for d, ck, level in p.steady:
                if lvl[ck] == level:
                    first[d] = rest[d] = lvl[d]
                elif old[ck] == level:
                    first[d] = old[d]
            add(first, 1, True, reads if edge else ())
            if edge:
                out[-1] = out[-1]._replace(busy=had or 0)
            add(rest, max(p.dur(r["tsel"], self.fine) - 1, 0), False)
        return self.setup(out)

    def setup(self, steps):
        """What is sampled at an edge must already be there one slot earlier."""
        p, out = self.p, []
        for k, s in enumerate(steps):
            out.append(s)
            t = steps[k + 1] if k + 1 < len(steps) else None
            if t and t.exact and not s.exact and s.row != t.row:
                r = p.rows[t.row]
                if r["sync_edge"] and r["omode"] == EDGE:
                    idle = s.row == self.inst[0][0]
                    x = {i: v for i, v in t.req.items() if i != r["sync_lane"] and not (idle and (i in p.clocks or i != p.share))
                         and s.req.get(i) != v and (s.req.get(i) in (None, "?"))}
                    if x:
                        out.append(Step({**s.req, **x}, 1, True, s.row, s.drv, ()))
        w = self.wires
        return [s._replace(req={w[i]: v for i, v in s.req.items()}, drv={w[i]: o for i, o in s.drv.items()},
                           cap=tuple(w[i] for i in s.cap)) for s in out]


def clash(a, b):
    """Two demands on one wire. '?': the other device may be holding it low, so only a 0 is safe."""
    for w, v in a.req.items():
        u = b.req.get(w)
        if u is None or (v, u) in ((0, 0), (1, 1), ("?", 0), (0, "?")):
            continue
        return w, v, u
    return None


def search(m, n):
    """Breadth first over (step and slots spent in it) of both messages: the shortest plan there is.
    Both start and end waiting, and neither may finish before the other has begun."""
    P, Q = m.steps, n.steps
    NP, NQ = len(P) - 1, len(Q) - 1

    def moves(S, i, t, last):
        if i == last:
            return [(i, t)]
        s, r = S[i], []
        if t >= s.min:
            k = i + 1
            while k < len(S):
                r.append((k, 1))
                if S[k].min or S[k].exact:
                    break
                k += 1                                             # a stretch that may be left out
        if not s.exact or t < s.min:
            r.append((i, min(t + 1, max(s.min, 1))))
        return r
    start = (0, 1, 0, 1)
    c = clash(P[0], Q[0])
    if c:
        return None, (0, c, P[0], Q[0])
    parent, todo, best, bad = {start: None}, collections.deque([start]), (-1, None, None, None), {}
    while todo:
        x = todo.popleft()
        i, ti, j, tj = x
        if i == NP and j == NQ:
            path = []
            while x:
                path.append((x[0], x[2]))
                x = parent[x]
            return path[::-1], None
        mq = moves(Q, j, tj, NQ)
        for a, ta in moves(P, i, ti, NP):
            for b, tb in mq:
                y = (a, ta, b, tb)
                if y in parent or (a == NP and b == 0) or (b == NQ and a == 0):
                    continue
                k = (a, b)
                if k not in bad:
                    bad[k] = clash(P[a], Q[b])
                if bad[k]:
                    far = a / NP + b / NQ if a and b else 0
                    if far > best[0]:
                        best = (far, bad[k], P[a], Q[b])
                    continue
                parent[y] = x
                todo.append(y)
        if len(parent) > STATES:
            raise GaveUp("the search grew past %d positions" % STATES)
    return None, best


def wires_for(p, q):
    """Lane -> wire name for both programs: 'line' is shared, every other lane gets its own wire."""
    names, seen = [{}, {}], {"line"}
    for k, x in enumerate((p, q)):
        for i in x.used:
            w = "line" if i == x.share else x.lane(i)
            if w != "line":
                while w in seen:
                    w += "2"
                seen.add(w)
            names[k][i] = w
    if len(seen) > WIRES:
        raise Cannot("together they need %d wires (%s); the chip's engines share %d" % (len(seen), ", ".join(sorted(seen)), WIRES))
    return names


class Plan:
    """The first plan found for two programs. m, n: the two messages; path: a pair of steps a slot."""

    def __init__(self, m, n, path):
        self.m, self.n, self.path = m, n, path
        self.wires = sorted(set(m.wires.values()) | set(n.wires.values()))

    def picture(self):
        out = []
        for w in self.wires:
            s = ""
            for i, j in self.path:
                u, v = self.m.steps[i].req.get(w), self.n.steps[j].req.get(w)
                x = u if u is not None else v
                s += "." if x is None else str(x) if x in (0, 1, "?") else ("a" if u is not None else "b")
            out.append("%-6s %s" % (w, s))
        return "\n".join(out)


def grids(p, q, hold=1):
    """Slots per shortest row to try for each program, and how far from the middle of a bit its
    listener may look (as a part of the shortest row): from relaxed to tight.
    hold: slots every row of a clocked program lasts at least."""
    if p.timed and q.timed:
        for ha, hb in ((.2, .2), (.2, .125), (.125, .2)):
            for a, b in ((10, 10), (20, 40), (40, 20), (20, 120), (120, 20), (20, 160), (160, 20)):
                yield a, b, ha, hb
    elif p.timed or q.timed:
        for f in (10, 12, 14, 16, 20, 30, 40, 60, 100):
            yield (f, hold, .2, .2) if p.timed else (hold, f, .2, .2)
    else:
        yield hold, hold, .2, .2


def why(m, n, best):
    _, (w, u, v), a, b = best

    def say(x):
        if x == "?":
            return "the other device to be left alone"
        return str(x) if x in (0, 1) else "its parity bit" if x[0] == "P" else "data bit %d%s" % (x[2], " of the reply" if x[0] == "B" else "")
    return 'on wire %s, %s needs %s in "%s" while %s needs %s in "%s"' % (
        w, m.p.name, say(u), m.p.label(a.row), n.p.name, say(v), n.p.label(b.row))


def plan(p, q, most=8, hold=1, verbose=False):
    """The first plan for programs p and q with up to `most` messages between them. Raises Cannot."""
    names = wires_for(p, q)
    last = None
    gave = None
    for fa, fb, ha, hb in grids(p, q, hold):
        for total in range(2, most + 1):
            for k in range(1, total):
                if (k > 1 and not q.per_message) or (total - k > 1 and not p.per_message):
                    continue                                       # receive-only programs: one message at a time
                try:
                    m = Message(p, names[0], total - k, fa, ha * fa)
                    n = Message(q, names[1], k, fb, hb * fb)
                    path, best = search(m, n)
                except GaveUp as e:
                    gave = e
                    continue
                except TooLong as e:
                    last = last or e
                    continue
                except Cannot as e:
                    if "grid" in str(e):
                        break
                    raise
                if verbose:
                    print("  tried %d + %d messages, %d and %d slots a row: %s" % (total - k, k, fa, fb, "plan" if path else "none"))
                if path:
                    return Plan(m, n, path)
                last = m, n, best
    if gave:
        raise gave
    if last is None:
        raise Cannot("their row lengths don't fall on any slot grid tried")
    if isinstance(last, TooLong):
        raise last
    raise Cannot("no plan with up to %d messages; the furthest try stops where, %s" % (most, why(*last)))
