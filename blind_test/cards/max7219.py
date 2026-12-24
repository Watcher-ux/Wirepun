"""Maxim MAX7219 / MAX7221 driver for eight LED digits, SPI at 4 MHz, only written to: one message is one ordinary driver step: one register written, or the first 2 to 8 digits one after the other.

Document: MAX7219/MAX7221 datasheet (https://ece-classes.usc.edu/ee459/library/datasheets/MAX7219-MAX7221.pdf): register map, format, times; CLK up to 10 MHz. 4 MHz is an ordinary choice (general knowledge).

WIRES, all driven by the controller
    cs    CS (LOAD on the MAX7219), rests 1. Low during a write; its rising edge puts the 16 bits into the register
    clk   CLK, rests 0
    mosi  DIN, rests 0
  DOUT is only there to chain several chips and is not connected.
ONE WRITE  cs low, 16 clocks, cs high. Two bytes, most significant bit first: 0000 and the register number (D15..D12 are "don't care", 0 here), then the data. mosi is taken on the RISING edge of clk and changes after the falling edge.
    01 to 08  digit 0 to 7, any byte        09 decode mode, any byte        0A intensity 00 to 0F        0B scan limit 00 to 07        0C shutdown 00 or 01        0F display test 00 or 01        00 no-op, any byte
ONE MESSAGE  one such write, or n = 2 to 8 writes to registers 01, 02, .. n, each with its own cs pulse.
  There is no checksum and no answer.
TIMES  nominal: clk 125 ns high, 125 ns low. Allowed: high and low at least 50 ns each, no longest time; mosi steady from 25 ns before the rising edge to 10 ns after it (0 by the datasheet); cs low at least 25 ns before the first rising
  edge; cs rises after the last rising edge, here after the last falling edge; cs high at least 50 ns between two writes, and clk's next rising edge comes at least 50 ns after cs rises.
  In listening mosi changes with the falling edge, cs falls 500 ns before the first rising edge, rises 250 ns after the last falling edge and stays high 500 ns between two writes.

m = {"writes": [[register, data], ...]}: 1 to 8 pairs.
TALK    the chip is the controller.
LISTEN  the chip is the MAX7219's input side; it only takes in.
rx = all bytes that came on mosi, in order, nothing between two writes. Example: intensity 07 -> 0A 07. Digits 0 and 1 -> 01 7E 02 30.
READER  sigrok's spi decoder prints every byte in hex, its max7219 decoder the register and its value in words, and warnings (short or overlong write, unknown register). It calls digit 0 "Digit 1" and so on."""
ID, WIRES, IDLE = "max7219", ["cs", "clk", "mosi"], {"cs": 1, "clk": 0, "mosi": 0}
STACK, SHOW = "spi:cs={cs}:clk={clk}:mosi={mosi},max7219", "spi=mosi-data:warnings,max7219"
LIMITS = [("clk", None, 50, None), ("cs", 1, 50, None), ("cs", 0, 1600, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
HALF = 125
def message(rng):
    r = rng.randrange
    if rng.random() < .4: return dict(writes=[[i + 1, r(256)] for i in range(rng.randint(2, 8))])
    g = rng.choice([1 + r(8), 1 + r(8), 1 + r(8), 9, 10, 10, 11, 12, 15, 0]); return dict(writes=[[g, r({10: 16, 11: 8, 12: 2, 15: 2}.get(g, 256))]])
def bits(m): return 16 * len(m["writes"])
def rx(m): return [x for w in m["writes"] for x in w]
def words(g, v):
    if 1 <= g <= 8: return "Digit %d: %02X" % (g, v)
    return {0: "No-op: ", 9: "Decode: 0b" + format(v, "08b"), 10: "Intensity: %s" % {0: "min", 15: "max"}.get(v, v), 11: "Scan limit: %d" % (v + 1), 12: "Shutdown: " + ("off" if v else "on"), 15: "Display test: " + ("on" if v else "off")}[g]
def lines(m): return [x for g, v in m["writes"] for x in ("%02X" % g, words(g, v), "%02X" % v)]
def duration(m): return 30_000 + len(m["writes"]) * (32 * HALF + 2000)
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, []
    for w in m["writes"]:
        out.append((t - 500, {"cs": 0}))
        for b in w:
            for i in range(7, -1, -1): out += [(t - HALF, {"mosi": b >> i & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
        t -= HALF; out.append((t + 250, {"cs": 1, "mosi": 0})); t += 1250
    return out
