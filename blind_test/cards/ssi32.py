"""SSI32, Bosch's message layer on a 4-wire SPI: one message is one exchange: a frame of 64 bytes both ways at once, then a frame of 4 bytes with the acknowledges, both ways too. SPI mode 0, 1 MHz.

Documents: none is public (searched the web). Fields, frame length and the 4-byte acknowledge are those of sigrok's ssi32 decoder, version 0.7.2, whose default message size is 64 bytes. The rest is general knowledge
of SPI: mode 0, most significant bit first (sigrok's defaults), 1 MHz, chip select around each frame, times. The decoder shows a CRC byte but nobody says how it is formed.

WIRES
    cs    chip select, active LOW, rests 1             driven by the host
    clk   clock, rests 0                               driven by the host
    mosi  host to device, rests 0                      driven by the host
    miso  device to host                               driven by the device while cs is low; otherwise it lets go and the level doesn't matter
Every byte goes most significant bit first. Both sides take data on the RISING edge of clk and change it after the falling edge; the first bit is there before the first rising edge.

FRAME 1  cs low, 64 bytes of 8 clocks without a break, cs high. The same layout on mosi and on miso, each with its own values:
    byte 0  CTRL   bit 7 = 0, the other bits free
    byte 1  LUN    logical unit, 0 to 7 here
    byte 2  SIZE   number of data bytes, 0 to 60; here 0 to 8, each way on its own
    byte 3  CRC    any value here: it is part of the message, neither side checks it
    bytes 4 on     the SIZE data bytes, then 00 up to the 64th byte
FRAME 2  cs low, 4 bytes, cs high. On both wires byte 0 = ACK with bit 7 = 1 (80 to FF), then three reserved bytes 00.

TIMES  nominal: clk 500 ns high, 500 ns low. Allowed: high and low at least 100 ns each, no longest time. mosi steady from 50 ns before to 50 ns after the rising edge; miso steady from 20 ns before to 20 ns after it.
  cs low at least 200 ns before the first rising edge and at least 200 ns after the last falling edge; cs high at least 1 us between the frames (nominal 5 us).
  In listening cs falls 1 us before the first rising edge, mosi changes with the falling edge.

m = {"send": [frame 1, frame 2], "back": [frame 1, frame 2]}: lists of 64 and 4 bytes; send is on mosi, back on miso.
TALK    the chip is the host.
LISTEN  the chip is the device: takes in mosi and answers on miso with m["back"], which its host gives it before the start: frame 1 is its own pending message, known beforehand; the ACK would in a real device follow
        from what has just come in, but as no document says how, it is told here.
rx = all 68 bytes that came on mosi, in order, the 00s included.
    Example: CTRL 01, LUN 02, SIZE 03, CRC 5A, data 11 22 33, ACK 80: rx = 01 02 03 5A 11 22 33, 57 times 00, 80 00 00 00.
READER  sigrok's spi decoder prints every byte of both wires in hex, its ssi32 decoder the fields and data of frame 1 and the two ACKs."""
ID, WIRES, IDLE = "ssi32", ["cs", "clk", "mosi", "miso"], {"cs": 1, "clk": 0, "mosi": 0}
STACK, SHOW = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso},ssi32", "spi=mosi-data:miso-data:warnings,ssi32=ctrl-tx:ack-tx:ctrl-rx:ack-rx"
LIMITS = [("clk", None, 100, None), ("cs", 0, 6000, None), ("cs", 1, 1000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 500
def message(rng):
    r = rng.randrange
    def side():
        n = r(9); return [[r(128), r(8), n, r(256)] + [r(256) for _ in range(n)] + [0] * (60 - n), [128 | r(128), 0, 0, 0]]
    return dict(send=side(), back=side())
def bits(m): return 8 * 68
def rx(m): return m["send"][0] + m["send"][1]
def lines(m):
    out = []
    for a, b in zip(m["send"], m["back"]):
        for i, (x, y) in enumerate(zip(a, b)):
            if i == len(a) - 1:
                if i == 3: out += ["> ACK:0x%02x" % a[0], "< ACK:0x%02x" % b[0]]
                else: out += ["%s CTRL:0x%02x, LUN:0x%02x, SIZE:0x%02x, CRC:0x%02x" % (d, *f[:4]) + (", DATA:0x" + bytes(f[4:4 + f[2]]).hex() if f[2] else "") for d, f in ((">", a), ("<", b))]
            out += ["%02X" % y, "%02X" % x]
    return out
def lines_alone(m):
    """Nobody drives miso, it floats up: SIZE would be FF, and the decoder stops at that line."""
    return [x for x in lines(dict(m, back=[[255] * 64, [255] * 4])) if x[:6] != "< CTRL"]
def duration(m): return 5000 + 68 * 16 * HALF + 10_000 + 40_000
class Partner:
    """The device: its first bit of a frame comes 10 ns after cs falls, each next one 10 ns after a falling edge of clk; lets go when cs rises."""
    def __init__(s, m): s.frames = [[b >> i & 1 for b in f for i in range(7, -1, -1)] for f in m["back"]]; s.q, s.cs, s.clk = [], 1, 0
    def see(s, ns, w):
        act = []
        if s.cs and not w["cs"]: s.q = s.frames.pop(0) if s.frames else []; act = [(10, {"miso": s.q.pop(0) if s.q else None})]
        elif not s.cs and w["cs"]: act = [(10, {"miso": None})]
        elif not w["cs"] and s.clk and not w["clk"]: act = [(10, {"miso": s.q.pop(0) if s.q else None})]
        s.cs, s.clk = w["cs"], w["clk"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, []
    for f in m["send"]:
        out.append((t - 1000, {"cs": 0}))
        for b in f:
            for i in range(7, -1, -1): out += [(t - HALF, {"mosi": b >> i & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
        out += [(t, {"cs": 1, "mosi": 0})]; t += 5000 + 1000
    return out
