#!/usr/bin/env python3
"""Runs the locked programs of the second set against DeepSeek's signals by the rule in ../SCORING.md.   LAB_B=<lab-b checkout>
score2.py selftest [number]               comparison and readers on DeepSeek's own signals, no chip
score2.py smoke                           one run each way with A5, the message of the worked examples, which practice had already used
score2.py <number> talk|listen <out.json> [programs folder]"""
import json, multiprocessing as mp, os, random, sys
C = os.path.dirname(os.path.abspath(__file__)); B = os.path.dirname(C); sys.dont_write_bytecode = True
PROG = sys.argv[4] if len(sys.argv) > 4 else B + "/programs"
sys.path[:0] = [B + "/practice", PROG, C]
import deepseek_checker as D
NS = 1e9 / 60_000_000; TOL = 40.5                 # DeepSeek's 40 ns; its times are rounded to whole ns
ANSWER = {3: "ACK", 6: "ACK", 8: "ACK", 10: "TOK"}
SCALES = (1.0, 0.99, 1.01); REACT = (0, 100, 200)
pid = lambda n: "P%02d" % n
pads = lambda p: p if isinstance(p, list) else [p]
check = lambda n, m: D._compute_check(pid(n), m)


def edges(n, m, chk=None, **k):
    """DeepSeek's encode() as one list in time order [(ns, wire, level)], and the levels before it."""
    w = D._encode_raw(pid(n), m, check(n, m) if chk is None else chk, **k)
    return sorted((t, x, v) for x, l in w.items() for t, v in l["edges"]), {x: l["initial"] for x, l in w.items()}


def hang(n, m, chk=None, scale=1.0, s=0):
    """Which event each edge waits for, and how long: [(who, wire, level, ref, ns)]. Read off DeepSeek's list for a reaction of 150 ns and a hold of 100 ns, where no two causes coincide.
    The answer's fall hangs on the edge before it, its rise on its fall. An edge of the sender hangs on the last earlier edge of its own or rise of the answer.
    Without answers everything hangs on the first edge."""
    a = ANSWER.get(n); E, rest = edges(n, m, chk, scale=scale, r=150, s=100); out = []; at = {}
    for t, x, v in edges(n, m, chk, scale=scale, r=150, s=s)[0]: at.setdefault(x, []).append(t)
    T = [at[x].pop(0) for t, x, v in E]               # the same edges with the hold time s that is wanted
    for i, (t, x, v) in enumerate(E):
        J = [j for j in range(i) if E[j][0] < t]
        if not a: ref = 0 if i else -1
        elif x == a: ref = max(j for j in J if v == 0 or E[j][1] == a)
        else: ref = max((j for j in J if E[j][1] != a or E[j][2] == 1), key=lambda j: (E[j][0], E[j][1] == a, j), default=-1 if i == 0 else 0)
        out.append(("R" if x == a else "S", x, v, ref, T[i] - (T[ref] if ref >= 0 else T[i])))
    return out, rest


def window(n, ev, i, s0):
    """Allowed time after its reference for edge i. A reaction may take 0 to 200 ns: the answer's fall, and in P08 REQ let go after ACK."""
    who, x, v, ref, ns = ev[i]
    if x == ANSWER.get(n) and v == 0: return 0, 200
    if n == 8 and x == "REQ" and v == 1 and ev[ref][1] == "ACK": return 0, 200
    return ns, ns


def waves(log, w, t0):
    """The chip's pins as DeepSeek's kind of list, ns from t0."""
    out = {}
    for x, p in w.items():
        q = pads(p)[0]; lv = None; l = []; first = None
        for t, v in log:
            b = v >> q & 1
            if t < t0 or lv is None: lv = first = b
            elif b != lv: lv = b; l.append(((t - t0) * NS, b))
        out[x] = {"initial": first, "edges": l}
    return out


def compare(n, ev, rest, got, side, s0=0):
    """Edges of one side against DeepSeek's. -> (order right, all within 40 ns, worst ns beyond DeepSeek's time, first difference)"""
    T = []; L = {x: list(l["edges"]) for x, l in got.items()}; worst = 0; first = None
    for x in rest:
        if got[x]["initial"] != rest[x]: return False, False, 0, "%s rests at %d" % (x, got[x]["initial"])
    for i, (who, x, v, ref, ns) in enumerate(ev):
        if not L[x] or L[x][0][1] != v: return False, False, worst, "%s never went to %d (DeepSeek's edge %d)" % (x, v, i)
        t = L[x].pop(0)[0]; T.append(t)
        if who != side or ref < 0: continue
        lo, hi = window(n, ev, i, s0); d = t - T[ref]; off = max(lo - d, d - hi, 0); worst = max(worst, off)
        if off > TOL and not first: first = "%s edge %d (to %d): %.0f ns after its cause, DeepSeek has %s" % (x, i, v, d, ns if lo == hi else "0 to 200")
    extra = sum(map(len, L.values()))
    return (False, False, worst, "%d edges too many" % extra) if extra else (True, first is None, worst, first)


def value(b): return bytes(sum(x << i for i, x in enumerate(b[k:k + 8])) for k in range(0, len(b), 8))


def reader(n, g):
    """The bytes on the wires. P01 to P03: DeepSeek's own decode. The others: ours, from the text."""
    at = lambda x, t: D._level_at(g, x, t); fall = lambda x: D._falling_edges(g, x); rise = lambda x: D._rising_edges(g, x)
    if n < 4: r = getattr(D, "_decode_p%02d" % n)(g); return r["data"] if r["ok"] else None
    b = []; cnt = n in (7, 10)
    if n == 4:
        t = sorted({t for x in "AB" for t, _ in g[x]["edges"]}); G = [(0, 0), (0, 1), (1, 1), (1, 0)]; q = 2
        for a in t[1:]:                               # after the start; the last edge(s) lead to 00
            s = G.index((at("A", a), at("B", a))); b.append({1: 0, 3: 1}.get((s - q) % 4)); q = s
        if len(b) % 8 == 1: b.pop()                   # the way back to 00 is no bit
        if None in b: return None
    if n == 5:
        p = D._pulse_durations(g, "R", 0)[1:]
        while p:
            k = 2 if p[0][1] > 300 else 4
            if len(p) < k or any((d > 300) != (k == 2) for _, d in p[:k]): return None
            b.append(int(k == 2)); p = p[k:]
    if n == 6:
        for t in fall("STR")[1:]: b += [at("D1", t), at("D0", t)]
        if len(b) % 8: return None
        b = [x for k in range(0, len(b), 8) for x in b[k:k + 8][::-1]]
    if n == 7:
        p = D._pulse_durations(g, "R", 0)
        if p[0][1] < 700 or not 500 < p[-1][1] < 700: return None
        b = [int(d > 300) for _, d in p[1:-1]]
    if n == 8:
        f = fall("REQ")[1:-1]; b = [at("DAT", t) for t in f]
        if [at("CHK", t) for t in f] != [0] * (len(f) - 8) + [1] * 8: return None
    if n == 9:
        a, c = rise("A")[1:], rise("B")[1:]
        if len(a) != len(c): return None
        b = [int(y < x) for x, y in zip(a, c)]
        if [at("CHK", max(x, y)) for x, y in zip(a, c)] != [0] * (len(a) - 8) + [1] * 8: return None
    if n == 10: b = [at("DAT", t) for t in fall("REQ")[1:-1]]
    if len(b) < 16 or len(b) % 8: return None
    m = value(b); d = m[1:-1] if cnt else m[:-1]
    return d if check(n, d) == m[-1] and (not cnt or m[0] == len(d)) else None


# ---------------------------------------------------------------- with the chip
def make(n, way):
    import chip
    st = json.load(open(PROG + "/setup.json"))[str(n)][way]; c = chip.Chip(60_000_000)
    c.setup(st["engines"], PROG + "/" + json.load(open(PROG + "/setup.json"))[str(n)]["folder"]); c.d.bridge(st.get("bridge", 0)); return c, st


def feed(c, st, q):
    for e, b in q.items(): c.d.push(e, b[:16])
    c.d.start(sum(1 << e["engine"] for e in st["engines"])); c.run(60)
    return {e: b[16:] for e, b in q.items() if b[16:]}


def play(n, ev, w, mine, rng, jit, react=0, scale=1.0, phase=0.0):
    """The other side for the simulator. An answer: fall after react, length times scale."""
    a = ANSWER.get(n); out = []
    for who, x, v, ref, ns in ev:
        if x == a: ns = react if v == 0 else ns * scale
        m = 0 if who != mine else 2 if x == a else 1; p = pads(w[x])
        out.append((m, ref, sum(1 << q for q in p), p[0], v, 1, (ns + (phase if ref < 0 else 0)) / NS, rng.randint(-jit, jit) / NS if m and jit else 0))
    return out


def errs(c, st): return {e["engine"]: c.d.status(e["engine"])["err_count"] for e in st["engines"]}


def talk(n, m, scale, react, jit, seed):
    import host
    rng = random.Random(seed); c, st = make(n, "talk"); w = st["wires"]; ev, rest = hang(n, m); late = feed(c, st, host.send(n, m)); t0 = c.t
    if n in ANSWER: c.partner(play(n, ev, w, "R", rng, jit, react, scale), 0)
    for e, q in late.items(): c.d.write_all(e, q)
    # 4000 clocks more: every program rests a while before the message, so that all bytes can be handed over
    c.run(int(edges(n, m, r=200, s=200)[0][-1][0] * 1.1 / NS) + 4000); got = waves(c.log(), w, t0)
    sent = c.d.status(st["done"])["valid"] if "done" in st else 1; e = errs(c, st); push = c.clash; c.close()
    r = compare(n, ev, rest, got, "S"); read = False
    try: read = reader(n, got) == m
    except (IndexError, ValueError): pass
    why = r[3] or (None if read else "message not readable from the wires") or (None if sent else "not reported as sent") or ("errors %s" % e if any(e.values()) else None)
    return dict(read=bool(read and sent and not any(e.values())), answers=True, order=r[0], size=r[1], worst=r[2], why=why, push=push)


def listen(n, m, scale, s, jit, seed, flip=0):
    import host
    rng = random.Random(seed); c, st = make(n, "listen"); w = st["wires"]; a = ANSWER.get(n); chk = check(n, m) ^ flip
    ev, rest = hang(n, m, chk, scale, s); phase = rng.random() * NS
    if flip and n in (3, 10): ev[-1] = ev[-1][:4] + (400,)               # the text's answer to a wrong check; encode() has only the right one
    c.drive(c.t, {p: v for x, v in rest.items() if x != a for p in pads(w[x])}); c.run(5); feed(c, st, {}); c.run(400); t0 = c.t
    if a: t = play(n, ev, w, "S", rng, jit, phase=phase)
    else: t = [(1, -1, sum(1 << q for q in pads(w[x])), pads(w[x])[0], v, 1, (ns + phase) / NS, 0) for ns, x, v in edges(n, m, chk, scale=scale, jitter=jit, seed=seed)[0]]   # DeepSeek's list as it is, its jitter too
    c.partner(t, 0); rx = []; stop = c.t + int((edges(n, m, r=200, s=200)[0][-1][0] * 1.1 + 5000) / NS)
    while c.left() and c.t < stop: c.run(300); rx += c.d.read_all(st["read"])
    for _ in range(3): c.run(60); rx += c.d.read_all(st["read"])
    got = waves(c.log(), w, t0); h = host.receive(n, rx); e = errs(c, st); push = c.clash; c.close(); ans = True; r = (True, True, 0, None)
    if a:
        r = compare(n, ev, rest, got, "R")
        low = [d for _, d in D._pulse_durations(got, a, 0)]; E = [x[4] for x in ev if x[1] == a and x[2] == 1]
        ans = len(low) == len(E) and all(abs(p - q) < 100 for p, q in zip(low, E))
    ok = (h is None) if flip else (h == m and not any(e.values()))
    why = (None if ok else "host got %s, sent %s, errors %s" % (h and h.hex(), m.hex(), e)) or (None if ans else "a wrong answer: ") and "a wrong answer: %s" % r[3] or r[3]
    return dict(read=ok, answers=ans, order=r[0], size=r[1], worst=r[2], why=why, push=push)


def plan(n, way):
    """(kind, message, scale, reaction or hold, jitter, seed, flipped bit)"""
    a = n in ANSWER; o = []; k = 0
    for jit in ((0, 40) if way == "listen" or a else (0,)):
        for scale in (SCALES if way == "listen" or a else (1.0,)):
            for r in (REACT if (a if way == "talk" else n == 8) else (0,)):
                for m in D.MESSAGES: k += 1; o.append((way, n, m, scale, r, jit, 1000 * n + k, 0))
    if way == "listen":
        rng = random.Random("wrong %d" % n)
        for i, m in enumerate(D.MESSAGES): o.append((way, n, m, SCALES[i % 3], REACT[i % 3] if n == 8 else 0, 0, i, 1 << rng.randrange(8)))
    return o


def one(p):
    way, n, m, scale, r, jit, seed, flip = p
    return p, (talk(n, m, scale, r, jit, seed) if way == "talk" else listen(n, m, scale, r, jit, seed, flip))


def run(n, way):
    with mp.Pool(4) as pool: res = pool.map(one, plan(n, way), 8)
    good = [(p, r) for p, r in res if not p[7]]; bad = [(p, r) for p, r in res if p[7]]; out = dict(protocol=pid(n), way=way, runs=len(good))
    for q in ("read", "answers", "order", "size"): out[q] = sum(bool(r[q]) for p, r in good)
    out["same_signal"] = sum(r["order"] and r["size"] for p, r in good); out["worst_ns"] = round(max(r["worst"] for p, r in good), 1); out["clocks_both_pushing"] = max(r["push"] for p, r in res)
    for j in (0, 40):
        k = [r for p, r in good if p[5] == j]
        if k: out["jitter_%d" % j] = "%d of %d read, %d same signal" % (sum(r["read"] and r["answers"] for r in k), len(k), sum(r["order"] and r["size"] for r in k))
    if bad: out["wrong_check_refused"] = sum(r["read"] for p, r in bad); out["wrong_check_answered_right"] = sum(r["answers"] for p, r in bad)
    fine = out["read"] == out["answers"] == len(good) and all(r["read"] and r["answers"] for p, r in bad)
    out["verdict"] = "FAIL" if not fine else "PASS" if all(r["order"] and r["size"] for p, r in res) else "PARTIAL"
    out["misses"] = [dict(message=p[2].hex(), scale=p[3], reaction=p[4], jitter=p[5], seed=p[6], flipped=p[7], why=r["why"]) for p, r in res if not all(r[q] for q in ("read", "answers", "order", "size"))][:15]
    return out


def selftest(only=0):
    for n in [only] if only else range(1, 11):
        a = ANSWER.get(n); k = 0
        for m in D.MESSAGES:
            for scale in SCALES:
                for r in (REACT if a else (0,)):
                    for s in (REACT if n == 8 else (0,)):
                        ev, rest = hang(n, m, None, scale, s); g = D.encode(pid(n), m, scale=scale, r=r, s=s)
                        assert compare(n, ev, rest, g, "S")[0], (n, m, scale, r, s)          # the causes read off at 150 ns hold at every reaction time
                        for side in "SR": q = compare(n, ev, rest, g, side); assert q[1] and q[2] <= 5, (n, m, scale, r, s, side, q)
                        assert reader(n, g) == m, (n, m.hex(), scale, r, s, reader(n, g)); k += 1
            for f in (1, 128): assert reader(n, D._encode_raw(pid(n), m, check(n, m) ^ f)) is None, (n, "wrong check read")
        g = D.encode(pid(n), m); ev, rest = hang(n, m); x = max(rest, key=lambda y: len(g[y]["edges"]) * (y != a)); i = len(g[x]["edges"]) // 2; t, v = g[x]["edges"][i]
        for d in (60, -60): h = {y: dict(l, edges=list(l["edges"])) for y, l in g.items()}; h[x]["edges"][i] = (t + d, v); assert not compare(n, ev, rest, h, "S")[1], (n, "edge 60 ns off not seen")
        h = {y: dict(l, edges=list(l["edges"])) for y, l in g.items()}; h[x]["edges"][i:i] = [(t - 60, v), (t - 50, 1 - v)]; assert not compare(n, ev, rest, h, "S")[0], (n, "spike not seen")
        print(pid(n), k, "signals agree")


if __name__ == "__main__":
    if sys.argv[1] == "selftest": selftest(int((sys.argv + [0])[2]))
    elif sys.argv[1] == "smoke":
        for n in range(1, 11): print(pid(n), "talk", talk(n, b"\xa5", 1.0, 0, 0, 1), "\n    listen", listen(n, b"\xa5", 1.0, 0, 0, 1))
    else: json.dump(run(int(sys.argv[1]), sys.argv[2]), open(sys.argv[3], "w"), indent=1)
