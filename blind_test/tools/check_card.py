#!/usr/bin/env python3
"""Does the outside reader read the card's own signal? Also writes the brief: the card without its reference signal.
   check_card.py cards/<id>.py [messages]"""
import os, random, sys
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, B + "/judge"); sys.dont_write_bytecode = True
import judge
MARK = "# ---- the reference signal: not shown to the program writer ----"
p = sys.argv[1]; c = judge.load(p, "card"); n = int(sys.argv[2]) if len(sys.argv) > 2 else 40; bad = 0; long = 0
txt = open(p).read(); assert txt.count(MARK) == 1 and "def reference" in txt.split(MARK)[1], "put reference() and its helpers under the line: " + MARK
assert "class Partner" not in txt.split(MARK)[1], "Partner goes above the line: the program writer needs it"
assert c.ID == os.path.basename(p)[:-3], "ID must match the file name"
for i in range(n):
    m = c.message(random.Random("check %d" % i)); got = judge.alone(c, m); want = getattr(c, "lines_alone", c.lines)(m); long = max(long, c.duration(m))
    r = c.reference(m); t = [x[0] for x in r]; assert t == sorted(t), "reference times go backwards"; assert t[-1] < c.duration(m), "duration too short"
    assert isinstance(c.bits(m), int) and all(0 <= b < 256 for b in c.rx(m))
    if got != want:
        bad += 1
        if bad < 4: print("message", m, "\n  read", got, "\n  want", want)
print("%s: reader and card agree on %d of %d messages; longest run %.3g ms" % (c.ID, n - bad, n, long / 1e6))
if not bad: open(B + "/briefs/%s.py" % c.ID, "w").write(txt.split(MARK)[0]); print("brief written")
sys.exit(bool(bad))
