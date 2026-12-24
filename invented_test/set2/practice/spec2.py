"""P01 to P10 as tables of events, written from SPECS_SET2.md, apart from the programs.
events(n, frame, r, s, good) -> [(side, wire, level, ref, ns)]: "S" sender or "R" receiver puts wire to level, ns after event ref (-1 = the start). wire None = only a moment in time.
r, s: functions that give the reaction times in ns. good: the receiver finds the check right (P03, P10)."""
NAMES = {1: "Glyph", 2: "Rendezvous", 3: "Echo", 4: "Twin-Rail", 5: "Chirp", 6: "Ladder", 7: "Run-Length", 8: "Handshake-Byte", 9: "Phase-Slip", 10: "Token-Pass"}
REST = {1: dict(CLK=0, DAT=0), 2: dict(R=1), 3: dict(REQ=1, DAT=0, ACK=1), 4: dict(A=0, B=0), 5: dict(R=1), 6: dict(D0=0, D1=0, STR=0, ACK=1), 7: dict(R=1),
        8: dict(REQ=1, DAT=0, CHK=0, ACK=1), 9: dict(A=0, B=0, CHK=0), 10: dict(REQ=1, DAT=0, TOK=1)}
ANSWER = {3: "ACK", 6: "ACK", 8: "ACK", 10: "TOK"}   # the wire the receiver drives
lsb = lambda d: [b >> i & 1 for b in d for i in range(8)]


def events(n, d, r=lambda: 0, s=lambda: 0, good=True):
    E = []
    def e(side, wire, val, ref, ns): E.append((side, wire, val, ref, ns)); return len(E) - 1
    S = lambda w, v, ref, ns: e("S", w, v, ref, ns)
    R = lambda w, v, ref, ns: e("R", w, v, ref, ns)
    if n == 1:
        z = S("CLK", 1, -1, 0); S("DAT", 1, z, 0); L = [(1200, None)]; k = 0; t = 1200; dat = []
        for b in lsb(d): dat += [(t, b), (t + 400, 1 - b)]; t += 800
        dat.append((t, 0)); c = [(200 * i, 1 - i % 2) for i in range(1, (t + 1200) // 200)]
        for a, w, v in sorted([(a, "DAT", v) for a, v in dat] + [(a, "CLK", v) for a, v in c]): S(w, v, z, a)
        S(None, 0, z, t + 1200)
    if n in (2, 7):
        st, one, end = (400, 600, 1000) if n == 2 else (800, 400, 600); z = S("R", 0, -1, 0); t = st; S("R", 1, z, t); t += 200
        for b in lsb(d): S("R", 0, z, t); t += one if b else 200; S("R", 1, z, t); t += 200
        S("R", 0, z, t); S("R", 1, z, t + end)
    if n == 3:
        z = S("REQ", 0, -1, 0); S("REQ", 1, z, 400); T = S(None, 0, z, 600)
        for b in lsb(d):
            S("DAT", b, T, 0); f = S("REQ", 0, T, 200); a = R("ACK", 0, f, r()); S("REQ", 1, f, 200); a = R("ACK", 1, a, 400 if b else 200); T = S(None, 0, a, 200)
        S("DAT", 0, T, 0); f = S("REQ", 0, T, 0); a = R("ACK", 0, f, r()); S("REQ", 1, f, 600); R("ACK", 1, a, 600 if good else 400)
    if n == 4:
        z = S("A", 1, -1, 0); S("B", 1, z, 0); t = 600; q = 2; G = [(0, 0), (0, 1), (1, 1), (1, 0)]
        for b in lsb(d): q = (q + (-1 if b else 1)) % 4; S("A", G[q][0], z, t); S("B", G[q][1], z, t); t += 400
        S("A", 0, z, t); S("B", 0, z, t); S(None, 0, z, t + 600)
    if n == 5:
        z = S("R", 0, -1, 0); S("R", 1, z, 800); t = 1000
        for b in lsb(d):
            h = 400 if b else 200
            for i in range(1600 // h): S("R", i % 2, z, t); t += h
        S(None, 0, z, t + 2000)
    if n == 6:
        z = S("STR", 1, -1, 0); S("D0", 1, z, 0); S("D1", 1, z, 0); T = S("STR", 0, z, 600)
        for v in [b >> i & 3 for b in d for i in (6, 4, 2, 0)]:
            S("D1", v >> 1, T, 0); S("D0", v & 1, T, 0); S("STR", 1, T, 200); f = S("STR", 0, T, 400); a = R("ACK", 0, f, r()); a = R("ACK", 1, a, 200); T = S(None, 0, a, 200)
        S("D1", 0, T, 0); S("D0", 0, T, 0); S(None, 0, T, 600)
    if n == 8:
        z = S("REQ", 0, -1, 0); u = S("REQ", 1, z, 400); T = S(None, 0, u, 200)
        for i, b in enumerate(lsb(d)):
            S("DAT", b, T, 0); S("CHK", int(i >= 8 * len(d) - 8), T, 0); f = S("REQ", 0, T, 200); a = R("ACK", 0, f, r()); a = R("ACK", 1, a, 200); u = S("REQ", 1, a, s()); T = S(None, 0, u, 200)
        S("DAT", 0, T, 0); S("CHK", 0, T, 0); f = S("REQ", 0, T, 0); a = R("ACK", 0, f, r()); S("REQ", 1, f, 600); R("ACK", 1, a, 600)
    if n == 9:
        z = S("A", 1, -1, 0); S("B", 1, z, 0); S("A", 0, z, 600); S("B", 0, z, 600); t = 800
        for i, b in enumerate(lsb(d)):
            if i == 8 * len(d) - 8: S("CHK", 1, z, t)
            S("AB"[b], 1, z, t); S("BA"[b], 1, z, t + 200); S("A", 0, z, t + 400); S("B", 0, z, t + 400); t += 800
        S("CHK", 0, z, t - 400); S(None, 0, z, t + 200)
    if n == 10:
        T = S(None, 0, -1, 0)
        for b in [0] + lsb(d):
            S("DAT", b, T, 0); f = S("REQ", 0, T, 200); a = R("TOK", 0, f, r()); S("REQ", 1, f, 200); a = R("TOK", 1, a, 200); T = S(None, 0, a, 200)
        S("DAT", 0, T, 0); f = S("REQ", 0, T, 0); a = R("TOK", 0, f, r()); S("REQ", 1, f, 600); R("TOK", 1, a, 600 if good else 400)
    return E


def visible(n, ev):
    """Which events really change their wire."""
    lv = dict(REST[n]); out = []
    for side, w, v, ref, ns in ev: out.append(w is not None and lv[w] != v); lv[w] = v
    return out


if __name__ == "__main__":                       # the worked examples in the spec's own words
    import os, re, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../programs"); import host
    txt = open(os.path.dirname(os.path.abspath(__file__)) + "/../../SPECS_SET2.md").read(); k = 0
    for sec in re.split(r"\n(?=## P)", txt)[1:]:
        n = int(sec[4:6]); ev = events(n, host.frame(n, b"\xa5")); t = []; vis = visible(n, ev)
        for side, w, v, ref, ns in ev: t.append((t[ref] if ref >= 0 else 0) + ns)
        for m in re.finditer(r"^`(\w+): (?:\d before 0; )?(\d@.*)`$", sec, re.M):
            lv = REST[n][m[1]]; want = []
            for x in m[2].split(", "):
                v, a = map(int, x.split("@"))
                if v != lv: want.append((a, v)); lv = v
            assert sorted((t[i], ev[i][2]) for i in range(len(ev)) if vis[i] and ev[i][1] == m[1]) == want, (n, m[1]); k += len(want)
        assert max(t) == int(re.findall(r"Message ends at t=(\d+)", sec)[-1]), (n, max(t))
    print("all ten worked examples: %d edges agree with the text" % k)
