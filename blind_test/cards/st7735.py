"""Sitronix ST7735 TFT display controller, 4-wire serial interface ("4-line serial"): one message is one command with its parameters or pixel data, SCL at 4 MHz.

Document: ST7735R datasheet V1.4 (https://www.orientdisplay.com/wp-content/uploads/2022/08/ST7735R_V1.4_20101215.pdf), section 8.4 timing, 9.4 serial interface, 10 commands.
4 MHz is a usual speed for small boards (general knowledge); the datasheet allows writes up to 15 MHz. How many parameters the commands from B1 up take is general knowledge.

WIRES  all driven by the controller, the display only listens (reads would use the data wire backwards; sigrok's reader doesn't know them, so they are left out)
    cs    chip select, active LOW, rests 1
    clk   clock (SCL), rests 0
    mosi  data (SDA), rests 0
    dc    D/CX: 0 = this byte is a command, 1 = this byte is a parameter or pixel data; rests 1
ONE MESSAGE  cs goes low, then byte after byte, 8 clocks each, most significant bit first, then cs goes high. The first byte is the command (dc = 0); all
  bytes after it, if any, are data (dc = 1). cs stays low and there need be no gap between bytes.
CLOCK  the display takes mosi on the RISING edge of clk, and dc on the rising edge of the 8th clock of each byte. The controller changes both while clk is low; dc is held
  at its level from before a byte's first rising edge to after its last falling edge.
TIMES  nominal: clk high 125 ns, low 125 ns. Allowed: high and low at least 15 ns, whole cycle at least 66 ns, no longest time; mosi and dc steady from 10 ns before to 10 ns
  after the rising edge; cs low at least 45 ns before the first rising edge and at least 45 ns after the last; cs goes high with clk low again; cs high at least 40 ns.
  In listening mosi and dc change with the falling edge of clk (125 ns before the rising edge), and cs falls 500 ns before the first rising edge.

m = {"cmd": command byte, "data": [0 to 8 bytes]}. Which ones come:
  2C RAMWR  1 to 4 pixels of 16 bits (RGB 5-6-5, high byte first): 2 to 8 bytes
  2A CASET, 2B RASET  4 bytes: 00, first column/row, 00, last column/row        30 PTLAR  4 bytes, the same form
  01 SWRESET, 10 SLPIN, 11 SLPOUT, 12 PTLON, 13 NORON, 20 INVOFF, 21 INVON, 28 DISPOFF, 29 DISPON  no data
  36 MADCTL, 3A COLMOD, B4 INVCTR, C1 PWCTR2, C5 VMCTR1  1 byte      C2 C3 C4 PWCTR3..5  2 bytes      B1 B2 FRMCTR1..2, C0 PWCTR1  3 bytes      B3 FRMCTR3  6 bytes
There is no checksum and no answer.
TALK  the chip is the controller.   LISTEN  the chip is the display.
rx = for every byte two: its dc level (00 = command, 01 = data), then the byte. Example: MADCTL with C8 -> 00 36 01 C8. In the same way the message counts as 16 bits a byte.
READER  sigrok's own. It prints each bit, and after every 8 the byte in hex, as command or data by the level of dc at the last falling edge of clk (the display takes dc at the
  rising edge before it, so dc must hold through both). It would print a description of the command only when another command follows, so there is none here."""
ID, WIRES, IDLE = "st7735", ["cs", "clk", "mosi", "dc"], {"cs": 1, "clk": 0, "mosi": 0, "dc": 1}
STACK, SHOW = "st7735:cs={cs}:clk={clk}:mosi={mosi}:dc={dc}", "st7735=bit:command:data:description"
LIMITS = [("clk", None, 15, None), ("cs", 0, 8 * 66 + 24, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
HALF = 125
def message(rng):
    k = rng.random(); r = rng.randrange
    if k < .35: return dict(cmd=0x2C, data=[r(256) for _ in range(2 * rng.randint(1, 4))])
    if k < .6:
        c, size = rng.choice([(0x2A, 128), (0x2B, 160), (0x30, 160)]); a, b = sorted([r(size), r(size)]); return dict(cmd=c, data=[0, a, 0, b])
    if k < .75: return dict(cmd=rng.choice([1, 0x10, 0x11, 0x12, 0x13, 0x20, 0x21, 0x28, 0x29]), data=[])
    c = rng.choice([0x36, 0x3A, 0xB4, 0xC1, 0xC5, 0xC2, 0xC3, 0xC4, 0xB1, 0xB2, 0xC0, 0xB3])
    if c == 0x36: return dict(cmd=c, data=[r(64) << 2])
    if c == 0x3A: return dict(cmd=c, data=[rng.choice([3, 5, 6])])
    if c == 0xB4: return dict(cmd=c, data=[r(8)])
    if c in (0xB1, 0xB2, 0xB3): return dict(cmd=c, data=[r(16), r(64), r(64)] * (2 if c == 0xB3 else 1))
    return dict(cmd=c, data=[r(256) for _ in range({0xC0: 3, 0xC1: 1, 0xC5: 1}.get(c, 2))])
def bits(m): return 16 * (1 + len(m["data"]))
def lines(m): return [x for b in [m["cmd"]] + m["data"] for x in ["%d" % (b >> i & 1) for i in range(7, -1, -1)] + ["%02X" % b]]
def rx(m): return [0, m["cmd"]] + [x for b in m["data"] for x in (1, b)]
def duration(m): return 5000 + (1 + len(m["data"])) * 16 * HALF + 40_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t = 5000; out = [(t - 500, {"cs": 0})]
    for n, b in enumerate([m["cmd"]] + m["data"]):
        for i in range(7, -1, -1): out += [(t - HALF, {"mosi": b >> i & 1, "dc": int(n > 0)}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
    return out + [(t, {"cs": 1, "mosi": 0, "dc": 1})]
