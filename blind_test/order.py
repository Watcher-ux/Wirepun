#!/usr/bin/env python3
"""The order the entries are tried in, from a number nobody can know in advance.
   python3 order.py <randomness of the drand round named in RULES.md>       prints the order; --round <UTC time> prints the round number"""
import calendar, hashlib, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) == 3 and sys.argv[1] == "--round":                  # drand's main chain: first round Jul 22 2020, then one every 30 s
    t = calendar.timegm(time.strptime(sys.argv[2], "%Y-%m-%dT%H:%MZ")); print(-(-(t - 1595431050) // 30) + 1); sys.exit()
if len(sys.argv) != 2: sys.exit(__doc__)
seed = sys.argv[1].strip().lower()
def draw(ids): return sorted(ids, key=lambda i: hashlib.sha256((seed + " " + i).encode()).hexdigest())
one = [l.rstrip("\n").split("\t") for l in open(HERE + "/LIST1.tsv")][1:]; two = [l.split("\t")[0] for l in open(HERE + "/LIST2.tsv")][1:]
print("# part\tplace\tid")
for part, ids in (("1 signals", [r[0] for r in one if r[2] in ("signal", "simple")]), ("2 messages", [r[0] for r in one if r[2] == "message"]), ("3 radio", two)):
    for k, i in enumerate(draw(ids)): print("%s\t%d\t%s" % (part, k + 1, i))
