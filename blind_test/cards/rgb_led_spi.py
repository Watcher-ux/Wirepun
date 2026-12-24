"""RGB LED string on two SPI wires, driver chip WS2801, at 2 MHz: one message is one whole picture for a string of 1 to 8 LEDs: 3 bytes per LED, then the pause that makes the string show it.

Document: WS2801 datasheet (https://www.superlightingled.com/PDF/WS2801.pdf): data taken at the rising edge of the clock, 24 bits per chip in the order R, G, B, most significant bit first, latch
after more than 500 us of low clock, at most 25 MHz, 2 MHz as its figure for longer lines. General knowledge: the shortest clock levels (the datasheet gives none; half a period of 25 MHz is 20 ns).

WIRES  both driven by the controller; nothing comes back, and there is no chip select
    clk   clock, rests 0
    data  data, rests 0
ONE MESSAGE  24 clocks for each LED, the LED nearest to the controller first: red, green, blue, 8 bits each, most significant bit first, no gaps, no header and no checksum. The string takes data
  on the RISING edge of clk; the controller changes it while clk is low. Then clk stays 0 for more than 500 us: all LEDs take over their colours.
TIMES  nominal: clk 250 ns high, 250 ns low. Allowed: high at least 20 ns, low at least 20 ns and at most 400 us inside the message (500 us would end it); data steady from 10 ns before to 10 ns
  after the rising edge. After the last falling edge clk stays 0 to the end of the run, 600 us or more. In listening data changes with the falling edge of clk.

m = [[red, green, blue], ...], one entry for each LED, 0..255.
TALK    the chip is the controller.
LISTEN  the chip stands for the whole string: it takes in the colours of all LEDs. (A single WS2801 would keep the first 24 bits and pass on the rest.)
rx = all bytes in the order on the wire, red, green, blue of the first LED first. Example: m = [[FF, 80, 00], [01, 02, 03]] -> FF 80 00 01 02 03. How many LEDs there are isn't told beforehand;
  the bytes are whole, and the pause ends them.
READER  sigrok's spi decoder prints each byte in hex, its rgb_led_spi decoder the colour of each LED as #rrggbb. It doesn't look at the pause."""
ID, WIRES, IDLE = "rgb_led_spi", ["clk", "data"], {"clk": 0, "data": 0}
STACK, SHOW = "spi:clk={clk}:mosi={data},rgb_led_spi", "spi=mosi-data:warnings,rgb_led_spi=rgb"
LIMITS = [("clk", 1, 20, None), ("clk", 0, 20, 400_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
HALF = 250
def message(rng): return [[rng.randrange(256) for _ in range(3)] for _ in range(rng.randint(1, 8))]
def bits(m): return 24 * len(m)
def rx(m): return [b for x in m for b in x]
def lines(m): return [l for r, g, b in m for l in ("%02X" % r, "%02X" % g, "#%02x%02x%02x" % (r, g, b), "%02X" % b)]
def duration(m): return 5000 + 48 * HALF * len(m) + 640_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t = 5000; out = []
    for b in rx(m):
        for i in range(7, -1, -1): out += [(t - HALF, {"data": b >> i & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
    return out + [(t, {"data": 0})]
