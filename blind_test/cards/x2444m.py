"""Xicor X2444M/P (the same as X24C44), a RAM of 16 words of 16 bits with an EEPROM behind it, serial at 1 MHz: one message is one whole instruction: READ or WRITE a word, or one of the six commands of one byte.

Document: Xicor X24C44 datasheet (https://datasheetq.com/pdf-view/X24C44-Xicor.pdf): instructions, edges, times, SK up to 1 MHz. General knowledge: the SLEEP instruction of the X2444 (the X24C44's datasheet calls 82 reserved).

WIRES (sigrok's names; the datasheet's in brackets)
    cs    (CE) chip enable, active HIGH, rests 0        driven by the controller
    clk   (SK) clock, rests 0                           driven by the controller
    mosi  (DI) into the memory, rests 0                 driven by the controller
    miso  (DO) driven by the memory ONLY during the 16 data bits of a READ; otherwise let go, and a pull-up makes it 1. The reader prints all of miso, so the other bytes must read FF
ONE MESSAGE  cs high, 8 or 24 clocks without a gap, cs low.
    clocks 1-8    the instruction byte, from the controller, most significant bit first (the first bit is always 1)
        80 WRDS write disable     81 STO store RAM in the EEPROM     82 SLEEP     84 WREN write enable     85 RCL recall the EEPROM into the RAM           (nothing follows)
        83 + 8 * address  WRITE, 16 data bits follow from the controller on mosi             86 or 87 + 8 * address  READ, 16 data bits follow from the memory on miso, mosi 0          address 0 to 15
    clocks 9-24   the word. The chip's D0 goes first, D15 last. In this card a word is always given as the TWO BYTES AS THEY STAND ON THE WIRE, first bit = bit 7 of the first byte; nobody has to turn anything round. sigrok does the same.
EDGES  the memory takes mosi on the RISING edge of clk; the controller changes it while clk is low. A READ: the memory puts the word's first bit on miso after the FALLING edge of clock 8, every further one after the RISING edge of clk that
  follows (second bit after the rising edge of clock 9, ..., last bit after that of clock 23), at most 375 ns after the edge. So each bit is there at the next rising edge, and the reader and the controller take it AT the rising edge,
  before the memory changes it. The datasheet gives no shortest delay; the reader's samples are up to 50 ns apart, so miso must stay for at least 100 ns after each rising edge. The last bit stays until cs falls; then the memory lets go
  within 1 us.
TIMES  nominal: clk 500 ns high, 500 ns low. Allowed: high and low at least 400 ns each, no longest time; mosi steady from 400 ns before to 80 ns after the rising edge; cs high at least 800 ns before the first rising edge, and it falls at
  least 350 ns after the last falling edge.
  In listening mosi changes with the falling edge, cs rises 1 us before the first rising edge and falls 500 ns after the last falling edge.

m = {"op": the instruction byte, "data": [the two bytes of the word in the order on the wire] for READ and WRITE, [] for the others}. In a READ they come from the memory. There is no checksum.
TALK    the chip is the controller; class Partner is the memory and answers a READ, 300 ns after each edge.
LISTEN  the chip is the memory; its host gives it the word of a READ before the start, but it learns only from the wire that this is a READ and when to send. For the other instructions it is given nothing and leaves miso alone.
rx = all bytes that came on mosi, the 00 00 of a READ included. Examples: WRITE to address 5, wire bytes 12 34 -> AB 12 34. READ of address 5 -> AE 00 00. WREN -> 84.
READER  sigrok's spi decoder prints every byte of both wires in hex; its x2444m decoder the instruction, address and word. A word it shows is bit-reversed against the datasheet's D15..D0, see above."""
ID, WIRES, IDLE = "x2444m", ["cs", "clk", "mosi", "miso"], {"cs": 0, "clk": 0, "mosi": 0}
STACK, SHOW = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso}:cs_polarity=active-high,x2444m", "spi=mosi-data:miso-data:warnings,x2444m"
LIMITS = [("clk", None, 400, None), ("cs", 1, 7000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 500
NAMES = ["WRDS", "STO", "SLEEP", "WRITE", "WREN", "RCL", "READ", "READ"]
def message(rng):
    r = rng.randrange; k = rng.random(); word = [r(256), r(256)]
    if k < .25: return dict(op=rng.choice([0x80, 0x81, 0x82, 0x84, 0x85]), data=[])
    return dict(op=0x80 | r(16) << 3 | (3 if k < .6 else rng.choice([6, 7])), data=word)
def read(m): return m["op"] & 7 > 5
def rx(m): return [m["op"]] + ([0, 0] if read(m) else m["data"])
def bits(m): return 8 + 8 * len(m["data"])
def lines(m, alone=False):
    a = rx(m); b = [255] + (m["data"] if read(m) and not alone else [255] * len(m["data"])); out = [x for p, q in zip(a, b) for x in ("%02X" % q, "%02X" % p)]; name = NAMES[m["op"] & 7]; w = b if read(m) else a
    return out + [name + (": 0x%x => 0x%02x%02x" % (m["op"] >> 3 & 15, w[1], w[2]) if m["data"] else "")]
def lines_alone(m): return lines(m, True)                 # no memory: miso stays at the pull-up's 1
def duration(m): return 30_000 + 16 * 1.2 * HALF * len(rx(m))
class Partner:
    """The memory's DO pin in a READ: takes in the instruction from mosi and answers it 300 ns after the falling edge of clock 8, then after each rising edge."""
    def __init__(s, m): s.m, s.cs, s.clk, s.n, s.v, s.q = m, 0, 0, 0, 0, []
    def see(s, ns, w):
        cs, clk, act = w["cs"], w["clk"], []
        if cs and not s.cs: s.n = s.v = 0; s.q = []
        if s.cs and not cs: s.q = []; act = [(100, {"miso": None})]
        if cs and s.cs and clk != s.clk:
            if clk:
                s.n += 1
                if s.n <= 8: s.v = s.v << 1 | w["mosi"]
            if not clk and s.n == 8 and s.v == s.m["op"] and read(s.m): s.q = [b >> i & 1 for b in s.m["data"] for i in range(7, -1, -1)]; act = [(300, {"miso": s.q.pop(0)})]
            elif clk and s.q: act = [(300, {"miso": s.q.pop(0)})]
        s.cs, s.clk = cs, clk; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 6000, [(5000, {"cs": 1})]
    for b in rx(m):
        for i in range(7, -1, -1): out += [(t - HALF, {"mosi": b >> i & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
    return out + [(t, {"cs": 0, "mosi": 0})]
