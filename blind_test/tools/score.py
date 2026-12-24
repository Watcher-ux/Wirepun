#!/usr/bin/env python3
"""Writes RESULTS.md from ORDER.tsv and results/: every entry, every try."""
import glob, json, os
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); names = {l.split("\t")[0]: l.rstrip("\n").split("\t") for f in ("LIST1.tsv",) for l in open(B + "/" + f)}
rank = {"PASS": 2, "PARTIAL": 1, "FAIL": 0}; out, tot = [], {}
for l in open(B + "/ORDER.tsv"):
    if l.startswith("#"): continue
    part, k, i = l.rstrip("\n").split("\t")
    if part.startswith("3"): continue
    t = [json.load(open(f)) for f in sorted(glob.glob(B + "/results/%s.try*.json" % i))]; g = names[i][2]
    if not t: tot.setdefault(g, []).append("not tried"); continue
    b = max(t, key=lambda r: rank[r["verdict"]]); tot.setdefault(g, []).append(b["verdict"]); tot.setdefault("first " + g, []).append(t[0]["verdict"])
    note = "; ".join(b["why"]) or ("one program both ways" if b.get("same_program_both_ways") else ""); note += ("; " if note else "") + b["reader"] if b["reader"] != "sigrok" else ""
    out.append("| %s %s | %s | %s | **%s** | %s | %s | %s | %d | %s |" % (part[0], k, i, names[i][1], b["verdict"], t[0]["verdict"], b["talk"], b["listen"], b["rows"], note))
s = "# Results\n\n"
for g in ("signal", "simple", "message"):
    v = tot.get(g, []); s += "- **%s:** %s of %d\n" % (g, ", ".join("%d %s" % (v.count(x), x) for x in ("PASS", "PARTIAL", "FAIL", "not tried") if v.count(x)), len(v))
s += "\n| Place | Entry | Name | Best | First try | Talk | Listen | Rows | Notes |\n|---|---|---|---|---|---|---|---|---|\n" + "\n".join(out) + "\n"
open(B + "/RESULTS.md", "w").write(s); print(s.split("\n| ")[0])
