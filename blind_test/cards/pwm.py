"""PWM, pulse-width modulation: one message is 1 to 8 consecutive PWM periods, each with its own 8-bit duty value, at 976.6 Hz.

Documents: STMicroelectronics STM32 reference manual RM0008, general-purpose timers, "PWM mode" and "PWM input mode"
(https://www.st.com/resource/en/reference_manual/rm0008-stm32f101xx-stm32f102xx-stm32f103xx-stm32f105xx-and-stm32f107xx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf):
an up-counting timer with 256 counts a period keeps the output high while counter < compare value. PWM has no standard of its own. Rate: 976.6 Hz with 8 bits is what
an Arduino Uno gives on pins 5 and 6 (16 MHz / 64 / 256). That rate, and all tolerances here, are general knowledge or our choice.

WIRE  data: plain levels, driven only by the sender. Rest = 0. Active level = high.
PERIOD  256 ticks of 4 us = 1024 us, from rising edge to rising edge (allowed when talking: 1 % off). For a duty value d (1 to 255) the wire is high for d ticks from
  the start of the period, then low for the other 256 - d ticks. So duty = d / 256. (d = 0, always low, has no edges and isn't used here; 256, always high, doesn't fit a byte.)
MESSAGE  the periods follow each other without a gap; the value changes at the start of a period, never inside one. After the last period the output is off: the wire stays 0.
  There is no start mark, no count, no checksum. The first rising edge starts the first period.
Example: duty [64, 255, 1]: high 256 us, low 768 us, high 1020 us, low 4 us, high 4 us, then low for good.

m = {"duty": [1 to 8 values, each 1 to 255]}
TALK    the chip is the PWM output. The first rising edge comes within 2 ms of the start. Each high time must be right to a quarter tick (1 us) of its period.
LISTEN  the chip is the input that measures the duty of every period (what a timer in PWM input mode does); it only listens. The signal starts 1 ms after the start or a little later.
  Both sides run from crystals: the sender's clock is off by up to 0.1 % (two ordinary crystals are at 0.02 % together; at 0.2 % one 8-bit step could no longer be told from the next by its
  length). After the last pulse the wire stays low for at least 4 ms.
rx = the duty values, one byte each, in order. The example -> 40 FF 01. The last one counts too, although no further rising edge follows it.

READER  sigrok's own PWM decoder, with its numbers rounded by a few lines here (STACK is a function, so the judge calls it "own reader"). The decoder is fine, but it prints a measured duty with
  six decimals ("25.000000%") and a measured period ("1.0 ms", rounded): that depends on the sampling, so it can't be compared letter by letter. STACK samples at 10 MHz, runs sigrok's decoder, turns each
  percentage into 256ths and prints "duty 64/256" if it is within a quarter step of a whole one, else the raw number. sigrok closes a period at the next rising edge, and the last one has none: STACK
  adds one short pulse 1024 us after the last rising edge, if the wire is low by then. Period lengths are taken from the rising edges, as sigrok's own are too coarse, and any more than 1 % off is printed as an extra line."""
import subprocess, tempfile
ID, WIRES, IDLE = "pwm", ["data"], {"data": 0}
SHOW = "pwm=duty-cycle"
TICK, PERIOD = 4000, 1_024_000
def STACK(log, end):
    """log: [(ns, {"data": level})], end in ns. What sigrok's pwm decoder reads, in 256ths."""
    lv, e = None, []
    for t, w in log:
        if w["data"] != lv: lv = w["data"]; e.append((t, lv))
    rises = [t for t, x in e[1:] if x]
    if rises and not lv and rises[-1] + PERIOD > e[-1][0]:
        z = rises[-1] + PERIOD; e += [(z, 1), (z + TICK, 0)]; rises.append(z); end = max(end, z + 2 * TICK)
    data, pos = bytearray(), 0
    for i, (t, x) in enumerate(e):
        n = round((e[i + 1][0] if i + 1 < len(e) else end) / 100)
        if n > pos: data += bytes([x]) * (n - pos); pos = n
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(data); f.flush()
        r = subprocess.run(["sigrok-cli", "-i", f.name, "-I", "binary:numchannels=8:samplerate=10000000", "-P", "pwm:data=0", "-A", SHOW], capture_output=True, text=True, timeout=600)
    if r.returncode: raise SystemExit("sigrok-cli failed: " + r.stderr[-500:])
    out = []
    for l in r.stdout.splitlines():
        if ": " in l: v = float(l.split(": ", 1)[1].rstrip("%")) * 2.56; out.append("duty %d/256" % round(v) if abs(v - round(v)) <= .25 else "duty %.2f/256" % v)
    return out + ["period %.1f us" % ((b - a) / 1000) for a, b in zip(rises, rises[1:]) if abs(b - a - PERIOD) > PERIOD * .01]
LIMITS = [("data", None, .75 * TICK, 1_035_000)]
CLOCK_ERROR = 0.001
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return dict(duty=[rng.randint(1, 255) for _ in range(rng.randint(1, 8))])
def bits(m): return 8 * len(m["duty"])
def lines(m): return ["duty %d/256" % d for d in m["duty"]]
def rx(m): return m["duty"]
def duration(m): return 2_000_000 + len(m["duty"]) * PERIOD + 5_000_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    return [x for i, d in enumerate(m["duty"]) for x in ((1_000_000 + i * PERIOD, {"data": 1}), (1_000_000 + i * PERIOD + d * TICK, {"data": 0}))]
