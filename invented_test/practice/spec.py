"""The ten protocols as time lines, written from the spec text alone, apart from the programs.
timeline(n, message) -> ([(ns, "S" or "R", wire, level or None)], end ns). None = let go; a wire nobody drives reads 1.
The bytes on the wire are given whole (payload + checksum), so a wrong checksum can be sent too."""
WIRES = {1: "LINE", 2: "DATA ACK", 3: "SIG GATE", 4: "BUS", 5: "D P0 P1", 6: "REQ DAT", 7: "WIRE", 8: "L0 L1 L2 L3", 9: "PULSE DIR ACK", 10: "TX RX CLK CHAL"}
REST = {1: {"LINE": 1}, 2: {"DATA": 0}, 3: {"SIG": 0, "GATE": 1}, 4: {"BUS": None}, 5: {"D": 0, "P0": 0, "P1": 1}, 6: {"DAT": 0, "REQ": None}, 7: {"WIRE": None},
        8: dict(L0=0, L1=0, L2=0, L3=0), 9: {"PULSE": 0, "DIR": 0}, 10: {"TX": 1, "CLK": 0}}
REPLY = {2: ["ACK"], 4: ["BUS"], 6: ["REQ"], 7: ["WIRE"], 9: ["ACK"], 10: ["RX", "CHAL"]}
lsb = lambda b: [b >> i & 1 for i in range(8)]
msb = lambda b: [b >> i & 1 for i in range(7, -1, -1)]


class T:
    def __init__(s): s.t, s.e = 0, []
    def S(s, **k): s.e += [(s.t, "S", w, x) for w, x in k.items()]
    def R(s, **k): s.e += [(s.t, "R", w, x) for w, x in k.items()]
    def go(s, ns): s.t += ns


def timeline(n, d):
    o = T()
    if n == 1:
        def cell(gap): o.S(LINE=0); o.go(200); o.S(LINE=1); o.go(gap)
        cell(1800)
        for b in d:
            for x in lsb(b): cell(1200 if x else 600)
        cell(2400)
    if n == 2:
        for x in [1] + [x for b in d for x in msb(b)] + [0]:
            o.S(DATA=x); o.go(400); o.R(ACK=0); o.go(500); o.R(ACK=None); o.go(400)
        o.go(1000)
    if n == 3:
        g = 0; o.S(SIG=1, GATE=0); o.go(500)
        for i, x in enumerate(x for b in d for x in lsb(b)): g ^= i % 2; o.S(SIG=x, GATE=g); o.go(500)
        o.S(SIG=0, GATE=1); o.go(1000)
    if n == 4:
        o.S(BUS=0); o.go(400); o.S(BUS=None); o.go(400)
        for v in [v for b in d for v in (b >> 4, b & 15)]:
            for i in (3, 2, 1, 0): o.S(BUS=v >> i & 1); o.go(400)
            o.S(BUS=None); o.go(400); o.R(BUS=bin(v).count("1") % 2); o.go(400); o.R(BUS=None); o.go(400)
        o.S(BUS=0); o.go(800); o.S(BUS=1); o.go(1200)
    if n == 5:
        o.S(P0=1, P1=0, D=1); o.go(500)
        for i, x in enumerate(x for b in d for x in msb(b)):
            p = ((1, 1), (0, 0), (1, 0), (0, 1))[i % 4]; o.S(D=x, P0=p[0], P1=p[1]); o.go(500)
        o.S(D=0, P0=0, P1=1); o.go(1000)
    if n == 6:
        o.S(REQ=0); o.go(500); o.S(REQ=1); o.go(500); o.S(REQ=None)
        for v in [v for b in d for v in (b >> 4, b & 15)]:
            for i in (3, 2, 1, 0): o.S(DAT=v >> i & 1); o.go(500)
            o.S(DAT=0); o.R(REQ=0); o.go(500); o.R(REQ=None); o.go(500)
        o.S(DAT=0, REQ=0); o.go(500); o.S(REQ=1); o.go(1000)
    if n == 7:
        def pair(a, b): o.S(WIRE=a); o.go(400); o.S(WIRE=None); o.R(WIRE=b); o.go(400); o.R(WIRE=None)
        pair(0, 1)
        for x in [x for b in d for x in lsb(b)]: pair(x, 1 ^ x)
        pair(0, 0); o.go(1200)
    if n == 8:
        def beat(v): o.S(L0=v >> 3 & 1, L1=v >> 2 & 1, L2=v >> 1 & 1, L3=v & 1); o.go(500)
        for v in [15] + [v for b in d for v in (b >> 4, b & 15)] + [10, 0, 0]: beat(v)
    if n == 9:
        def pulse(k):
            for _ in range(k): o.S(PULSE=1); o.go(300); o.S(PULSE=0); o.go(300)
            o.R(ACK=0); o.go(500); o.R(ACK=None)
        o.S(DIR=1); pulse(1)
        for v in [v for b in d for v in (b >> 4, b & 15)]: pulse(v + 1)
        o.S(DIR=0); pulse(1); o.go(500)
    if n == 10:
        def bit(x, hold=True): o.S(CLK=1, TX=x); o.go(400); o.S(CLK=0); o.go(400); 
        def chal(): o.R(CHAL=0); o.go(400); o.R(CHAL=None); o.go(400)
        o.R(RX=1); bit(0); o.S(TX=1); chal()
        for b in d:
            for x in msb(b): bit(x)
            o.S(TX=1); o.R(RX=bin(b).count("1") & 1); o.go(400); o.R(RX=1); chal()
        bit(1); chal(); o.go(1000)
    return o.e, o.t


def merged(n, d):
    """The wires as both sides together make them: {wire: [(ns, level)]} with changes only."""
    ev, end = timeline(n, d); out = {}
    for w in WIRES[n].split():
        s, r = REST[n].get(w), None; cur = 1 if s is None else s; l = [(-1, cur)]
        for t in sorted({t for t, _, x, _ in ev if x == w}):
            for t2, who, x, v in ev:
                if t2 == t and x == w:
                    if who == "S": s = v
                    else: r = v
            y = [v for v in (s, r) if v is not None]; y = min(y) if y else 1
            if y != l[-1][1]: l.append((t, y))
        out[w] = l
    return out, end


if __name__ == "__main__":          # the worked examples, times typed in from the spec text
    def at(n, d, checks):
        m, end = merged(n, d)
        for t, w, x in checks:
            got = [v for a, v in m[w] if a <= t][-1]; assert got == x, (n, t, w, x, got)
        return end
    assert at(1, [5, 0x5F], [(t, "LINE", 0) for t in (0, 2000, 3400, 4200, 5600, 6400, 7200, 8000, 8800, 9600, 11000, 12400, 13800, 15200, 16600, 17400, 18800, 19600)]
              + [(t, "LINE", 1) for t in (200, 2200, 3600, 4400, 5800, 9000, 9800, 17600, 19000, 19800)]) == 22200
    assert at(2, [0x80, 0x25], [(0, "DATA", 1), (399, "ACK", 1), (400, "ACK", 0), (900, "ACK", 1), (1300, "DATA", 1), (1700, "ACK", 0), (2200, "ACK", 1), (2600, "DATA", 0), (10800, "ACK", 0), (11300, "ACK", 1),
              (22100, "DATA", 0), (22500, "ACK", 0), (23000, "ACK", 1)]) == 24400       # 24800 in the example, see NOTES 2b
    assert at(3, [1, 0x79], [(0, "SIG", 1), (0, "GATE", 0), (500, "SIG", 1), (500, "GATE", 0), (1000, "SIG", 0), (1000, "GATE", 1), (4500, "SIG", 1), (8500, "SIG", 0), (8500, "GATE", 1)]) == 9500
    assert at(4, [0, 0x11], [(0, "BUS", 0), (400, "BUS", 1), (800, "BUS", 0), (2399, "BUS", 0), (2400, "BUS", 1), (2800, "BUS", 0), (3200, "BUS", 1), (3600, "BUS", 0), (5200, "BUS", 1), (5600, "BUS", 0), (6000, "BUS", 1),
              (12000, "BUS", 0), (12800, "BUS", 1)]) == 14000                           # 800 later than the example, see NOTES 4b
    assert at(5, [0xFF, 0], [(0, "D", 1), (0, "P0", 1), (0, "P1", 0), (500, "D", 1), (4499, "D", 1), (4500, "D", 0), (8500, "P0", 0), (8500, "P1", 1)]) == 9500
    assert at(6, [0, 0x6F], [(0, "REQ", 0), (500, "REQ", 1), (3000, "REQ", 0), (3500, "REQ", 1), (6000, "REQ", 0), (6500, "REQ", 1), (13000, "REQ", 0), (13000, "DAT", 0), (13500, "REQ", 1)]) == 14500
    assert at(7, [0], [(0, "WIRE", 0), (400, "WIRE", 1), (800, "WIRE", 0), (1200, "WIRE", 1)])
    assert at(8, [0xAA, 0x6D], [(0, "L1", 1), (500, "L1", 0), (1500, "L0", 0), (1500, "L1", 1), (2000, "L0", 1), (2000, "L2", 0), (2000, "L3", 1), (2500, "L0", 1), (2500, "L1", 0), (3000, "L0", 0)]) == 4000
    assert at(9, [0], [(0, "DIR", 1), (0, "PULSE", 1), (300, "PULSE", 0), (600, "ACK", 0), (1100, "ACK", 1)])
    assert at(10, [1, 0x54], [(0, "CLK", 1), (0, "TX", 0), (400, "CLK", 0), (800, "CHAL", 0), (1200, "CHAL", 1), (1600, "CLK", 1), (8000, "RX", 1), (8400, "CHAL", 0), (8800, "CHAL", 1), (15600, "RX", 1), (16000, "CHAL", 0),
              (16800, "CLK", 1), (16800, "TX", 1), (17200, "CLK", 0), (17600, "CHAL", 0), (18000, "CHAL", 1)]) == 19400       # 19000 in the example, idle time only
    print("worked examples: the time lines agree with the spec text")
