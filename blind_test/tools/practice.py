#!/usr/bin/env python3
"""The program writer's own try-out. It never sees the card's reference signal.   practice.py <id> [messages]
TALK    as the judge does it, on practice messages.
LISTEN  plays back what the program's own talk side just sent (clock off by up to CLOCK_ERROR) to its listen side."""
import json, os, random, sys
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, B + "/judge"); sys.dont_write_bytecode = True
import judge, sig
i = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 6; d = B + "/programs/" + i
c = judge.load(B + "/briefs/%s.py" % i, "brief"); h = judge.load(d + "/host.py", "host"); st = json.load(open(d + "/setup.json")); tot = {}
for k in range(n):
    rng = random.Random("practice %d" % k); m = c.message(rng); part = getattr(c, "Partner", None); tr = None
    if "talk" in st:
        s = judge.Side(c, st["talk"], d, h); s.go({e: list(b) for e, b in h.pack(m).items()}, [], c.duration(m), part and part(m))
        got, want, bad = s.read(), c.lines(m), s.limits(); stray = [w for w in range(16) if s.c.used >> w & 1 and w not in s.wires + list(st["talk"].get("helper_wires", []))]
        extra = 8 * s.pushed - c.bits(m) - 8 * len(getattr(h, "FIXED", [])); ok = got == want and not bad and not stray and not s.c.clash and extra <= 0
        tot.setdefault("talk", []).append(ok); tr = [(t * 1e9 / s.hz, {x: w >> y & 1 for x, y in zip(s.names, s.wires)}) for t, w in s.trace()]
        if not ok and tot["talk"].count(False) < 3: print("talk", k, "message", m, "\n  read", got[:30], "\n  want", want[:30], "\n  limits", bad[:4], "undeclared wires", stray, "clash", s.c.clash, "extra bits", extra,
                         "\n  engines", [(e["engine"], s.c.d.status(e["engine"])) for e in st["talk"]["engines"]])
        s.c.close()
    if "listen" in st and tr:
        off = 1 + rng.uniform(-1, 1) * getattr(c, "CLOCK_ERROR", .01); s = judge.Side(c, st["listen"], d, h); od = getattr(c, "OPEN_DRAIN", [])
        ref, last = [(0, c.IDLE)], {}
        for t, lv in tr:
            new = {w: (None if x and w in od else x) for w, x in lv.items() if last.get(w) != x and w not in getattr(c, "LISTENER_DRIVES", [])}; last = lv
            if new: ref.append((t * off + 1000, new))
        s.go({e: list(b) for e, b in getattr(h, "listen_pack", lambda m: {})(m).items()}, ref, c.duration(m) * 1.05)
        have, errs = list(h.unpack(s.rx)), [s.c.d.status(e) for e in s.rx]; got = s.read(off); ok = have == list(c.rx(m)) and not any(e["err_count"] for e in errs) and got == c.lines(m)
        tot.setdefault("listen", []).append(ok)
        if not ok and tot["listen"].count(False) < 3: print("listen", k, "message", m, "clock", round(off, 4), "\n  host got", have, "\n  want    ", list(c.rx(m)), "\n  bus read", got[:20], "\n  engines", errs)
        s.c.close()
print(i, {k: "%d/%d" % (sum(v), len(v)) for k, v in tot.items()})
