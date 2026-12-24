"""Analog Devices ADF4350/ADF4351 synthesizer: one message is one register write, 32 bits over its 3-wire interface, CLK at 4 MHz.

Document: ADF4351 datasheet, table 2 (timing), "Input shift registers", register maps
(https://wcm-cce.cldnet.analog.com/media/en/technical-documentation/data-sheets/ADF4351.pdf). It allows CLK up to 20 MHz; 4 MHz is this card's choice, a usual speed
for a microcontroller's SPI port (general knowledge).

WIRES  all driven by the controller; the synthesizer only listens, it has no data output and never answers
    le    load enable, rests 0
    clk   clock, rests 0
    data  data, rests 0
ONE MESSAGE  32 clocks with 32 data bits while le is low, most significant bit (DB31) first, then one high pulse on le: its rising edge loads the word into the register that the word's
  lowest three bits name. The synthesizer takes data on the RISING edge of clk; the controller changes it while clk is low. There is no checksum.
TIMES  nominal: clk 125 ns high, 125 ns low, no gaps. Allowed: clk high and low at least 25 ns each, no longest time; data steady from 10 ns before to 10 ns after the rising edge;
  le low at least 20 ns before the first rising edge of clk; at least 10 ns from the end of the last clock (clk low again) to le rising; le high at least 20 ns, nominal 250 ns.
  clk stays low during the pulse. In listening data changes with the falling edge of clk (125 ns before the rising edge) and le rises 250 ns after the last falling edge.

m = the 32-bit word, an integer. Bits 2..0 are the register's number, 0 to 5; the other fields are random within what the datasheet allows, reserved bits are 0:
  R0  30:15 INT (75..65535)   14:3 FRAC
  R1  28 phase adjust   27 prescaler   26:15 phase (below MOD)   14:3 MOD (2..4095)
  R2  30:29 noise mode (0, 3)   28:26 MUXOUT (0..6)   25 reference doubler   24 RDIV2   23:14 R counter (1..1023)   13 double buffer   12:9 charge pump current   8 LDF   7 LDP
      6 PD polarity   5 power-down   4 CP three-state   3 counter reset
  R3  23 band select mode   22 ABP   21 charge cancel   18 CSR   16:15 clock divider mode (0..2)   14:3 clock divider
  R4  23 feedback   22:20 RF divider (0..6)   19:12 band select divider (1..255)   11 VCO power-down   10 MTLD   9 AUX enable   8 AUX select   7:6 AUX power   5 RF enable   4:3 power
  R5  23:22 LD pin mode   20:19 reserved, always 11
TALK  the chip is the controller.   LISTEN  the chip is the synthesizer's digital side.
rx = the word as 4 bytes, DB31..DB24 first, the order on the wire. Example: m = 0x00580005 (register 5, LD pin = digital lock detect) -> 00 58 00 05.
READER  sigrok's spi decoder prints the four bytes in hex, its adf435x decoder then the register's number and every field in words. It prints them when le falls after the pulse, and only if exactly 32
  clocks came while le was low; it doesn't show the reserved bits; the four bytes do."""
ID, WIRES, IDLE = "adf435x", ["le", "clk", "data"], {"le": 0, "clk": 0, "data": 0}
STACK, SHOW = "spi:cs={le}:clk={clk}:mosi={data},adf435x", "spi=mosi-data:warnings,adf435x=register"
LIMITS = [("clk", None, 25, None), ("le", 1, 20, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
HALF = 125
def message(rng):
    r = rng.randrange; n = r(6)
    def put(*f): return n | sum(v << at for at, v in f)
    if n == 0: return put((3, r(4095)), (15, r(75, 65536)))
    if n == 1: mod = r(2, 4096); return put((3, mod), (15, r(mod)), (27, r(4)))
    if n == 2: return put((3, r(2048)), (14, r(1, 1024)), (24, r(4)), (26, r(7)), (29, rng.choice([0, 3])))
    if n == 3: return put((3, r(4096)), (15, r(3)), (18, r(2)), (21, r(8)))
    if n == 4: return put((3, r(512)), (12, r(1, 256)), (20, r(7)), (23, r(2)))
    return put((19, 3), (22, r(4)))
def bits(m): return 32
def rx(m): return list(m.to_bytes(4, "big"))
OFF = ["Disabled", "Enabled"]; DBM = ["-4dBm", "-1dBm", "+2dBm", "+5dBm"]
FIELDS = [[("FRAC", 3, 12, None), ("INT", 15, 16, None)],
    [("MOD", 3, 12, None), ("Phase", 15, 12, None), ("Prescalar", 27, 1, ["4/5", "8/9"]), ("Phase Adjust", 28, 1, ["Off", "On"])],
    [("Counter Reset", 3, 1, OFF), ("Charge Pump Three-State", 4, 1, OFF), ("Power-Down", 5, 1, OFF), ("PD Polarity", 6, 1, ["Negative", "Positive"]), ("LDP", 7, 1, ["10ns", "6ns"]),
     ("LDF", 8, 1, ["FRAC-N", "INT-N"]), ("Charge Pump Current Setting", 9, 4, [x + "mA @ 5.1kΩ" for x in "0.31 0.63 0.94 1.25 1.56 1.88 2.19 2.50 2.81 3.13 3.44 3.75 4.06 4.38 4.69 5.00".split()]),
     ("Double Buffer", 13, 1, OFF), ("R Counter", 14, 10, None), ("RDIV2", 24, 1, OFF), ("Reference Doubler", 25, 1, OFF),
     ("MUXOUT", 26, 3, ["Three-State Output", "DVdd", "DGND", "R Counter Output", "N Divider Output", "Analog Lock Detect", "Digital Lock Detect"]),
     ("Low Noise and Low Spur Modes", 29, 2, ["Low Noise Mode", "", "", "Low Spur Mode"])],
    [("Clock Divider", 3, 12, None), ("Clock Divider Mode", 15, 2, ["Clock Divider Off", "Fast Lock Enable", "Resync Enable"]), ("CSR Enable", 18, 1, OFF), ("Charge Cancellation", 21, 1, OFF),
     ("ABP", 22, 1, ["6ns (FRAC-N)", "3ns (INT-N)"]), ("Band Select Clock Mode", 23, 1, ["Low", "High"])],
    [("Output Power", 3, 2, DBM), ("Output Enable", 5, 1, OFF), ("AUX Output Power", 6, 2, DBM), ("AUX Output Select", 8, 1, ["Divided Output", "Fundamental"]), ("AUX Output Enable", 9, 1, OFF),
     ("MTLD", 10, 1, OFF), ("VCO Power-Down", 11, 1, ["VCO Powered Up", "VCO Powered Down"]), ("Band Select Clock Divider", 12, 8, None), ("RF Divider Select", 20, 3, ["÷%d" % 2 ** i for i in range(7)]),
     ("Feedback Select", 23, 1, ["Divided", "Fundamental"])],
    [("LD Pin Mode", 22, 2, ["Low", "Digital Lock Detect", "Low", "High"])]]
def lines(m):
    out = ["%02X" % b for b in rx(m)] + ["Register: %d" % (m & 7)]
    for name, at, n, words in FIELDS[m & 7]: v = m >> at & (1 << n) - 1; out.append("%s: %s" % (name, words[v] if words else v))
    return out
def duration(m): return 5000 + 64 * HALF + 20_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t = 5000; out = []
    for i in range(31, -1, -1): out += [(t - HALF, {"data": m >> i & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
    return out + [(t + 125, {"le": 1, "data": 0}), (t + 375, {"le": 0})]
