"""TI TLC5620 quad 8-bit DAC: one message loads 1 to 4 of its DACs, one 11-bit word each, and then makes them all change together, CLK at 500 kHz.

Document: TI datasheet SLAS081, TLC5620C/TLC5620I (https://www.mikrocontroller.net/attachment/194/TLC5620.pdf), interface description and figure 2,
"LDAC-controlled update". The datasheet allows CLK up to 1 MHz; half of that is this card's choice.

WIRES  all driven by the controller; the DAC only listens and never answers
    clk   clock, rests 0
    data  data, rests 0
    load  rests 1; a low pulse takes the 11 bits just shifted in over into the input register of the DAC that they name
    ldac  rests 1; a low pulse copies all four input registers to the outputs at once

ONE MESSAGE = for each word: 11 clocks, then a low pulse on load. After the last word's load pulse, one low pulse on ldac. ldac stays high before that.
    A word, in the order sent:  A1 A0  RNG  D7 D6 D5 D4 D3 D2 D1 D0      (everything most significant bit first)
        A1 A0  which DAC: 00 = A, 01 = B, 10 = C, 11 = D
        RNG    0 = output up to 1 x reference, 1 = up to 2 x reference
        D7-D0  the value. Output = reference * value / 256 * (1 + RNG)
    The DAC takes data on the FALLING edge of clk, while load is high. There must be exactly 11 falling edges of clk for each word.
    There is no checksum.

TIMES  nominal: clk 1000 ns high, 1000 ns low; data changes with or shortly before the rising edge of clk; load falls 1000 ns after the 11th falling edge of clk and is low
    for 1000 ns; the next word's first rising edge of clk comes 1000 ns after load has risen; ldac falls 1000 ns after the last rise of load and is low for 1000 ns.
    Allowed: whole clk period at least 1000 ns, high and low at least 400 ns each (the datasheet gives only the 1 MHz; the 400 ns are the card's reading of it);
    data steady from 50 ns before to 50 ns after each falling edge of clk; 11th falling edge of clk to load falling at least 50 ns; load low at least 250 ns;
    load rising to the next falling edge of clk at least 50 ns; load rising to ldac falling at least 0 ns; ldac low at least 250 ns. No longest times.
    clk and data rest at 0 during the load and ldac pulses.

MESSAGE  m = [[dac, rng, value], ...], 1 to 4 words in the order sent; dac 0..3 (0 = A), each DAC at most once, in any order; rng 0 or 1; value 0..255.
TALK    the chip is the controller.
LISTEN  the chip is the DAC's digital side: it takes in the words. How many words come is not said beforehand; the ldac pulse ends the message.
rx = two bytes a word, in the order received: first the upper three bits as a number, dac << 1 | rng; then the value.
    Example: m = [[2, 1, 0x5A], [0, 0, 0xFF]]: data carries 1 0 1 0 1 0 1 1 0 1 0, load pulse, 0 0 0 1 1 1 1 1 1 1 1, load pulse, ldac pulse; rx = 05 5A 00 FF.

READER  sigrok's own. After each load pulse it prints the fields and the voltage, with its default reference of 3.3 V, as a register value because ldac is high; at the ldac pulse all
    four voltages, "?" for a DAC that this message didn't load. A word with fewer than 11 bits gives "Command too short"; of more than 11 it uses the last 11, as the DAC does."""
ID, WIRES, IDLE = "tlc5620", ["clk", "data", "load", "ldac"], {"clk": 0, "data": 0, "load": 1, "ldac": 1}
STACK = "tlc5620:clk={clk}:data={data}:load={load}:ldac={ldac}"
SHOW = "tlc5620=dac-select:gain:value:data-latch:ldac-fall:bit:reg-write:voltage-update:voltage-update-all:invalid-cmd"
LIMITS = [("clk", None, 400, None), ("load", 0, 250, None), ("ldac", 0, 250, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return [[d, rng.randrange(2), rng.randrange(256)] for d in rng.sample(range(4), rng.randint(1, 4))]
def bits(m): return 24 * len(m)                           # DAC 8, range 8, value 8
def word(w): v = w[0] << 9 | w[1] << 8 | w[2]; return [v >> i & 1 for i in range(10, -1, -1)]
def volt(w): return "%.2fV" % (3.3 * (w[2] / 256) * (1 + w[1]))
def lines(m):
    out, now = [], dict.fromkeys("ABCD", "?")
    for w in m:
        n = "ABCD"[w[0]]; now[n] = volt(w)
        out += ["DAC select: DAC" + n, "Gain: x%d" % (1 + w[1]), "DAC value: %d" % w[2]] + [str(b) for b in word(w)]
        out += ["Falling edge on LOAD", "Setting DAC%s register value to %s" % (n, volt(w))]
    return out + ["Falling edge on LDAC", "Updating voltages: " + " ".join("DAC%s=%s" % x for x in now.items())]
def rx(m): return [x for d, r, v in m for x in (d << 1 | r, v)]
def duration(m): return 5000 + len(m) * 25_000 + 30_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    H, t, out = 1000, 5000, []
    for w in m:
        for b in word(w): out += [(t - 50, {"data": b}), (t, {"clk": 1}), (t + H, {"clk": 0})]; t += 2 * H
        out += [(t - 50, {"data": 0}), (t, {"load": 0}), (t + H, {"load": 1})]; t += 2 * H
    return out + [(t, {"ldac": 0}), (t + H, {"ldac": 1})]
