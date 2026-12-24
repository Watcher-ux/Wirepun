"""Siemens SDA 2506-5, a 128 x 8 bit EEPROM on three wires: one message is one whole READ of a byte, or one whole STORE (erase, then write), at 25 kHz.

Document: Siemens datasheet "SDA 2506-5 Nonvolatile Memory 1-Kbit E2PROM" (text and timing table read at
https://zagroselec.ir/STFiles/GetAppDocument/1/True/88ab140b-f0a7-4d46-b6f4-c356d3793749.pdf and
https://manualmachine.com/siemens/sda25065/4314083-datasheet). The figures weren't readable, only the text and the table; where the
table's columns were unclear, the 2.5 us data delay is taken as the longest one.

Wires:
    ce    chip enable, active LOW, driven by the controller, rests 1
    clk   clock (the datasheet's phi), driven by the controller, rests 0
    d     data, both ways, with a pull-up; rests let go = 1. The controller sends the control word on it, the memory answers a read on it.
          The memory's output is open drain: it pulls low for a 0 and lets go for a 1. The controller must let go of d during a read.
A clock pulse is clk 0 -> 1 -> 0. Here clk is high 20 us and low 20 us. Everything goes LEAST significant bit first.

CONTROL WORD, sent while ce = 1, one bit per clock pulse. d is steady from before the rising edge until at least 2.5 us after the
falling edge (the memory takes it around the falling edge, sigrok at the rising edge); the controller changes it while clk is low.
    READ    8 bits:  A0 A1 ... A6, then CB = 0
    STORE  16 bits:  D0 D1 ... D7, then A0 ... A6, then CB = 1
The memory keeps the last 16 bits; what they mean is settled when ce falls.
READ    after the 8 bits (clk = 0) the controller lets go of d and takes ce to 0. Then 8 clock pulses: the falling edge of the first brings D0
        onto d, that of the second D1, ... that of the eighth D7. The memory has the new level on d within 2 us after the falling edge (the
        datasheet: 2.5 us; sigrok looks a little early) and holds it until the next falling edge. The controller takes each bit late in the low time
        after that falling edge. Then ce goes back to 1, at least 20 us after the last falling edge, and the memory lets go of d within 5 us.
STORE   after the 16 bits, two programming steps, without sending the word again:
          erase:  d = 1, then ce to 0, then one clock pulse (the "start pulse"), wait, ce to 1
          write:  d = 0, then ce to 0, then one start pulse, wait, ce to 1, let go of d
        d keeps its level from at least 10 us before ce falls until at least 2.5 us after the falling edge of the start pulse (the card's own signal:
        until ce rises). ce stays low for 12 ms in each step (allowed 10 to 20 ms, counted from the falling edge of the start pulse to ce rising).
        Between the steps ce is 1 for 100 us (allowed: 20 us or more). There are no other clock pulses.
Order at ce: clk is 0 when ce changes, and at least 5 us pass between an edge of ce and an edge of clk, 10 us between ce and d (the memory's
letting go apart).
Allowed when talking: clk high 10 to 60 us, clk low 10 us or more; ce and d never shorter than 10 us. (The datasheet allows clk high from 2.5
us and low from 5 us; 10 us is this card's limit, because sigrok's reader takes d too soon after the clock when the shortest pulse is shorter.)
The judge checks that ce is never low for more than 20.5 ms, but can't tell a programming step that is too short, so keep to the 10 ms.
There is no checksum and no acknowledge.

Message: m = {"store": True/False, "addr": 0..127, "data": 0..255}. In a READ, data is what the memory answers.
Talk: the chip is the controller; the card's partner is the memory and answers a READ.
Listen: the chip is the memory. For a READ it answers with m["data"], which its host gives it beforehand; it answers any address with that byte.
Bytes (rx), what the memory's host gets, once per message: CB and address as one byte: CB << 7 | addr; then, only for a STORE, the data. The two
programming steps add nothing. Examples: STORE of 5A at address 13 (hex) -> 93 5A. READ of address 13 -> 13.
On the wire that STORE is d = 0 1 0 1 1 0 1 0, 1 1 0 0 1 0 0, 1.

sigrok prints each bit of the control word at its clock, address and CB when ce falls, then for a READ the 8 bits and the byte, for a STORE
"Erase" and "Write" as ce rises at the end of each step. It doesn't show the start pulses."""
ID, WIRES, IDLE = "sda2506", ["ce", "clk", "d"], {"ce": 1, "clk": 0, "d": None}
STACK, SHOW = "sda2506:clk={clk}:d={d}:ce={ce}", "sda2506=cmdbit:databit:cmd:data:warnings"
LIMITS = [("clk", 1, 10_000, 60_000), ("clk", 0, 10_000, None), ("ce", 0, 10_000, 20_500_000), ("ce", 1, 10_000, None), ("d", None, 10_000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["d"]                                        # a pull-up is there; the controller may also drive d high while it sends
def message(rng): return dict(store=rng.random() < .5, addr=rng.randrange(128), data=rng.randrange(256))
def bits(m): return 24                                    # CB 8, address 8, data 8
def word(m): return ([m["data"] >> i & 1 for i in range(8)] if m["store"] else []) + [m["addr"] >> i & 1 for i in range(7)] + [int(m["store"])]
def lines(m, answer=None):
    a, d = m["addr"], m["data"] if answer is None else answer; out = ["%d" % b for b in word(m)]
    if not m["store"]: return out + ["addr: %02X" % a, "CB: 00", "read: %02X" % a, "read"] + ["%d" % (d >> i & 1) for i in range(8)] + ["%02X" % d]
    return out + ["addr: %02X" % a, "CB: 01", "Erase: %02X" % a, "addr: %02X" % a, "CB: 01", "data: %02X" % d, "Write to %02X: %02X" % (a, d)]
def lines_alone(m): return lines(m) if m["store"] else lines(m, 255)       # no memory there: d stays high
def rx(m): return [m["store"] << 7 | m["addr"]] + ([m["data"]] if m["store"] else [])
def duration(m): return 100_000 + (16 * 40_000 + 2 * 12_300_000 + 400_000 if m["store"] else 16 * 40_000 + 400_000)
class Partner:
    """The memory. After a control word with CB = 0 it puts the next bit on d 300 ns after each falling edge of clk with ce low."""
    def __init__(s, m): s.data = m["data"]; s.ce, s.clk = 1, 0; s.w = []; s.n = None
    def see(s, ns, w):
        act = []
        if w["ce"] and s.clk and not w["clk"]: s.w.append(w["d"])                       # control word
        elif s.ce and not w["ce"]: s.n = 0 if len(s.w) >= 8 and s.w[-1] == 0 else None
        elif not s.ce and w["ce"]: act = [(1000, {"d": None})]; s.n = None
        elif not w["ce"] and s.clk and not w["clk"] and s.n is not None and s.n < 8:
            act = [(300, {"d": None if s.data >> s.n & 1 else 0})]; s.n += 1
        s.ce, s.clk = w["ce"], w["clk"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. In a read it lets go of d; the memory has to pull it."""
    t, out = 50_000, []; v = lambda b: None if b else 0
    def pulse():
        nonlocal t
        out.extend([(t, {"clk": 1}), (t + 20_000, {"clk": 0})]); t += 40_000
    for b in word(m): out.append((t - 12_000, {"d": v(b)})); pulse()
    if not m["store"]:
        out += [(t - 12_000, {"d": None}), (t + 5000, {"ce": 0})]; t += 25_000
        for _ in range(8): pulse()
        return out + [(t + 10_000, {"ce": 1})]
    for b in (1, 0):
        out += [(t - 12_000, {"d": v(b)}), (t + 5000, {"ce": 0})]; t += 25_000; pulse()
        t += 12_000_000 - 20_000; out.append((t, {"ce": 1})); t += 100_000
    return out + [(t, {"d": None})]
