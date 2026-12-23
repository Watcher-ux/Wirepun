# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""emit.py: turn a plan into programs for the chip.

Each message gets a talker program, one row per stretch in which nothing changes. The listeners run
the original programs; only the order of their lanes is changed, so that both see the same pads.
Engines 0 and 1 are talker and listener of the first program, 2 and 3 of the second."""
import collections
import itertools
import re

from plan import A, B, Cannot, Message, pasm

Engine = collections.namedtuple("Engine", "name text prog base role periods")


def level(plan, k, w):
    """What the talkers put on wire w in slot k, or None if neither cares."""
    i, j = plan.path[k]
    for s in (plan.m.steps[i], plan.n.steps[j]):
        v = s.req.get(w)
        if s.drv.get(w) == A and v not in (None, "?"):
            return v
    return None


def first_move(plan):
    """The first slot in which a wire moves, the wire, its new level, and whose move it is."""
    idle = {w: level(plan, 0, w) for w in plan.wires}
    for k in range(1, len(plan.path)):
        for w in plan.wires:
            v = level(plan, k, w)
            if v is not None and v != (1 if idle[w] is None else idle[w]):
                if v not in (0, 1):
                    raise Cannot("the plan opens with a data bit, so the second talker has no edge to start on")
                who = 0 if plan.m.steps[plan.path[k][0]].req.get(w) == v and plan.m.steps[plan.path[k][0]].drv.get(w) == A else 1
                return k, w, v, who
    raise Cannot("no wire ever moves")


def stretches(plan, side, t0):
    """[{wire: value}, reads, slots] from slot t0 on, for the talker of one side."""
    msg = (plan.m, plan.n)[side]
    segs, prev = [], None
    for k in range(t0, len(plan.path)):
        s = msg.steps[plan.path[k][side]]
        out = {w: (s.req[w] if s.drv[w] == A and s.req.get(w) not in (None, "?") else 1) for w in sorted(s.drv)}
        reads = tuple((w, s.req[w]) for w in s.cap) if s is not prev else ()
        prev = s
        if segs and segs[-1][0] == out and not reads and not segs[-1][1] and k != t0 + 1:
            segs[-1][2] += 1
        else:
            segs.append([out, reads, 1])
    taken = set()                                                  # a row that reads also shifts: the bit it shows ends there
    for out, reads, _ in segs:
        for w, v in out.items():
            if v in taken:
                out[w] = 1
        if any(isinstance(v, tuple) for _, v in reads):
            taken.update(v for v in out.values() if isinstance(v, tuple) and v[0] == "A")
    return segs


def coins(lens, most=48):
    """Two more periods (in slots) so that the stretches take as few rows as possible."""
    top = max(3, min(max(lens), most))
    count = collections.Counter(lens)
    best = None
    for a, b in itertools.combinations(range(2, top + 1), 2):
        c = [0]
        for x in range(1, max(lens) + 1):
            c.append(1 + min(c[x - u] for u in (1, a, b) if u <= x))
        tot = sum(c[l] * n for l, n in count.items())
        if best is None or tot < best[0]:
            best = (tot, a, b)
    return 1, best[1], best[2]


def split(n, units):
    c, how = [0], [0]
    for x in range(1, n + 1):
        m, u = min((c[x - u], -u) for u in units if u <= x)
        c.append(m + 1)
        how.append(-u)
    out = []
    while n:
        out.append(how[n])
        n -= how[n]
    return sorted(out, reverse=True)


def pick(lo, hi, busy, what):
    for n in range(hi, lo - 1, -1):
        if n not in busy:
            busy.add(n)
            return n
    raise Cannot("there is no free row to %s" % what)


def talker(plan, side, move):
    """The .pasm text of one talker, and its three periods in slots."""
    t0, wire, lv, leader = move
    msg = (plan.m, plan.n)[side]
    first = msg.steps[plan.path[0][side]]
    idle = {w: first.req.get(w, 1) if first.drv[w] == A else 1 for w in sorted(first.drv)}
    if side != leader and wire in idle:                            # the leader alone holds the wire it will move
        idle[wire] = 1
    segs = stretches(plan, side, t0)
    if segs[-1][0] == idle:
        segs[-1][2] = 1
    # when is each data bit last on a wire, and each byte first and last needed?
    last_use, span = {}, {}
    for n, (out, _, _) in enumerate(segs):
        for v in out.values():
            if isinstance(v, tuple) and v[0] == "A":
                last_use[v] = n
            if isinstance(v, tuple):
                bits = v[2] if v[0] == "P" else (v,)
                for b in {x[1] for x in bits if x[0] == "A"}:
                    span[b] = (span.get(b, (n,))[0], n)
                if v[0] == "P" and set(v[2]) != {("A", bits[0][1], x) for x in range(len(bits))}:
                    raise Cannot("%s: a parity over part of a byte" % msg.p.name)
    shifts = set(last_use.values())
    reads = [n for n, (_, rd, _) in enumerate(segs) if any(isinstance(v, tuple) for _, v in rd)]
    busy, loads, stores = set(), set(), set()
    for b in sorted(span)[1:]:
        loads.add(pick(span[b - 1][1], span[b][0] - 1, busy, "load byte %d of %s" % (b, msg.p.name)))
    for _, count in msg.stores[B]:
        if count and count <= len(reads):
            end = reads[count] if count < len(reads) else len(segs)
            stores.add(pick(reads[count - 1], end - 1, busy, "store the reply"))
    units = coins([n for _, _, n in segs])
    period = {units[2]: "t=P2", units[1]: "t=P1", 1: "t=P0"}

    def drive(out, skip=()):
        return " ".join("%s=%s@A" % (w, "D" if isinstance(v, tuple) else v) for w, v in out.items() if w not in skip)
    rows = ["idle:  %s ld.A" % drive(idle)]
    for n, (out, rd, slots) in enumerate(segs):
        parts = split(slots, units)
        for m, u in enumerate(parts):
            if n == 0 and m == 0 and side != leader:               # start on the other talker's first edge
                r = [drive(out, (wire,)), "%s=%d@B by=B sync=%s:%s nowdt obs=full" % (wire, lv, wire, "rise" if lv else "fall")]
            else:
                r = [drive(out, [w for w, _ in rd])]
            r += ["%s=%s@B" % (w, "D" if isinstance(v, tuple) else v) for w, v in rd]
            r.append(period[u])
            if m == len(parts) - 1:
                if n in shifts or n in reads:
                    r.append("shift")
                r += ["ld.A"] if n in loads else ["st.B"] if n in stores else []
            r += {"pareven" if v[3] == 0 else "parodd" for v in out.values() if isinstance(v, tuple) and v[0] == "P"}
            rows.append("       " + " ".join(x for x in r if x))
        if n == 0 and side == leader:                              # the other talker sees the edge 3 clocks late
            rows.append("       %s t=1" % drive(out))
    if ctl(rows[-1]):
        rows.append("       %s frame jmp idle" % drive(idle))
    else:
        rows[-1] += " frame jmp idle"
    head = [".lanes " + " ".join(plan.wires), ".opendrain " + " ".join(plan.wires),
            ".bitorder " + ("lsb" if msg.p.lsb else "msb"), ".errvec idle"]
    return "\n".join(head + fold(rows)) + "\n", units


def ctl(row):
    return any(k in row for k in ("parodd", "pareven", "jnz", "ldc", "jmp"))


def fold(rows):
    """Turn repeated stretches into loops, two deep at most (c0 outside, c1 inside)."""
    parity = any("parodd" in r or "pareven" in r for r in rows)

    def mid_byte(i):                                               # ldc clears the parity
        if inside[i] and any("shift" in r for r, x in zip(rows, inside) if x == inside[i]):
            return True
        for r in reversed(rows[:i]):
            if "ld.A" in r:
                return False
            if "shift" in r:
                return True
        return False
    inside, name = [None] * len(rows), 0
    while True:
        best = (0,)
        for i in range(1, len(rows)):
            if ctl(rows[i - 1]) or parity and mid_byte(i) or inside[i] != inside[i - 1] or inside[i] == "full":
                continue
            for n in range(1, (len(rows) - i) // 2 + 1):
                body = rows[i:i + n]
                if inside[i + n - 1] != inside[i] or any(ctl(r) and "par" not in r or re.match(r"l\d+:", r) for r in body):
                    break
                if ctl(body[-1]):
                    continue
                k = 1
                while k < 255 and rows[i + k * n:i + (k + 1) * n] == body and set(inside[i + k * n:i + (k + 1) * n]) == {inside[i]}:
                    k += 1
                if (k - 1) * n > best[0]:
                    best = ((k - 1) * n, i, n, k)
        if not best[0]:
            return rows
        _, i, n, k = best
        name += 1
        c = "c1" if inside[i] else "c0"
        body = rows[i:i + n]
        body[0] = ("l%d:" % name).ljust(7) + body[0].strip()
        body[-1] += " jnz %s,l%d" % (c, name)
        rows = rows[:i - 1] + [rows[i - 1] + " ldc %s,%d" % (c, k)] + body + rows[i + n * k:]
        inside = inside[:i] + ["full" if inside[i] else name] * n + inside[i + n * k:]


def listener(p, names, wires):
    """The original program with its lanes in the order of the pads. (Comments and suggested periods
    are left out: the periods to load are in Engine.periods.)"""
    lane = {w: p.lane(i) for i, w in names.items()}
    out = []
    for x in p.text.splitlines():
        x = x.split(";")[0].rstrip()
        if x.split()[:1] == [".lanes"]:
            x = ".lanes " + " ".join(lane.get(w, "x%d" % i) for i, w in enumerate(wires))
        if x and x.split()[0] != ".period":
            out.append(x)
    return "\n".join(out) + "\n"


class Setup:
    """Everything the host loads for a plan. slot: clocks in one time slot (6 or more)."""

    def __init__(self, plan, slot):
        self.plan, self.slot = plan, slot
        self.move = first_move(plan)
        self.leader = self.move[3]
        self.slots = len(plan.path) - self.move[0]
        self.min_slot = max(6, self.catch_up())
        if slot < self.min_slot:
            raise Cannot("a slot of %d clocks is too short here, it takes %d" % (slot, self.min_slot))
        self.engines = []
        for side, msg in enumerate((plan.m, plan.n)):
            text, units = talker(plan, side, self.move)
            prog = pasm.assemble(text)
            self.engines.append(Engine(msg.p.name + " talker", text, prog, 0, "A", [u * slot - 1 for u in units]))
            text, base = listener(msg.p, msg.wires, plan.wires), len(prog.rows)
            self.engines.append(Engine(msg.p.name + " listener", text, pasm.assemble(text, base), base, "B",
                                       [msg.p.dur(k, msg.fine) * slot - 1 if k in msg.p.timed else 4 for k in range(3)]))

    def catch_up(self):
        """The shortest slot in which each listener gets through its own rows between two edges."""
        need = 0
        for side, msg in enumerate((self.plan.m, self.plan.n)):
            since = prev = None
            for t, at in enumerate(self.plan.path):
                s = msg.steps[at[side]]
                if at[side] != prev and s.busy is not None:        # an edge the listener waits for
                    if since is not None and s.busy:
                        need = max(need, -(-(5 * s.busy + 4) // (t - since)))
                    since = t
                prev = at[side]
        return need

    def rows(self, block):
        """The 256 rows of one of the two program memories."""
        out = [0] * 256
        for e in self.engines[2 * block:2 * block + 2]:
            out[e.base:e.base + len(e.prog.rows)] = e.prog.rows
        return out

    def errvec(self, k):
        e = self.engines[k]
        return e.base + e.prog.role_errvec.get(e.role, e.prog.errvec)

    def bytes_in(self, k):
        """Bytes the host gives engine k for one round."""
        msg = (self.plan.m, self.plan.n)[k // 2]
        return msg.reply_bytes if k % 2 else msg.nbytes

    def bytes_out(self, k):
        """What engine k hands back: a list of bytes, each 8 bits (bit 7 first) that are data bits of
        engine k ^ 1, or None where the value is left over from before."""
        msg = (self.plan.m, self.plan.n)[k // 2]
        out = []
        for sr, count in msg.stores[A if k % 2 else B]:
            if count or k % 2:
                out.append([None if s is None else (s[1], s[2]) for s in reversed(sr)])
        return out

    def order(self):
        """Engines in the order the host fills them: the leading talker last, it starts the round."""
        lead = 2 * self.leader
        return [1, 3, 2 - lead, lead]


def fastest(plan, slot=8):
    """The setup with the shortest slot from `slot` up that the listeners can keep up with."""
    return Setup(plan, max(slot, Setup(plan, 99).min_slot))


class Alone(Setup):
    """One program by itself: talker and listener both run it as written. The other two engines rest."""

    def __init__(self, program, count=1, fine=None, slot=8):
        fine = fine or (10 if program.timed else 1)
        msg = Message(program, {i: program.lane(i) for i in program.used}, count, fine, .2 * fine)
        self.plan = collections.namedtuple("One", "m n wires")(msg, None, sorted(msg.wires.values()))
        self.slot, self.leader = slot, 0
        self.slots = sum(max(s.min, 1) for s in msg.steps) + 4
        text = listener(program, msg.wires, self.plan.wires)
        prog, rest = pasm.assemble(text), pasm.assemble(".lanes a b c d\nidle: halt\n")
        ask = [program.dur(k, fine) * slot - 1 for k in range(3)]
        hear = [ask[k] if k in program.timed else 4 for k in range(3)]
        self.engines = [Engine(program.name + " talker", text, prog, 0, "A", ask), Engine(program.name + " listener", text, prog, 0, "B", hear),
                        Engine("rest", "", rest, 0, "A", [4] * 3), Engine("rest", "", rest, 0, "B", [4] * 3)]

    def bytes_in(self, k):
        return Setup.bytes_in(self, k) if k < 2 else 0

    def bytes_out(self, k):
        return Setup.bytes_out(self, k) if k < 2 else []
