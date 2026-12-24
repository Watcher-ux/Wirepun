"""Oregon Scientific weather sensors, protocol version 3.0, on-off keyed at 433.92 MHz, 1024 bit/s: one message is one whole transmission of a temperature and humidity, pool, rain or wind sensor.

Documents: "Oregon Scientific RF Protocol Description" (https://wmrx00.sourceforge.net/Arduino/OregonScientific-RF-Protocols.pdf): bit code, preamble, sync, order, checksum, pulse lengths, layout of THGR810, PCR800 and WGR800. Layout of
THWR800: sigrok's ook_oregon decoder. General knowledge: which channel numbers and flags the sensors send. Of the versions 1.0, 2.1 and 3.0 only 3.0, that of the newer sensors, is tested; it sends each message once.

WIRE  data: what keys the transmitter, or what a receiver module gives out. 1 = carrier on, 0 = off. Rest: 0. Driven by the sender only. The carrier is not on the wire.
TALK  the chip is the sensor. LISTEN  the chip is the weather station, on the receiver module's output; it only listens.

BITS  Manchester, 976.56 us each (1024 Hz), a change in the middle of every bit: 1 = on, then off; 0 = off, then on. So levels last a half or a whole bit, 488 or 977 us, without gaps.
    Real sensors switch the carrier off 138 us early, so on lasts 349 or 837 us and off 628 or 1116 us; the rising edges are where they belong. The card's own signal, to which the chip listens, has these lengths.
    Allowed when talking (the document's limits for a receiver): on 200 to 615 us for a half, 615 to 1100 us for a whole bit; off 400 to 850 us and 850 to 1400 us. Plain 488 and 977 us are fine.
MESSAGE, in half bytes (nibbles), each sent LEAST significant bit first
    preamble      6 nibbles F: 24 bits 1
    sync          1 nibble A: the bits 0 1 0 1
    0-3           kind of sensor: F 8 2 4 THGR810, C 8 4 4 THWR800, 2 9 1 4 PCR800, 1 9 8 4 WGR800, sent in this order
    4             channel: 1 to 10 for THGR810 and THWR800, 0 for the others
    5-6           rolling code: a random number that the sensor chooses when its battery is put in
    7             flags: 4 = battery low
    8 on          readings, decimal digits, LOWEST digit first
        THGR810   3 digits temperature in 0.1 degrees C, sign (0 = plus, 8 = minus), 2 digits humidity in %, 1 nibble unknown
        THWR800   3 digits temperature, sign
        PCR800    4 digits rain rate in 0.01 in/h, 6 digits total rain in 0.001 in
        WGR800    direction 0 to F in steps of 22.5 degrees, 2 nibbles unknown, 3 digits gust and 3 digits average speed in 0.1 m/s
    checksum      2 nibbles, low one first: the sum of all nibbles from 0 to the last reading, modulo 256
    postamble     2 nibbles, whose meaning the document doesn't know; random here
  then the line stays low. The kind of sensor says how long it is; the silence at the end shows it too.
  Example: THGR810, channel 1, rolling code nibbles 3 A, 21.5 degrees, 47 %, unknown 0, postamble 0 0: F 8 2 4 1 3 A 0 5 1 2 0 7 4 0; the sum is 62 = 3E hex, so E 3 0 0 follow.

WHEN  Talking: start whenever ready (within 5 ms). Listening: the line is low for 3 ms, then the preamble comes.

m = [all nibbles from 0 to the end of the postamble]: 19, 16, 22 or 21 for the four sensors.
rx = these nibbles, two to a byte, the earlier one in the LOWER half; if their number is odd, the last byte's upper half is 0. No preamble, no sync.
    The example gives 8F 42 31 0A 15 02 47 E0 03 00.

READER  sigrok's ook decoder prints every bit from the preamble on and complains of wrong lengths; its ook_oregon decoder prints each field, the readings in words and whether the checksum is right.
  If the last bit is 0, it takes the silence after it for one more bit and prints an extra 1, which is in the expected lines; the T is its mark for the end."""
ID, WIRES, IDLE = "ook_oregon", ["data"], {"data": 0}
STACK, SHOW = "ook:data={data},ook_oregon", "ook=frame:info:1111:1010,ook_oregon"
BIT = 1e9 / 1024
LIMITS = [("data", 1, 200_000, 1_100_000), ("data", 0, 400_000, 1_400_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
KINDS = {"F824": ("THGN800,THGN801,THGR810", "Temp_Hum", 15), "C844": ("THWR800", "Temp", 12), "2914": ("PCR800", "Rain", 18), "1984": ("WGR800", "Wind", 17)}      # sigrok's names; nibbles before the checksum
def message(rng):
    r = rng.randrange; k = rng.choice(["F824", "F824", "C844", "2914", "1984"]); digits = lambda n: [r(10) for _ in range(n)]
    b = [int(c, 16) for c in k] + [rng.randint(1, 10) if k in ("F824", "C844") else 0, r(16), r(16), rng.choice([0, 0, 4])]
    if k in ("F824", "C844"): b += digits(2) + [r(5), rng.choice([0, 0, 8])]
    if k == "F824": b += [r(10), rng.randint(1, 9), r(16)]
    if k == "2914": b += digits(10)
    if k == "1984": b += [r(16), r(16), r(16)] + digits(2) + [r(4)] + digits(2) + [r(4)]
    s = sum(b); return b + [s & 15, s >> 4 & 15, r(16), r(16)]
def bits(m): return 8 * {19: 11, 16: 9, 22: 12, 21: 13}[len(m)]                     # each field in whole bytes
def rx(m): m = m + [0] * (len(m) % 2); return [m[i] | m[i + 1] << 4 for i in range(0, len(m), 2)]
def sent(m): return [1] * 24 + [x >> i & 1 for x in [10] + m for i in range(4)]
DIRS = "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split()
def lines(m):
    k = "%X%X%X%X" % tuple(m[:4]); names, kind, n = KINDS[k]; num = lambda a, digits, point: "%g" % (sum(m[a + i] * 10 ** i for i in range(digits)) / 10 ** point); temp = lambda: "-+"[m[11] == 0] + num(8, 3, 1) + "\u2103"
    out = ["Oregon v3 Preamble", "Sync", "SensorID: " + k.lower(), "Ch: %x" % m[4], "RollingCode: %x%x" % (m[5], m[6]), "Flags1: %x" % m[7]] + ["%x" % x for x in m[8:]]
    out += [names + " - " + kind, "Ch %d" % m[4], "Batt " + ("Low" if m[7] & 4 else "OK")]
    out += {"Temp_Hum": lambda: [temp(), "Hum " + num(12, 2, 0) + "%"], "Temp": lambda: [temp()], "Rain": lambda: [num(8, 4, 2) + " in/hr", "Total " + num(12, 6, 3) + " in"],
            "Wind": lambda: ["%s (%d\u00b0)" % (DIRS[m[8]], m[8] * 22.5), "Gust " + num(11, 3, 1) + " m/s", "Speed " + num(14, 3, 1) + " m/s"]}[kind]()
    c = sum(m[:n]); return [str(b) for b in sent(m)] + ["1"] * (1 - m[-1] // 8) + out + ["Checksum %s Calc %X Rx %X%X " % ("OK" if m[n:n + 2] == [c & 15, c >> 4] else "BAD", c, m[n + 1], m[n]), "T"]
def duration(m): return 3e6 + len(sent(m)) * BIT + 12e6
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    half = [x for b in sent(m) for x in (b, 1 - b)] + [0]; out = []
    for i, x in enumerate(half):
        if x != (half[i - 1] if i else 0): out.append((3e6 + i * BIT / 2 - (0 if x else 138_000), {"data": x}))
    return out
