"""CAN 2.0B (classic CAN): one message is one data frame at 500 kbit/s, standard (11-bit identifier) or extended (29-bit), with 1 to 8 data bytes, acknowledged.

Document: Bosch "CAN Specification 2.0", part B (https://weble.upc.edu/asig/ea/practica4/CAN20B.pdf). 500 kbit/s is the usual speed in cars and
machines; the timing room given below for edges and for the ACK is general knowledge.

WIRE  can_rx: the bus as logic, what a transceiver shows on its RXD pin. 0 = dominant, 1 = recessive. Any node may pull it to 0; nobody drives a 1, a
  pull-up does (wired AND). Rest = let go = recessive. One wire carries both directions; the transceiver's delay is left out.
BIT  2 us, plain levels (NRZ), most significant bit first in every field. A receiver lines up on the falling edges and looks at each bit
  70 to 87.5 % into it.

FRAME, standard:  SOF 0 | identifier, 11 bits | RTR 0 | IDE 0 | r0 0 | DLC, 4 bits | data, 8 x DLC bits | CRC, 15 bits | CRC delimiter 1 | ACK slot | ACK delimiter 1 | EOF, seven 1s
FRAME, extended:  SOF 0 | identifier bits 28..18, 11 bits | SRR 1 | IDE 1 | identifier bits 17..0, 18 bits | RTR 0 | r1 0 | r0 0 | DLC ... and on as above
  DLC = number of data bytes. After EOF come 3 more recessive bits (intermission) before anyone may send again.
  The top 7 bits of an identifier are never all 1.
CRC  over all bits from SOF to the end of the data (without stuff bits), polynomial 0x4599 (x^15+x^14+x^10+x^8+x^7+x^4+x^3+1), start 0:
  c = 0; for each bit b: f = b ^ (c >> 14 & 1); c = c << 1 & 0x7FFF; if f: c ^= 0x4599.
STUFFING  from SOF to the last CRC bit: after five equal bits in a row the sender puts in one bit of the opposite level, and the receiver takes it out. The stuff
  bit counts as the first of the next run. This holds for the last five CRC bits too (then the stuff bit comes before the CRC delimiter). Nothing is stuffed
  from the CRC delimiter on. The CRC is worked out without stuff bits, but is itself stuffed.
ACK  the sender lets go in the ACK slot; every receiver whose CRC check was right pulls it to 0 for that one bit.
EXAMPLE  standard, identifier 123, data 11 22: before stuffing  0 00100100011 0 0 0 0010 00010001 00100010, CRC 04B7. With stuff bits, to the last CRC bit:
  0001001000110000011000010001001000100000110010110111

m = {"ext": True or False, "id": number, "data": [1 to 8 bytes]}
TALK  the chip is the sender; class Partner is another node: it takes the frame in as described, and pulls the ACK slot low (from 100 ns after its start, for 2 us) if form,
  stuffing and CRC are right (the CRC delimiter is left to the reader). The bus is quiet from the start and nobody else wants to send, so there is no arbitration to lose. The frame should start within
  40 us and must go through at once.
LISTEN  the chip is a receiver and gives the ACK: the wire goes low between 0 and 500 ns after the start of the ACK slot, for 1.6 to 2.4 us. The sender's clock is off by up to 1 %
  (two nodes at 0.5 % each; the specification's most is 1.58 %).
rx = first a byte: 80 for extended, 00 for standard, plus the DLC; then the identifier, high byte first, as 2 bytes (standard) or 4 bytes (extended); then the
  data. The CRC is only a check. The example -> 02 01 23 11 22. Extended 12345678 with data AB -> 81 12 34 56 78 AB.
Left out: remote frames (hardly used; sigrok misreads those with a DLC above 0), error and overload frames, CAN FD.
READER  sigrok's own, at 500 kbit/s: prints every field and every stuff bit. It prints the CRC but does not check it; the card compares it."""
ID, WIRES, IDLE = "can", ["can_rx"], {"can_rx": None}
STACK, SHOW = "can:can_rx={can_rx}:nominal_bitrate=500000", "can=data:sof:eof:id:ext-id:full-id:ide:reserved-bit:rtr:srr:dlc:crc-sequence:crc-delimiter:ack-slot:ack-delimiter:stuff-bit:warnings"
LIMITS = [("can_rx", 0, 1900, 10_150), ("can_rx", 1, 1800, None)]         # one bit at least (the ACK slot may start late), five dominant bits at most
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["can_rx"]
BIT = 2000
def message(rng):
    ext = rng.random() < .5; base = rng.randrange(0x7F0)
    return dict(ext=ext, id=base << 18 | rng.randrange(1 << 18) if ext else base, data=[rng.randrange(256) for _ in range(rng.randint(1, 8))])
def num(v, n): return [v >> i & 1 for i in range(n - 1, -1, -1)]
def head(m):
    a = [0] + (num(m["id"] >> 18, 11) + [1, 1] + num(m["id"], 18) + [0, 0, 0] if m["ext"] else num(m["id"], 11) + [0, 0, 0])
    return a + num(len(m["data"]), 4)
def crc15(b):
    c = 0
    for x in b: f = x ^ c >> 14 & 1; c = c << 1 & 0x7FFF ^ (0x4599 if f else 0)
    return c
def body(m):
    """SOF to the last CRC bit, without stuff bits."""
    b = head(m) + [x for d in m["data"] for x in num(d, 8)]; return b + num(crc15(b), 15)
def stuffed(b):
    """[(bit, is it a stuff bit)]"""
    out, run = [], 0
    for x in b:
        run = run + 1 if out and out[-1][0] == x else 1; out.append((x, False))
        if run == 5: out.append((1 - x, True)); run = 1
    return out
def bits(m): return 8 * ((4 if m["ext"] else 2) + 2 + len(m["data"]) + 2)            # identifier, control bits, DLC, data, CRC
def show(m, ack):
    n = -1; out = []; i = m["id"]; d = m["data"]; last = len(body(m)) - 16; top = i >> 18 if m["ext"] else i; dlc = 35 if m["ext"] else 15
    at = {0: ["Start of frame"], 11: ["Identifier: %d (0x%x)" % (top, top)], 13: ["Identifier extension bit: %s frame" % ("extended" if m["ext"] else "standard")]}
    if m["ext"]:
        at[31] = ["Extended Identifier: %d (0x%x)" % (i & 0x3FFFF, i & 0x3FFFF), "Full Identifier: %d (0x%x)" % (i, i), "Substitute remote request: 1"]
        at[32], at[33], at[34] = ["Remote transmission request: data frame"], ["Reserved bit 1: 0"], ["Reserved bit 0: 0"]
    else: at[14] = ["Reserved bit 0: 0", "Remote transmission request: data frame"]
    at[dlc + 3] = ["Data length code: %d" % len(d)]
    at[last] = ["Data byte %d: 0x%02x" % x for x in enumerate(d)]
    at[last + 15] = ["CRC-15 sequence: 0x%04x" % crc15(body(m)[:-15])]
    for x, extra in stuffed(body(m)):
        if extra: out.append("%d" % x)
        else: n += 1; out += at.get(n, [])
    return out + ["CRC delimiter: 1", "ACK slot: " + ack, "ACK delimiter: 1", "End of frame"]
def lines(m): return show(m, "ACK")
def lines_alone(m): return show(m, "NACK")
def rx(m):
    n = 4 if m["ext"] else 2; return [0x80 * m["ext"] | len(m["data"])] + list(m["id"].to_bytes(n, "big")) + m["data"]
def duration(m): return 40_000 + (len(stuffed(body(m))) + 13) * BIT + 40_000
class Partner:
    """Another node: lines up on falling edges, looks at each bit 75 % into it, destuffs, checks form and CRC, acknowledges."""
    def __init__(s, m): s.level, s.edges, s.done, s.t = 1, [], False, None
    def see(s, ns, w):
        x = w["can_rx"]
        if x != s.level: s.level = x; s.edges.append((ns, x))
        if s.done or not s.edges: return []
        got = s.decode(ns)
        if got is None: return []
        s.done = True
        if not got: return []
        a = got + 100 - ns                                              # got = when the ACK slot starts
        return [(max(1, a), {"can_rx": 0}), (max(1, a) + BIT, {"can_rx": None})]
    def decode(s, now):
        """None = not over yet, 0 = broken, else the start of the ACK slot in ns."""
        t0, k, b, run, last, skip, n = s.edges[0][0], 0, [], 0, None, False, None; e = s.edges
        while True:
            if n is not None and len(b) == n and not skip: return 0 if crc15(b) else t0 + (k + 1) * BIT      # after the CRC delimiter
            at = t0 + k * BIT + 1500
            for t, x in e:                                              # line up on each falling edge that belongs to this bit
                if not x and abs(t - (t0 + k * BIT)) < 1000 and t > t0: t0, k = t, 0; at = t0 + 1500
            if at > now: return None
            x = [v for t, v in e if t <= at][-1]; k += 1
            if skip:
                if x == last: return 0
                skip, run, last = False, 1, x; continue
            run = run + 1 if x == last else 1; last = x; b.append(x); skip = run == 5
            if len(b) == 1 and x: return 0
            for ide, end in ((0, 19), (1, 39)):
                if len(b) == end and b[13] == ide and n is None: n = end + 8 * min(8, int("".join(map(str, b[-4:])), 2)) + 15
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The sender, which lets go in the ACK slot."""
    w, t, last = [x for x, _ in stuffed(body(m))] + [1], 40_000, 1; out = []
    for i, x in enumerate(w):
        if x != last: out.append((t + i * BIT, {"can_rx": None if x else 0})); last = x
    return out
