#!/usr/bin/env python3
"""Practice for P01 to P10, never the score.   LAB_B=<lab-b checkout> python3 practice/bench2.py <number> [rounds] [seed]
TALK    the chip sends, spec2.py's table answers (reaction 0 to 200 ns). Every edge of the chip must be there, in order, within 40 ns.
LISTEN  spec2.py's table sends and waits for the chip's answers. The host must get the message and every answer must fit the text.
PAIR    two copies of the chip, each on its own clock, 1% apart.   BAD: a wrong check byte must be refused (and answered so, P03 and P10).
Clocks 0, 1% slow and 1% fast; every edge of the other side up to 40 ns off, or exact. TWO IN A ROW, NO ANSWER, WRONG ANSWER as named."""
import json, os, random, sys
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [B + "/practice", B + "/programs"]; sys.dont_write_bytecode = True
import chip, host, spec2 as spec
HZ = 60_000_000; NS = 1e9 / HZ; TOL = 40.5
ST = json.load(open(B + "/programs/setup.json"))
pads = lambda p: p if isinstance(p, list) else [p]


def make(n, way):
    c = chip.Chip(HZ); st = ST[str(n)][way]; c.rows = c.setup(st["engines"], B + "/programs/" + ST[str(n)]["folder"])
    c.d.bridge(st.get("bridge", 0)); return c, st


def go(c, st, feed):
    for e, q in feed.items(): c.d.push(e, q[:16])
    c.d.start(sum(1 << e["engine"] for e in st["engines"])); c.run(60)
    return {e: q[16:] for e, q in feed.items() if q[16:]}


def table(n, ev, w, mine, k, jit, rng):
    vis = spec.visible(n, ev); out = []
    for (side, x, v, ref, ns), s in zip(ev, vis):
        m = 0 if side != mine else 2 if x == spec.ANSWER.get(n) else 1; p = pads(w[x]) if x else [0]
        out.append((m, ref, sum(1 << q for q in p) if x else 0, p[0], v, s, ns * k / NS, rng.uniform(-jit, jit) / NS if m else 0))
    return out


def verify(n, ev, log, w, t0, side, tol=TOL):
    """Compares the edges on the wires with the table. Times of the side under test against the event they hang on."""
    edges = {x: [] for x in w}; lv = {x: None for x in w}
    for t, v in log:
        for x in w:
            b = v >> pads(w[x])[0] & 1
            if lv[x] is None or t < t0: lv[x] = b
            elif b != lv[x]: lv[x] = b; edges[x].append((t, b))
    vis = spec.visible(n, ev); T = []; worst = 0; bad = []
    if n == 10 and edges["REQ"]: T0 = edges["REQ"][0][0] * NS - 200          # nothing moves at t = 0
    for i, (sd, x, v, ref, ns) in enumerate(ev):
        want = (T[ref] if ref >= 0 else T0 if n == 10 and edges["REQ"] else 0) + ns
        if not vis[i]: T.append(want); continue
        if not edges[x]: return ["%s: no edge %d (to %d)" % (x, i, v)], worst
        t, b = edges[x].pop(0); t *= NS; T.append(t)
        if b != v: return ["%s: edge %d goes to %d, not %d" % (x, i, b, v)], worst
        if sd != side or ref < 0: continue
        lo = hi = ns
        if (sd == "R" and v == 0) or (n == 8 and x == "REQ" and v == 1 and ev[ref][0] == "R"): lo, hi = 0, 200     # a reaction time
        d = t - T[ref]; off = max(lo - d, d - hi, 0) if lo != hi else abs(d - ns); worst = max(worst, off)
        if off > tol and len(bad) < 3: bad.append("%s edge %d (to %d): %.0f ns after event %d, text says %g to %g" % (x, i, v, d, ref, lo, hi))
    for x, l in edges.items():
        if l: bad.append("%s: %d edges too many" % (x, len(l)))
    return bad, worst


def errs(c, st): return {e["engine"]: c.d.status(e["engine"])["err_count"] for e in st["engines"]}
def valid(c, st): return c.d.status(st["done"])["valid"] if "done" in st else 1


def talk(n, pay, rng, k=1.0, jit=0, r=None, check=None, mode=None):
    c, st = make(n, "talk"); d = host.frame(n, pay, check); w = st["wires"]; rr = r if r is not None else (lambda: rng.uniform(0, 150))
    ev = spec.events(n, d, rr, good=mode != "refuse"); late = go(c, st, host.send(n, pay, check)); t0 = c.t
    use = ev[:len(ev) // 2] if mode == "stop" else ev
    if n in spec.ANSWER: c.partner(table(n, use, w, "R", k, jit, rng), 2.4 if jit else 0)
    for e, q in late.items(): c.d.write_all(e, q)
    end = 0; T = []
    for side, x, v, ref, ns in ev: T.append((T[ref] if ref >= 0 else 0) + ns)
    c.run(int(max(T) * 1.4 / NS) + 3500)
    ok = valid(c, st); e = errs(c, st); log = c.log(); c.close()
    if mode: return (["reported as sent"] if ok else []), 0
    bad, worst = verify(n, ev, log, w, t0, "S")
    if any(e.values()): bad.append("errors %s" % e)
    if not ok: bad.append("not reported as sent")
    return bad, worst


def listen(n, pays, rng, k=1.0, jit=0, check=None, gap=300):
    c, st = make(n, "listen"); w = st["wires"]
    for x, v in spec.REST[n].items():
        if x != spec.ANSWER.get(n): c.drive(c.t, {p: v for p in pads(w[x])})
    c.run(5); go(c, st, {}); c.run(400); bad = []; worst = 0
    for pay in pays:
        d = host.frame(n, pay, check); good = check is None; ev = spec.events(n, d, lambda: 0, lambda: rng.uniform(0, 150), good); t0 = c.t
        t = table(n, ev, w, "S", k, jit, rng); c.partner(t, 2.4 if jit else 0); rx = []; stop = c.t + 60000
        while c.left() and c.t < stop: c.run(300); rx += c.d.read_all(st["read"])
        c.run(int(gap / NS)); log = c.log(); rx += c.d.read_all(st["read"]) if len(pays) == 1 else []
        if len(pays) > 1: c.run(1); rx += c.d.read_all(st["read"])
        got = host.receive(n, rx)
        if good and got != bytes(pay): bad.append("host got %s, sent %s, bytes %s" % (got and got.hex(), bytes(pay).hex(), bytes(rx).hex()))
        if not good and got is not None: bad.append("a wrong check got through")
        if n in spec.ANSWER: b, ww = verify(n, ev, log, w, t0, "R"); bad += b; worst = max(worst, ww)
    e = errs(c, st); c.close()
    if any(e.values()): bad.append("errors %s" % e)
    return bad, worst


def pair(n, pay, rng, kb, check=None):
    a, sa = make(n, "talk"); b, sb = make(n, "listen"); W = [(p, q) for x in spec.REST[n] for p in pads(sa["wires"][x]) for q in pads(sb["wires"][x])]
    late = go(a, sa, host.send(n, pay, check)); t0 = a.t; a.pair(b, [p for p, q in W], [q for p, q in W], 1.0, kb, rng.random())
    go(b, sb, {}); ev = spec.events(n, host.frame(n, pay, check), good=check is None); T = []; rx = []
    for side, x, v, ref, ns in ev: T.append((T[ref] if ref >= 0 else 0) + ns)
    for e, q in late.items(): a.d.write_all(e, q)
    stop = a.t + int(max(T) * 1.35 / NS) + 3500
    while a.t < stop: a.run(300); rx += b.d.read_all(sb["read"])
    got = host.receive(n, rx); bad = []; ea, eb = errs(a, sa), errs(b, sb)
    if (check is None) != (got == bytes(pay)): bad.append("host got %s, sent %s" % (got and got.hex(), bytes(pay).hex()))
    v, worst = verify(n, ev, a.log(), sa["wires"], t0, "S"); bad += v
    if any(ea.values()) or any(eb.values()): bad.append("errors %s %s" % (ea, eb))
    if check is None and not valid(a, sa): bad.append("not reported as sent")
    if a.clash: bad.append("%d clocks both pushing" % a.clash)
    a.close(); b.close(); return bad, worst


def main(n, rounds=12, seed=1, only=""):
    rng = random.Random("set2 %d %d" % (n, seed)); res = {}; shown = {}
    def note(kind, what, r):
        if only and only not in kind: return
        q = r(); ok = not q[0]; t = res.setdefault(kind, [0, 0, 0]); t[0] += ok; t[1] += 1; t[2] = max(t[2], q[1])
        if not ok and shown.setdefault(kind, 0) < 2: shown[kind] += 1; print("  ", n, kind, what, q[0][:3])
    note("example sent", "", lambda: talk(n, b"\xa5", rng, r=lambda: 0)); note("example heard", "", lambda: listen(n, [b"\xa5"], rng))
    M = [bytes(rng.randrange(256) for _ in range((1, 16, 2, 15)[i] if i < 4 else rng.randint(1, 16))) for i in range(rounds)]
    if rounds >= 12: M += [bytes(16), b"\xff" * 16, b"\x55" * 16, b"\xaa" * 16, b"\x33" * 16, b"\x0f" * 16]
    for i, m in enumerate(M):
        for k in (1.0, 0.99, 1.01) if i >= rounds else ((1.0, 0.99, 1.01)[i % 3],):
            for j in (0, 40) if i >= rounds else ((0, 40)[i // 3 % 2],):
                kind = "" if not j else ", edges 40 ns off"
                note("sent" + kind, (m.hex(), k), lambda: talk(n, m, rng, k, j)); note("heard" + kind, (m.hex(), k), lambda: listen(n, [m], rng, k, j))
            note("pair", (m.hex(), k), lambda: pair(n, m, rng, k))
        if i < rounds:
            bad = host.frame(n, m)[-1] ^ (1 << rng.randrange(8)); note("wrong check refused", m.hex(), lambda: listen(n, [m], rng, 1.0, 0, bad))
    for i in range(6): note("two in a row", "", lambda: listen(n, [bytes(rng.randrange(256) for _ in range(rng.randint(1, 16))) for _ in "ab"], rng, (0.99, 1.01)[i % 2], 40, None, 500 if n == 4 else 400))
    if n in spec.ANSWER:
        for i in range(3): note("answers stop: noticed", "", lambda: talk(n, bytes(rng.randrange(256) for _ in range(5)), rng, mode="stop"))
    if n in (3, 10):
        for i in range(3): note("refused: noticed", "", lambda: talk(n, bytes(rng.randrange(256) for _ in range(5)), rng, mode="refuse"))
    print(n, ST[str(n)]["name"], "; ".join("%s %d/%d (worst %.0f ns)" % (a, *b) for a, b in res.items()))
    return all(b[0] == b[1] for b in res.values())


if __name__ == "__main__": main(*[int(x) if x.isdigit() else x for x in sys.argv[1:]])
