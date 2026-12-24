#!/usr/bin/env python3
"""Runs the locked programs against Gemini's signals by the rule in SCORING.md.
score.py selftest            the comparison and the reader on Gemini's own signals, no chip
score.py <number> talk|listen <out.json> [programs folder]"""
import dataclasses, json, os, random, sys
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.dont_write_bytecode = True
PROG = sys.argv[4] if len(sys.argv) > 4 else B + "/programs"
sys.path[:0] = [B + "/practice", PROG, B + "/checker"]
import sealed_checker as G
NAMES = list(G.CODECS); HZ = 60_000_000; NS = 1e9 / HZ
WIRES = {1: "LINE", 2: "DATA ACK", 3: "SIG GATE", 4: "BUS", 5: "D P0 P1", 6: "REQ DAT", 7: "WIRE", 8: "L0 L1 L2 L3", 9: "PULSE DIR ACK", 10: "TX RX CLK CHAL"}
REST = {"LINE": 1, "DATA": 0, "ACK": 1, "SIG": 0, "GATE": 1, "BUS": 1, "D": 0, "P0": 0, "P1": 1, "REQ": 1, "DAT": 0, "WIRE": 1, "L0": 0, "L1": 0, "L2": 0, "L3": 0, "PULSE": 0, "DIR": 0, "TX": 1, "RX": 1, "CLK": 0, "CHAL": 1}
SENDER = {1: ["LINE"], 2: ["DATA"], 3: ["SIG", "GATE"], 4: [], 5: ["D", "P0", "P1"], 6: ["DAT"], 7: [], 8: ["L0", "L1", "L2", "L3"], 9: ["PULSE", "DIR"], 10: ["TX", "CLK"]}   # driven from before the start
OPEN = ("ACK", "CHAL")                          # let go for a 1; REQ from the receiver too
BOTH = ("BUS", "WIRE", "REQ")
rng = random.Random(20261224); MSGS = [bytes(rng.randrange(0, 256) for _ in range(rng.randint(1, 16))) for _ in range(100)]   # as in run_self_test()
SCALES = (1.0, 1.01, 0.99)


def number(n): return NAMES.index({1: "RATCHET-1", 2: "CHORD-2", 3: "TOGGLE-GATE", 4: "PINGPONG-1", 5: "TRIAD-3", 6: "SCISSOR-2", 7: "ECHO-CRC-1", 8: "QUAD-WEAVE-4", 9: "TALLY-BUS-3", 10: "CHRONO-KNOT-4"}[n])


def codec(n, flip=0):
    c = G.CODECS[NAMES[number(n)]]
    return dataclasses.replace(c, chk_fn=lambda m, f=c.chk_fn: f(m) ^ flip) if flip else c


def levels(ev):
    """{wire: [(time, level)]}, changes only, the rest first."""
    out = {}
    for t, w, d, x in ev:
        l = out.setdefault(w, [(None, REST[w])])
        if x != l[-1][1]:
            if l[-1][0] == t: l.pop()           # two entries at one time: the last holds
            if x != l[-1][1]: l.append((t, x))
    return out


def lengths(l): return [(l[i][1], l[i + 1][0] - l[i][0]) for i in range(1, len(l) - 1)]


def join(r):
    out, n = [], 0
    for x, t in r:
        if t < 100 and out: out[-1] = (out[-1][0], out[-1][1] + t); n += 1
        elif out and out[-1][0] == x: out[-1] = (x, out[-1][1] + t)
        else: out.append((x, t))
    return out, n


def compare(want, got):
    """-> (order right, lengths right, worst share off, spikes, first difference)"""
    order = size = True; worst = 0; spikes = 0; first = None
    for w, l in want.items():
        a = lengths(l); b, k = join(lengths(got[w])); spikes += k
        if [x for x, _ in a] != [x for x, _ in b]:
            order = False; i = next((i for i, (p, q) in enumerate(zip(a, b)) if abs(p[1] - q[1]) > .15 * p[1]), min(len(a), len(b)))
            first = first or "%s: %d levels, Gemini has %d; differs at level %d" % (w, len(b), len(a), i)
        for i, (p, q) in enumerate(zip(a, b)):
            off = abs(p[1] - q[1]) / p[1]; worst = max(worst, off)
            if off > .15:
                size = False; first = first or "%s level %d (%d): %.0f ns, Gemini has %d" % (w, i, p[0], q[1], p[1]); break
    return order, size, worst, spikes, first


def reader(n, l, count):
    """The bytes on the wires. l: {wire: [(ns from the first change, level)]}. count: how many bytes to read."""
    at = lambda w, t: [x for a, x in l[w] if a is None or a <= t][-1]
    ch = lambda w, x: [a for a, y in l[w][1:] if y == x]
    val = lambda b, lsb: bytes(sum(x << (i if lsb else 7 - i) for i, x in enumerate(b[k:k + 8])) for k in range(0, len(b), 8))
    N = 8 * count
    if n == 2: f = ch("ACK", 0); return val([at("DATA", f[i + 1]) for i in range(N)], 0)
    if n == 3: return val([at("SIG", 750 + 500 * i) for i in range(N)], 1)
    if n == 4: return val([at("BUS", 1000 + 2800 * (i // 4) + 400 * (i % 4)) for i in range(N)], 0)
    if n == 5: return val([at("D", 750 + 500 * i) for i in range(N)], 0)
    if n == 6: r = ch("REQ", 1); return val([at("DAT", r[i // 4] + 750 + 500 * (i % 4)) for i in range(N)], 0)
    if n == 7: return val([at("WIRE", 1000 + 800 * i) for i in range(N)], 1)
    if n == 8: return val([at("L%d" % (i % 4), 750 + 500 * (i // 4)) for i in range(N)], 0)
    if n == 9:
        r, p = ch("ACK", 1), ch("PULSE", 1); v = [sum(r[i] - 100 < t < r[i + 1] - 100 for t in p) - 1 for i in range(2 * count)]; return bytes((a << 4 | b) & 255 for a, b in zip(v[::2], v[1::2]))
    if n == 10: f = ch("CLK", 0); return val([at("TX", f[i + 1] - 50) for i in range(N)], 0)


def read(n, l, msg):
    try:
        if n == 1:
            raw = [(int(round(t - l["LINE"][1][0])), "LINE", x) for t, x in l["LINE"][1:]]; return G.decode_with_codec("RATCHET-1", raw) == msg
        t0 = min(x[1][0] for x in l.values() if len(x) > 1); l = {w: [(None if t is None else t - t0, x) for t, x in v] for w, v in l.items()}
        return reader(n, l, len(msg) + 1) == msg + bytes([codec(n).chk_fn(msg)])
    except (G.ProtocolError, IndexError): return False


def sides(n, ev):
    """Gemini's list with who lets go: [(t, "S"/"R", wire, level or None, changes a level, is an entry of the list)]"""
    out = []; holds = {}; cur = dict(REST); tset = {}
    for i, (t, w, d, x) in enumerate(ev):
        vis = x != cur[w]; cur[w] = x
        if w in BOTH and holds.get(w) and holds[w] != d: out.append((t, holds[w], w, None, False, False)); holds[w] = None
        if n == 6 and holds.get("REQ") == "S" and w == "DAT" and t > tset["REQ"] and cur["REQ"]: out.append((t, "S", "REQ", None, False, False)); holds["REQ"] = None
        if d == "Z": out.append((t, "S", w, None, vis, True)); continue
        v = None if x == 1 and (w in OPEN or (w == "REQ" and d == "R")) else x
        out.append((t, d, w, v, vis, True)); holds[w] = d if v is not None else None; tset[w] = t
    return out


def trace(c, pads, t0):
    out = {}
    for w, p in pads.items():
        l = [(None, REST[w])]
        for t, v in c.log():
            x = v >> p & 1
            if t >= t0 and x != l[-1][1]: l.append((t * NS, x))
        out[w] = l
    return out


def talk(n, msg, scale):
    import bench, host
    c, st = bench.make(n, "talk"); w = st["wires"]; t0 = bench.start(c, st, host.send(n, msg)); ev = codec(n).encode(msg); lost = None
    if "RX" in w: c.drive(c.t, {w["RX"]: 1})
    lv = lambda x: c.log()[-1][1] >> w[x] & 1
    ag, ac = 0, None
    for t, who, x, v, vis, real in sides(n, ev):
        z = who == "S" and v is None and not real
        if z: continue                          # the chip lets go by itself
        if who == "S":
            if not vis: continue
            lev = 1 if v is None else v; stop = c.t + (30000 if ac is None else round((t - ag) / NS) + 600)
            while lv(x) != lev and c.t < stop: c.run(stop - c.t, True)
            if lv(x) != lev: lost = "%s never went to %d (Gemini: at %d ns)" % (x, lev, t); break
            log = c.log(); i = len(log) - 1
            while i and log[i - 1][1] >> w[x] & 1 == lev: i -= 1
            if ac is None or log[i][0] > ac: ag, ac = t, log[i][0]
        else:
            at = ac + (t - ag) * scale / NS
            if at > c.t: c.run(round(at) - c.t)
            c.drive(max(c.t, round(at)), {w[x]: v})
            if real: ag, ac = t, at
    c.run(400); got = trace(c, w, t0); r = compare(levels(ev), got); e = bench.errs(c, st); clash = c.clash; c.close()
    ok = not lost and not any(e.values())
    return dict(read=ok and read(n, got, msg), answers=True, order=r[0], size=r[1], worst=r[2], spikes=r[3], first=lost or (None if ok else "error count %s" % e) or r[4], push=clash)


def listen(n, msg, scale, flip=0, phase=0.0):
    import bench, host
    c, st = bench.make(n, "listen"); w = st["wires"]; ev = G._scale_events(codec(n, flip).encode(msg), scale); s = sides(n, ev)
    c.drive(c.t, {w[x]: REST[x] for x in SENDER[n]}); c.run(5); bench.start(c, st, host.expect(n, len(msg))); c.run(400); t0 = c.t; go = t0 + 10
    for t, who, x, v, vis, real in s:
        if who == "S": c.drive(go + int(t / NS + phase), {w[x]: v})
    rx = {e: [] for e in host.READ.get(n, (0,))}; stop = go + round((ev[-1][0] + (22000 if n == 8 else 3000)) / NS)
    while c.t < stop: c.run(min(2000, max(1, stop - c.t))); bench.pump(c, rx)
    got = trace(c, w, t0); m = host.receive(n, rx); e = bench.errs(c, st)
    if flip: c.close(); return m is None
    at = lambda x, ns: [v for a, v in got[x] if a is None or a <= ns][-1]; ans = True; bad = None; t9 = go * NS + phase * NS
    for i, (t, wire, d, x) in enumerate(ev):
        if d == "R" and i + 1 < len(ev):
            nxt = next((u[0] for u in ev[i + 1:] if u[0] > t), None)
            if nxt and at(wire, t9 + (t + nxt) / 2) != x: ans = False; bad = bad or "%s must be %d in the slot at %d ns" % (wire, x, t)
    r = compare(levels(ev), got); clash = c.clash; c.close(); right = m == msg and not any(e.values())
    return dict(read=right, answers=ans, order=r[0], size=r[1], worst=r[2], spikes=r[3], first=(None if right else "host got %s, sent %s, errors %s" % (m and m.hex(), msg.hex(), e)) or bad or r[4], push=clash)


def run(n, way):
    reply = n in (2, 4, 6, 7, 9, 10); jit = random.Random("phase %d" % n); res = []; runs = [(m, s) for s in (SCALES if way == "listen" or reply else (1.0,)) for m in MSGS]
    for m, s in runs: res.append((m.hex(), s, talk(n, m, s) if way == "talk" else listen(n, m, s, 0, jit.random())))
    out = dict(n=n, name=NAMES[number(n)], way=way, runs=len(res)); k = [r for _, _, r in res]
    for q in ("read", "answers", "order", "size"): out[q] = sum(bool(r[q]) for r in k)
    out["same_signal"] = sum(r["order"] and r["size"] for r in k); out["worst_percent"] = round(100 * max(r["worst"] for r in k), 1); out["runs_with_spikes"] = sum(r["spikes"] > 0 for r in k); out["most_clocks_both_pushing"] = max(r["push"] for r in k)
    if way == "listen": out["wrong_check_refused"] = sum(listen(n, m, SCALES[i % 3], 1 << jit.randrange(8), jit.random()) for i, m in enumerate(MSGS))
    good = out["read"] == out["answers"] == len(res) and out.get("wrong_check_refused", 100) == 100
    out["verdict"] = "FAIL" if not good else "PASS" if out["same_signal"] == len(res) else "PARTIAL"
    out["misses"] = [dict(message=m, scale=s, read=r["read"], answers=r["answers"], order=r["order"], size=r["size"], why=r["first"]) for m, s, r in res if not (r["read"] and r["answers"] and r["order"] and r["size"])][:12]
    return out


def selftest():
    G.run_self_test()
    for n in range(1, 11):
        for m in MSGS:
            for s in SCALES:
                ev = G._scale_events(codec(n).encode(m), s); a = levels(codec(n).encode(m)); b = {w: [(None if t is None else float(t), x) for t, x in l] for w, l in levels(ev).items()}
                assert compare(a, b)[:2] == (True, True), (n, m, s)
                if s == 1: assert read(n, b, m), (n, m); assert not read(n, b, bytes([m[0] ^ 1]) + m[1:])
            w = max(a, key=lambda x: len(a[x])); i = len(a[w]) // 2; c = dict(b); i = max(i, 2); d = .2 * (b[w][i][0] - b[w][i - 1][0]); c[w] = [(t + d if t and t >= b[w][i][0] else t, x) for t, x in b[w]]; assert not all(compare(a, c)[:2]), (n, "longer level not seen")
    print("comparison and reader agree with Gemini's own signals, all ten")


if __name__ == "__main__":
    if sys.argv[1] == "selftest": selftest()
    else: json.dump(run(int(sys.argv[1]), sys.argv[2]), open(sys.argv[3], "w"), indent=1)
