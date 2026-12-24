#!/usr/bin/env python3
"""Not part of the score. Some listeners must answer with something that depends on what they just heard. In the judge the host loads
that answer before the message arrives. Here it doesn't: the host works it out from the bytes the chip has handed over so far, and only
then sends it.   live_answer.py <id> <bytes needed> [messages]"""
import json, os, random, sys
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, B + "/judge"); sys.dont_write_bytecode = True
import judge
i, need = sys.argv[1], int(sys.argv[2]); n = int(sys.argv[3]) if len(sys.argv) > 3 else 20; d = B + "/programs/" + i
c = judge.load(os.path.dirname(B) + "/sealed/%s.py" % i, "card"); h = judge.load(d + "/host.py", "host"); st = json.load(open(d + "/setup.json"))["listen"]; good = 0
for k in range(n):
    rng = random.Random("live %s %d" % (i, k)); m = c.message(rng); off = 1 + rng.uniform(-1, 1) * c.CLOCK_ERROR; s = judge.Side(c, st, d, h); feed = {e["engine"]: [] for e in st["engines"]}; done = []
    pump = s.pump
    def live(f):
        pump(f); got = [b for e in s.rx for b in s.rx[e]]
        if len(got) >= need and not done:
            done.append(s.c.t); a = h.listen_pack(m)
            if i == "usb_power_delivery": a = h.listen_pack(got[:2])           # from the received header alone
            for e, q in a.items(): feed[e] += list(q)
            pump(f)
    s.pump = live
    s.go(feed, [(0, c.IDLE)] + [(t * off, lv) for t, lv in c.reference(m)], c.duration(m) * 1.05)
    ok = s.read(off) == c.lines(m) and list(h.unpack(s.rx)) == list(c.rx(m)) and not s.c.clash and not sum(s.c.d.status(e)["err_count"] for e in s.rx); good += ok
    if not ok: print(k, m, s.read(off)[:20], c.lines(m)[:20])
    s.c.close()
print(i, "answer worked out live: %d/%d" % (good, n))
