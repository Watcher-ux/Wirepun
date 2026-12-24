#!/usr/bin/env python3
"""Judges one submission.   python3 judge/judge.py <card.py> <program folder> [--rounds 20] [--out results]

TALK    the chip sends random messages; sigrok reads the wires and must read exactly the card's lines.
LISTEN  the card's own reference signal is played to the chip. sigrok must read that signal first (else the card
        is at fault, not the program); then the chip must hand the host the right bytes.
The messages come from a hash of the submitted files, so nobody knows them before the files are final."""
import argparse, hashlib, importlib.util, json, os, random, sys, time
sys.dont_write_bytecode = True
import chip, sig


HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def allowed(name):
    """Listed entries are judged only on the frozen chip. Until then only the trial cards run."""
    lock = json.load(open(HERE + "/CHIP.json"))
    listed = {l.split("\t")[0]: l.rstrip("\n").split("\t") for f in ("LIST1.tsv", "LIST2.tsv") for l in open(HERE + "/" + f)}
    if lock["frozen"] and chip_hash() != lock["verilog_sha256"]: sys.exit("this is not the frozen chip: the Verilog in src/ differs")
    if name in listed and not lock["frozen"] and listed[name][-1] != RUN: sys.exit(name + " is on the list and the chip is not frozen yet")
    return listed[name][-1] if name in listed and "slow only" in listed[name] else ""


RUN = "the repo already runs it, so it can't be blind"


def load(path, name):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


def digest(paths):
    h = hashlib.sha256()
    for p in sorted(paths): h.update(os.path.basename(p).encode() + b"\0" + open(p, "rb").read() + b"\0")
    return h.hexdigest()


def chip_hash(): return digest([os.path.join(chip.LAB, "src", f) for f in os.listdir(chip.LAB + "/src") if f.endswith(".v")])


class Side:
    """One direction of one submission: the chip, the wires and the card's partner, run for one message."""
    def __init__(s, card, cfg, where, host, dump=None):
        s.card, s.cfg, s.host, s.names = card, cfg, host, card.WIRES
        s.hz = cfg.get("clock_hz", 60_000_000)
        if not 0 < s.hz <= 60_000_000: raise SystemExit("clock must be 60 MHz or less")
        s.wires = [cfg["wires"][n] for n in s.names]; s.c = chip.Chip(s.hz, dump); s.rows = s.c.setup(cfg["engines"], where)
        s.mask = sum(1 << e["engine"] for e in cfg["engines"]); s.rx = {e: [] for e in cfg.get("read", [])}; s.pushed = 0
    def ck(s, ns): return round(ns * s.hz / 1e9)
    def pump(s, feed):
        for e, q in feed.items():
            while q:
                room = 16 - s.c.d.read_regs(0x89 + 0x20 * e, 1)[0]
                if room <= 0: break
                s.c.d.push(e, q[:room]); s.pushed += len(q[:room]); del q[:room]
        for e in s.rx: s.rx[e] += s.c.d.read_all(e)
    def go(s, feed, ref, total_ns, partner=None):
        """feed {engine: bytes}, ref [(ns, {wire: level})] from the engines' start, total_ns how long to run."""
        s.pump(feed); s.t0 = s.c.t; s.c.d.start(s.mask); t0 = s.live = s.c.t; end = t0 + s.ck(total_ns) + 200
        for ns, lv in ref: s.c.drive(t0 + 100 + s.ck(ns), {s.wires[s.names.index(n)]: x for n, x in lv.items()})
        pend, step = [], max(200, s.ck(total_ns) // 400); nxt = s.c.t
        while s.c.t < end:
            if partner is None: s.c.run(min(step, end - s.c.t))
            else:
                s.c.run(max(1, min(step, end - s.c.t)), True)
                w = s.now(); ns = (s.c.t - t0) * 1e9 / s.hz
                for dt, lv in partner.see(ns, {n: w >> x & 1 for n, x in zip(s.names, s.wires)}) or ():
                    s.c.drive(s.c.t + max(1, s.ck(dt)), {s.wires[s.names.index(n)]: x for n, x in lv.items()})
            if s.c.t >= nxt and (s.rx or any(feed.values())): s.pump(feed); nxt = s.c.t + step
        s.pump(feed); s.log = s.c.log(); s.end = s.c.t
    def now(s): return s.c.log()[-1][1]
    def trace(s):
        """The recording from the engines' start on. No program holds the pins before that, so they float up. A wire that goes to
        the card's resting level within 100 clocks of the start is shown at that level from the beginning: the way there is no signal."""
        before = [w for t, w in s.log if t <= s.t0]; tr = [(0, before[-1])] + [(t - s.t0, w) for t, w in s.log if t > s.t0]
        for n, x in s.card.IDLE.items():
            if x is None: continue
            b = s.wires[s.names.index(n)]; k = next((i for i, (t, w) in enumerate(tr) if w >> b & 1 == x), None)
            if k and tr[k][0] <= s.live - s.t0 + 102: tr[:k] = [(t, w ^ 1 << b) for t, w in tr[:k]]
        return tr
    def read(s, off=1.0): return sig.read(s.trace(), s.wires, s.names, s.end - s.t0, s.hz * off, s.card.STACK, s.card.SHOW)
    def limits(s):
        """Every level the card gives limits for must keep them: LIMITS = [(wire, level or None, min ns, max ns or None)]."""
        bad = []
        for n, lev, lo, hi in getattr(s.card, "LIMITS", []):
            for x, t, d in sig.pulses(s.trace(), s.wires[s.names.index(n)], s.end - s.t0):
                ns = d * 1e9 / s.hz
                if (lev is None or x == lev) and (ns < lo or hi and ns > hi): bad.append("%s=%d for %.0f ns" % (n, x, ns))
        return bad


def alone(card, msg):
    """What sigrok reads in the card's own signal, with no chip on the wires."""
    w, log = {n: 1 for n in card.WIRES}, []
    for ns, lv in [(0, card.IDLE)] + card.reference(msg):
        w.update({n: 1 if x is None else x for n, x in lv.items()}); log.append((round(ns * .06), sum(w[n] << i for i, n in enumerate(card.WIRES))))
    return sig.read(log, list(range(len(w))), card.WIRES, round(card.duration(msg) * .06), 60e6, card.STACK, card.SHOW)


def one(card, cfg, where, host, way, msg, rng, dump=None):
    s = Side(card, cfg, where, host, dump); part = getattr(card, "Partner", None); note = {}
    want = card.lines(msg)
    if way == "talk":
        s.go({e: list(b) for e, b in host.pack(msg).items()}, [], card.duration(msg), part and part(msg))
        got = s.read(); bad = s.limits(); ok = got == want and not bad
        note = dict(pushed_bits=8 * s.pushed, message_bits=card.bits(msg), limits=bad[:3])
    else:
        off = 1 + rng.uniform(-1, 1) * getattr(card, "CLOCK_ERROR", 0.01)
        late = rng.random() * 50                               # and the signal starts anywhere within a clock
        ref = [(0, card.IDLE)] + [(late + ns * off, lv) for ns, lv in card.reference(msg)]
        s.go({e: list(b) for e, b in getattr(host, "listen_pack", lambda m: {})(msg).items()}, ref, card.duration(msg) * 1.05)
        got = s.read(off)                               # in the sender's clock: some decoders don't follow a clock that is off
        if got != want and alone(card, msg) != getattr(card, "lines_alone", card.lines)(msg): note["card_fault"] = True
        have = list(host.unpack(s.rx)); errs = sum(s.c.d.status(e)["err_count"] for e in s.rx)
        ok = got == want and have == list(card.rx(msg)) and errs == 0
        note.update(read_bits=8 * sum(map(len, s.rx.values())), message_bits=card.bits(msg), host_got=bytes(have).hex(), host_want=bytes(card.rx(msg)).hex(), errors=errs)
    note.update(sigrok_read=got[:40], sigrok_want=want[:40], rows=s.rows)
    if s.c.clash: ok = False; note["clash"] = s.c.clash    # chip and outside pushed one wire both ways
    stray = [w for w in range(16) if s.c.used >> w & 1 and w not in s.wires + list(cfg.get("helper_wires", []))]
    if stray: ok = False; note["undeclared_wires"] = stray # it drove a wire that the setup doesn't mention
    s.c.close(); return ok, note


def main():
    a = argparse.ArgumentParser(); a.add_argument("card"); a.add_argument("program"); a.add_argument("--rounds", type=int, default=20)
    a.add_argument("--out"); a.add_argument("--dump", help="write the first talk run's pins, for compare_icarus.sh"); a = a.parse_args(); t0 = time.time()
    card = load(a.card, "card"); host = load(a.program + "/host.py", "host"); st = json.load(open(a.program + "/setup.json"))
    cap = allowed(card.ID); n = 1
    while a.out and os.path.exists("%s/%s.try%d.json" % (a.out, card.ID, n)): n += 1
    if n > 3: sys.exit(card.ID + " has had its 3 tries")
    files = [os.path.join(a.program, f) for f in os.listdir(a.program) if f.endswith((".pasm", ".py", ".json"))]
    r = dict(id=card.ID, frozen=json.load(open(HERE + "/CHIP.json"))["frozen"], card=digest([a.card]), program=digest(files), chip=chip_hash(), rounds=a.rounds,
             reader="own reader" if callable(card.STACK) else "rtl_433" if card.STACK.startswith("rtl_433 ") else "sigrok")
    seed = r["card"] + r["program"]; coded = False
    fixed = getattr(host, "FIXED", [])                      # bytes the host sends the same way in every message, 2 at most
    if len(fixed) > 2: sys.exit("host.py: at most 2 fixed bytes")
    for way in ("talk", "listen"):
        if way not in st: r[way] = "not offered"; continue
        rng = random.Random(seed + way); good = 0; first = None
        for i in range(a.rounds):
            ok, note = one(card, st[way], a.program, host, way, card.message(rng), rng, a.dump if way == "talk" and not i else None)
            if note.get("card_fault"): sys.exit("CARD FAULT: sigrok can't read the card's own signal: %s" % note)
            good += ok; first = first or (None if ok else dict(round=i, **note))
            coded |= note["pushed_bits" if way == "talk" else "read_bits"] > note["message_bits"] + 8 * len(fixed)
        r[way] = "%d/%d" % (good, a.rounds); r["rows"] = max(r.get("rows", 0), note["rows"])
        if first: r["first_failure_" + way] = first
    full = "%d/%d" % (a.rounds, a.rounds)
    t, l = r["talk"] == full, r["listen"] == full; needs = getattr(card, "WAYS", ("talk", "listen"))
    both = all({"talk": t, "listen": l}[w] for w in needs); why = []
    if coded: why.append("more bits passed between host and chip than the message has, so the host did part of the signal's work")
    if cap or getattr(card, "CAP", ""): why.append("slowed down: " + cap if cap else card.CAP)
    if not both and (t or l): why.append("only %s works" % ("talking" if t else "listening"))
    r["verdict"] = "FAIL" if not (t or l) else "PARTIAL" if why else "PASS"; r["why"] = why
    if both and all(w in st for w in ("talk", "listen")):
        r["same_program_both_ways"] = {e["file"] for e in st["talk"]["engines"]} == {e["file"] for e in st["listen"]["engines"]}
    r["seconds"] = round(time.time() - t0, 1); print(json.dumps(r, indent=1))
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        json.dump(r, open("%s/%s.try%d.json" % (a.out, card.ID, n), "w"), indent=1)


if __name__ == "__main__": main()
