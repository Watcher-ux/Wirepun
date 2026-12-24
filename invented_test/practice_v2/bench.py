#!/usr/bin/env python3
"""Practice test, never the score.   LAB_B=<lab-b checkout> python3 practice/bench.py <number> [rounds] [seed]
TALK    the chip sends; the other side's replies come from spec.py. Every level on every wire must be there in the right order, with the right length.
LISTEN  spec.py's time line is played to the chip, its clock up to 1% off. The host must get the message, the replies must be right.
PAIR    two copies of the chip talk to each other, each on its own clock, 1% apart both ways.
BAD     a wrong checksum must be refused. EXAMPLE: the spec's own message, both ways.
EXTREME 16 equal bytes (00, FF, 55, AA) and A0 00 00..., with the clock right and 1% off. TWO IN A ROW: a listener takes the next message too. A sender that gets a wrong reply, or none, must notice."""
import json, os, random, sys
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [B + "/practice", B + "/programs"]; sys.dont_write_bytecode = True
import chip, host, spec
HZ = 60_000_000; NS = 1e9 / HZ
ST = json.load(open(B + "/programs/setup.json"))
EXAMPLE = {1: b"\x05", 2: b"\x80", 3: b"\x01", 4: b"\x00", 5: b"\xff", 6: b"\x00", 7: b"\x00", 8: b"\xaa", 9: b"\x00", 10: b"\x01"}
TOL = {"talk": 60, "listen": 160, "pair": 160}      # ns a level may be shorter or longer than the text says


def make(n, way):
    c = chip.Chip(HZ); st = ST[str(n)][way]; c.rows = c.setup(st["engines"], B + "/programs/" + ST[str(n)]["folder"]); return c, st


def start(c, st, feed):
    late = {}
    for e, q in feed.items():
        c.d.push(e, q[:16]); late[e] = q[16:]
    c.d.start(sum(1 << e["engine"] for e in st["engines"]))
    for e, q in late.items():
        if q: c.d.push(e, q)
    c.run(60); return c.t


def runs(log, pads, t0, k=1.0):
    """{wire: [(level, ns)]} from clock t0 on, without the resting level before and the last one after."""
    out = {}
    for w, p in pads.items():
        r = []
        for t, v in log:
            x = v >> p & 1; t = max(t, t0)
            if r and r[-1][1] == t0 and t == t0: r[-1] = [x, t]
            elif not r or r[-1][0] != x: r.append([x, t])
        out[w] = [(r[i][0], (r[i + 1][1] - r[i][1]) * NS / k) for i in range(1, len(r) - 1)]
    return out


def clean(r, short=150):
    """Two sides that take turns on one wire can leave it alone for a moment. Levels under 150 ns are joined to their neighbours."""
    global GLITCH
    out = []
    for x, t in r:
        if t < short and out: GLITCH = max(GLITCH, t); out[-1] = (out[-1][0], out[-1][1] + t)
        elif out and out[-1][0] == x: out[-1] = (x, out[-1][1] + t)
        else: out.append((x, t))
    return out


GLITCH = 0


def compare(n, got, d, tol, k=1.0):
    m, _ = spec.merged(n, d); bad = []; worst = 0; acks = [t for t, who, w, x in spec.timeline(n, d)[0] if w == "ACK" and x is None]
    if n in (4, 7): got = {w: clean(r) for w, r in got.items()}
    for w, l in m.items():
        want = [(l[i][1], l[i + 1][0] - l[i][0]) for i in range(1, len(l) - 1)]; g = got[w]
        for i, (a, b) in enumerate(zip(want, g)):
            t = tol + abs(k - 1) * a[1]                     # 9: the text gives no time from ACK to the next pulse
            if n == 9: t += 250 * sum(l[i + 1][0] <= x <= l[i + 2][0] for x in acks)
            if a[0] != b[0] or abs(a[1] - b[1]) > t:
                bad.append("%s level %d: want %d for %.0f, got %d for %.0f" % (w, i, *a, *b)); break
            worst = max(worst, abs(a[1] - b[1]))
        else:
            if len(want) != len(g): bad.append("%s: want %d levels, got %d" % (w, len(want), len(g)))
    return bad, worst


def errs(c, st): return {e["engine"]: c.d.status(e["engine"])["err_count"] for e in st["engines"]}


def talk(n, pay, rng, k=1.0, check=None, wrong_reply=False):
    c, st = make(n, "talk"); d = bytes(host.send(n, pay, check)[0]); t0 = start(c, st, host.send(n, pay, check)); w = st["wires"]
    ev, end = spec.timeline(n, d); first = next(x for t, who, x, v in ev if who == "S"); p = w[first]
    rep = [(t, x, v) for t, who, x, v in ev if who == "R" and t > 0]
    while not c.log() or c.log()[-1][0] < t0 or True:       # to the first edge of the message
        lev = c.log()[-1][1] >> p & 1; c.run(20000, True)
        if (c.log()[-1][1] >> p & 1) != lev and c.log()[-1][0] > t0: break
        if c.t > t0 + 30000: return ["never started"], 0
    s = c.log()[-1][0]
    if n == 10: c.drive(c.t, {w["RX"]: 1})
    if n == 9:                                              # the receiver counts pulses, so it has to react
        P, A = w["PULSE"], w["ACK"]; stop = c.t + 400000; acks = 0; fall = None
        while acks < 2 * len(d) + 2 and c.t < stop:
            x = c.log()[-1][1] >> P & 1
            if x: c.run(40000, True); fall = c.log()[-1][0]; continue
            lim = fall + round((300 * k + 20 + rng.random() * 40) / NS)
            if c.t < lim: c.run(lim - c.t, True); continue
            c.drive(c.t + 1, {A: 0}); c.drive(c.t + 1 + round(500 * k / NS), {A: None}); acks += 1
            c.run(round(500 * k / NS) + 2)
            while not c.log()[-1][1] >> P & 1 and acks < 2 * len(d) + 2 and c.t < stop: c.run(4000, True)
        c.run(300)
    else:
        off = rng.random() * 40 if n in (4, 7, 10) else 0; kk = k if n in (2, 6) else 1.0
        if wrong_reply: i = rng.choice([j for j, e in enumerate(rep) if e[2] is not None]); rep[i] = (rep[i][0], rep[i][1], 1 - (rep[i][2] or 0))
        for j, (t, x, v) in enumerate(rep): c.drive(s + 1 + round((t * kk + (-NS if n in (4, 7) and v is None else off)) / NS), {w[x]: v})
        c.run(round(end * max(k, 1) * 1.03 / NS) + 100)
    r = runs(c.log(), w, t0); e = errs(c, st); bad, worst = compare(n, r, d, 130 if n == 6 else TOL["talk"], k)
    if any(e.values()): bad.append("errors %s" % e)
    if c.clash and not wrong_reply: bad.append("both sides pushed against each other for %d clocks" % c.clash)
    c.close(); return bad, worst


def deserted(n, pay):
    """Nobody answers: the sender must not report a finished message."""
    c, st = make(n, "talk"); t0 = start(c, st, host.send(n, pay))
    if n == 10: c.drive(c.t, {st["wires"]["RX"]: 1})
    c.run(60000); v = [c.d.status(e["engine"])["valid"] for e in st["engines"]]; c.close(); return ["reported as sent"] if any(v) else [], 0


def twice(n, p1, p2, rng):
    """Two messages, one after the other, to one listener."""
    c, st = make(n, "listen"); w = st["wires"]; c.drive(c.t, {w[x]: v for x, v in spec.REST[n].items()}); c.run(5)
    ex = host.expect(n, len(p1)); ex = {e: q + host.expect(n, len(p2))[e] for e, q in ex.items()}; start(c, st, ex); c.run(400); at = c.t + 10; rx = {e: [] for e in host.READ.get(n, (0,))}
    for p in (p1, p2):
        ev, end = spec.timeline(n, bytes(host.send(n, p)[0]))
        for t, who, x, v in ev:
            if who == "S": c.drive(at + int(t / NS), {w[x]: v})
        at += int((end + (60000 if n == 8 else 200)) / NS)
    while c.t < at: c.run(1000); pump(c, rx)
    k = 10 if n == 8 else len(p1) + 1; cut = [host.receive(n, {e: q[:k] for e, q in rx.items()}), host.receive(n, {e: q[k:] for e, q in rx.items()})]
    e = errs(c, st); c.close(); return ([] if cut == [bytes(p1), bytes(p2)] and not any(e.values()) else ["got %s, errors %s" % (cut, e)]), 0


def pump(c, rx):
    for e in rx: rx[e] += c.d.read_all(e)


def listen(n, pay, rng, k=1.0, check=None, sendk=None):
    c, st = make(n, "listen"); w = st["wires"]; d = bytes(host.send(n, pay, check)[0]); ev, end = spec.timeline(n, d)
    c.drive(c.t, {w[x]: v for x, v in spec.REST[n].items()}); c.run(5)
    start(c, st, host.expect(n, len(pay))); c.run(400); t0 = c.t; ph = rng.random()
    for t, who, x, v in ev:
        if who == "S": c.drive(t0 + 10 + int(t * k / NS + ph), {w[x]: v})
    rx = {e: [] for e in host.READ.get(n, (0,))}; stop = t0 + round(max(end, 21000 if n == 8 else 0) * k / NS) + 300
    while c.t < stop: c.run(2000 if c.t + 2000 < stop else stop - c.t); pump(c, rx)
    log = c.log(); got = host.receive(n, rx); e = errs(c, st); bad = []
    if check is None and got != bytes(pay): bad.append("host got %s, want %s, bytes %s" % (got and got.hex(), bytes(pay).hex(), rx))
    if check is not None and got is not None: bad.append("a wrong checksum got through")
    b2, worst = compare(n, runs(log, w, t0, k), d, TOL["listen"]); bad += b2
    if any(e.values()): bad.append("errors %s %s" % (e, [c.d.status(x["engine"]) for x in st["engines"]]))
    note = c.clash; c.close(); return bad, worst, note


def pair(n, pay, rng, kb, check=None):
    a, sa = make(n, "talk"); b, sb = make(n, "listen"); names = spec.WIRES[n].split()
    t0 = start(a, sa, host.send(n, pay, check)); d = bytes(host.send(n, pay, check)[0])
    a.pair(b, [sa["wires"][x] for x in names], [sb["wires"][x] for x in names], 1.0, kb, rng.random()); start(b, sb, host.expect(n, len(pay)))
    rx = {e: [] for e in host.READ.get(n, (0,))}; _, end = spec.timeline(n, d); stop = a.t + round(max(end * 1.12, 21000 if n == 8 else 0) / NS) + 5000
    while a.t < stop: a.run(2000); pump(b, rx)
    got = host.receive(n, rx); ea, eb = errs(a, sa), errs(b, sb); bad = []
    if check is None and got != bytes(pay): bad.append("host got %s, want %s" % (got and got.hex(), bytes(pay).hex()))
    if check is not None and got is not None: bad.append("a wrong checksum got through")
    b2, worst = compare(n, runs(a.log(), sa["wires"], t0), d, TOL["pair"], kb); bad += b2
    if any(ea.values()) or any(eb.values()): bad.append("errors %s %s" % (ea, eb))
    cl = a.clash; a.close(); b.close(); return bad, worst, cl


def main(n, rounds=12, seed=1):
    rng = random.Random("%d %d" % (n, seed)); res = {}; shown = {}
    def note(kind, what, r):
        ok = not r[0]; t = res.setdefault(kind, [0, 0, 0, 0]); t[0] += ok; t[1] += 1; t[2] = max(t[2], r[1]); t[3] = max(t[3], r[2] if len(r) > 2 else 0)
        if not ok and shown.setdefault(kind, 0) < 2: shown[kind] += 1; print("  ", n, kind, what, r[0][:3])
    note("example", "", talk(n, EXAMPLE[n], rng)); note("example heard", "", listen(n, EXAMPLE[n], rng))
    for i in range(rounds):
        m = bytes(rng.randrange(256) for _ in range((1, 16, 2, 15)[i] if i < 4 else rng.randint(1, 16)))
        k = (1.0, 0.99, 1.01)[i % 3]
        note("talk", (m.hex(), k), talk(n, m, rng, k)); note("listen", (m.hex(), k), listen(n, m, rng, k)); note("pair", (m.hex(), k), pair(n, m, rng, k))
        bad = host.CHECK[n](m) ^ (1 << rng.randrange(8)); note("wrong checksum refused", m.hex(), listen(n, m, rng, k, bad))
    for name, m in (("00 x16", bytes(16)), ("FF x16", b"\xff" * 16), ("55 x16", b"\x55" * 16), ("AA x16", b"\xaa" * 16), ("A0 00..", b"\xa0" + bytes(15))) if rounds >= 12 else ():
        for k in (1.0, 0.99, 1.01):
            t = "extreme, clock right" if k == 1 else "extreme, clock 1% off"
            note(t, ("talk", name, k), talk(n, m, rng, k)); note(t, ("listen", name, k), listen(n, m, rng, k)); note(t, ("pair", name, k), pair(n, m, rng, k))
    for i in range(4): note("two in a row", "", twice(n, *[bytes(rng.randrange(256) for _ in range(rng.randint(1, 16))) for _ in "ab"], rng))
    if n in spec.REPLY: note("no answer noticed", "", deserted(n, b"\x35\x0f"))
    if n in (4, 7, 10):
        for i in range(6): r = talk(n, bytes(rng.randrange(256) for _ in range(4)), rng, wrong_reply=True); note("wrong reply noticed", "", ([] if any("errors" in x for x in r[0]) else ["not noticed"], 0))
    print(n, ST[str(n)]["name"], "; ".join("%s %d/%d (worst %.0f ns%s)" % (a, *b[:3], ", %d clocks both pushing" % b[3] if b[3] else "") for a, b in res.items()), "; both let go for up to %.0f ns" % GLITCH if GLITCH else "")


if __name__ == "__main__": main(*map(int, sys.argv[1:]))
