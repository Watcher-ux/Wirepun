"""AM2302 / DHT22 humidity and temperature sensor (Aosong AM230x), its one-wire protocol: one message is one whole reading: the host's start pulse, the sensor's response, 40 bits.

Document: Aosong "Temperature and humidity module AM2302 Product Manual", table 6 and the data format
(https://files.seeedstudio.com/wiki/Grove-Temperature_and_Humidity_Sensor_Pro/res/AM2302-EN.pdf). It is not Dallas 1-Wire.

WIRE  sda: open drain with a pull-up. Both sides only ever pull it low (0) or let go. Rest = let go = high.
TALK  the chip is the sensor; class Partner is the host, which gives the start pulse.   LISTEN  the chip is the host: it gives the start pulse and takes in the reading.

ONE READING, in order (nominal, and what the manual allows, in us):
  start      the HOST pulls low for 1000 (800 to 20000), then lets go
  wait       high for 30 (20 to 200), until the sensor answers
  response   the SENSOR pulls low for 80 (75 to 85), then lets go: high for 80 (75 to 85)
  40 bits    each: the sensor pulls low for 50 (48 to 55), then lets go: high for 26 (22 to 30) = 0, high for 70 (68 to 75) = 1
  end        the sensor pulls low for 50 (45 to 55) and lets go for good. (This fall ends the last bit's high.)
DATA  5 bytes, most significant bit first: humidity high, humidity low, temperature high, temperature low, checksum.
  Humidity in tenths of a percent, 0 to 999. Temperature in tenths of a degree, -40.0 to 80.0: bit 15 is the sign (1 = below zero), bits 14..0 the size (not two's complement).
  Checksum = sum of the first four bytes, low 8 bits.
Examples, from the manual: 65.8 % and 26.9 degrees = 02 92 01 0D, checksum A2. -10.1 degrees = 80 65.

m = {"rh": 0 to 999, "t": -400 to 800}, both in tenths.
TALK     the Partner pulls low 300 us after the start and lets go somewhere from 1400 to 1600 us after the start, a different time in every message; the sensor answers 20 to 200 us after that.
  The five bytes are known beforehand (a real sensor sends its last measurement).
LISTEN   the sensor is played from a fixed schedule, which can't wait for the chip: its response begins 1440 us after the start (up to 2 % sooner or later, like everything it sends; that keeps its
  bits inside the manual's limits). So the chip must pull low by itself, for at least 800 us, and let go between 1270 and 1390 us after the start: then the wait is within 20 to 200 us for every sensor clock.
  (tools/practice.py plays back a recording of host and sensor together: there the recorded start pulse may hold the wire low for up to 370 us after the chip has let go.)
rx = all five bytes in the order they came, checksum included. It is always right here. The example -> 02 92 01 0D A2.
READER  sigrok's own. It takes 20 to 35 us of high as a 0 and 65 to 80 us as a 1, and gives up at any other length. The recording is sampled at a tenth of its shortest level, so a 0 should be high for
  at least 23 us. It prints start, response, each bit, each byte, both values, the checksum's check and the end."""
ID, WIRES, IDLE = "am230x", ["sda"], {"sda": None}
STACK, SHOW = "am230x:sda={sda}", "am230x=start:response:bit:end:byte:humidity:temperature:checksum"
LIMITS = [("sda", 0, 45_000, 20_000_000), ("sda", 1, 20_000, 200_000)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["sda"]
def message(rng): return dict(rh=rng.randrange(1000), t=rng.randint(-400, 800))
def data(m):
    t = abs(m["t"]) | 0x8000 * (m["t"] < 0); b = [m["rh"] >> 8, m["rh"] & 255, t >> 8, t & 255]; return b + [sum(b) & 255]
def bits(m): return 40
def lines(m):
    out = ["Start", "Response"]
    for i, x in enumerate(data(m)):
        out += ["Bit: %d" % (x >> k & 1) for k in range(7, -1, -1)] + ["Byte: 0x%02x" % x]
        out += {1: ["Humidity: %.1f %%" % (m["rh"] / 10)], 3: ["Temperature: %.1f °C" % (m["t"] / 10)], 4: ["Checksum: OK"]}.get(i, [])
    return out + ["End"]
def lines_alone(m): return []                                            # without the host's start pulse the reader never begins
def rx(m): return data(m)
def duration(m): return 9_000_000
class Partner:
    """The host: only the start pulse."""
    def __init__(s, m): s.off, s.done = 1_400_000 + (m["rh"] * 7919 + m["t"] * 104_729) % 200_001, False
    def see(s, ns, w):
        if s.done: return []
        s.done = True; return [(300_000 - ns, {"sda": 0}), (s.off - ns, {"sda": None})]
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The sensor. The host's start pulse is never drawn here."""
    t, out = 1_440_000, []
    for high in [80] + [70 if x >> k & 1 else 26 for x in data(m) for k in range(7, -1, -1)]:
        low = 80 if not out else 50; out += [(t, {"sda": 0}), (t + low * 1000, {"sda": None})]; t += (low + high) * 1000
    return out + [(t, {"sda": 0}), (t + 50_000, {"sda": None})]
