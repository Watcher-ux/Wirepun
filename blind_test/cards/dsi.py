"""DSI, Tridonic's Digital Serial Interface for lamp ballasts (the forerunner of DALI). One message is one frame from the controller: the light level, one byte.

Documents: Wikipedia "Digital Serial Interface" (one byte for the level, Manchester code, 1200 baud, 1 start bit, 8 data bits, 4 stop bits), and sigrok's recording
of a real controller, a Rako WDA-600 (sigrok-dumps, dsi/rako_wda-600), a dimming ramp, from which timing, polarity, bit order and rest were measured for this card. Tridonic's own
specification could not be read. The tolerance is DALI's, +-10%: an assumption.
1200 baud counts HALF bits: in the recording a half bit is 830 to 840 us, so 600 bits go over the wire in a second. sigrok's decoder has the same 1666.7 us a bit.

WIRE  dsi: always driven by the controller; the ballast never answers. Rests at 0.
CODE  Manchester. Te = half a bit = 833.3 us (allowed 750 to 917 us). A bit is 2 Te = 1666.7 us:
    bit 0 = low for one Te, then high for one Te (rising edge in the middle)
    bit 1 = high for one Te, then low for one Te (falling edge in the middle)
  So inside a frame the wire is never at one level for more than 2 Te.
FRAME
  start bit: a 0 (low, then high). Its low half can't be told from rest: the first thing that happens on the wire is the rising edge in its middle.
  8 data bits, most significant bit first
  stop: the wire at 0 for at least 4 bit times (8 Te = 6.7 ms). After a last bit 0 the wire falls at the end of that bit, after a last bit 1 it is low already.
  No checksum.
EXAMPLE  level 0x80: L H | H L | L H | L H | L H | L H | L H | L H | L H | then L (H, L = one Te high, low).
  Level 0x01: high 1 Te and low 1 Te seven times over, then high 2 Te, then rest.
Level 0 = off, 255 = full light. A controller repeats its frame now and then (the recorded one after 6 bit times of rest); here every frame is a message.

m = [level], 0 to 255
TALK  the chip is the controller.  LISTEN  the chip is the ballast; it only listens. The controller's clock may be 5% off.
rx = [level]. Example: the frame above gives 80.
sigrok prints the 9 bits (the start bit is a 0), the start bit twice, the byte in hex and the level in percent, rounded down.
THE READER  is sigrok's own dsi decoder, unchanged. On a wire that rests at 0 it takes the first moment of a recording for an edge and is ready only after 2.9 ms
  of rest. Therefore STACK hands it the recording with 10 ms more rest in front (the wire has been resting before the recording starts). So a program needn't wait."""
import subprocess, tempfile
ID, WIRES, IDLE = "dsi", ["dsi"], {"dsi": 0}
SHOW = "dsi=bit:startbit:level:raw"
def STACK(log, end):
    """log: [(ns, {"dsi": level})], end in ns. Sampled at 1 MHz after 10 ms of rest; returns what sigrok-cli's dsi decoder prints."""
    n = lambda t: round(t / 1000); data = bytearray(10_000)
    for i, (t, w) in enumerate(log): data += bytes([w["dsi"]]) * (n(log[i + 1][0] if i + 1 < len(log) else end) - n(t))
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(data); f.flush()
        r = subprocess.run(["sigrok-cli", "-i", f.name, "-I", "binary:numchannels=8:samplerate=1000000", "-P", "dsi:dsi=0:polarity=active-high", "-A", SHOW], capture_output=True, text=True, timeout=600)
    if r.returncode: raise SystemExit("sigrok-cli failed: " + r.stderr[-500:])
    return [l.split(": ", 1)[1] for l in r.stdout.splitlines() if ": " in l]
TE = 1e9 / 1200
LIMITS = [("dsi", None, 750_000, 1_834_000)]
CLOCK_ERROR = 0.05
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return [rng.randrange(256)]
def bits(m): return 8
def code(m): return [0] + [m[0] >> i & 1 for i in range(7, -1, -1)]                      # start bit and data bits
def lines(m): return ["%d" % b for b in code(m)] + ["Startbit: 0"] * 2 + ["Data: %02X" % m[0], "Level: %d%%" % (m[0] / 2.55)]
def rx(m): return m
def duration(m): return 2e6 + 18 * TE + 10 * TE
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    half = [x for b in code(m) for x in ((1, 0) if b else (0, 1))] + [0]
    return [(2e6 + i * TE, {"dsi": x}) for i, x in enumerate(half) if x != (half[i - 1] if i else 0)]
