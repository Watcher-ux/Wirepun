"""Parallel sync bus, 8 bits wide: a burst of 1 to 8 random bytes and a closing 00, one byte per clock, 2.5 MHz.

Document: none. "Parallel sync bus" is sigrok's name for the generic thing: a clock and data lines side by side, as between a microcontroller
and a FIFO, a latch, a converter or a display. The numbers here (2.5 MHz, setup and hold of 20 ns, as for a 74HC574 register) are general knowledge.

Wires, all driven by the sending side:
    clk         rests 0
    d0 ... d7   the byte; d0 = bit 0 (least significant), d7 = bit 7. They rest 0.
For every byte: put it on d0-d7 while clk is 0, then clk goes to 1: the receiver takes the byte at that RISING edge. The data lines stay as they are
while clk is 1 and change around the falling edge. They must be steady from 20 ns before to 20 ns after each rising edge.
Nominal period 400 ns, 200 ns high, 200 ns low. Allowed when talking: every high and every low between 50 ns and 5 us.
There is no start, stop, select, length or checksum: a bus like this just has clock edges.

One message on the wire: len(m) bytes, then one more byte that is always 00, so len(m) + 1 rising edges (2 to 9), then clk stays 0.
The closing 00 is an ordinary byte with an ordinary clock pulse. It is there because sigrok prints a byte only when the NEXT rising edge comes: it
shows all bytes of m, and never the last clock's byte. No other clock pulses may come before, between or after.

Message: m = list of 1 to 8 bytes, without the closing 00.
Talk: the chip is the sender. Listen: the chip is the receiver and drives nothing.
Bytes (rx): the receiver can't tell the closing byte from the others, so it hands over what every rising edge brought: m and then 00.
Example: m = [A5, 0F]: three rising edges with d7..d0 = 10100101, 00001111, 00000000; rx = A5 0F 00. sigrok prints "a5", "0f"."""
ID, WIRES = "parallel", ["clk"] + ["d%d" % i for i in range(8)]
IDLE = {w: 0 for w in WIRES}
STACK, SHOW = "parallel:" + ":".join("%s={%s}" % (w, w) for w in WIRES) + ":clock_edge=rising", "parallel=items"
LIMITS = [("clk", None, 50, 5000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return [rng.randrange(256) for _ in range(rng.randint(1, 8))]
def bits(m): return 8 * (len(m) + 1)
def lines(m): return ["%02x" % b for b in m]
def rx(m): return m + [0]
def duration(m): return 40_000                            # the longest message takes 3.6 us
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, []
    for b in m + [0]:
        out += [(t, {"clk": 0, **{"d%d" % i: b >> i & 1 for i in range(8)}}), (t + 200, {"clk": 1})]; t += 400
    return out + [(t, {"clk": 0})]
