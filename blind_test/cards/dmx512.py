"""DMX512: the stage lighting bus. One message is one packet: break, mark after break, start code 0 and 1 to 24 channel levels, at 250 kbit/s.

Documents: ANSI E1.11 (DMX512-A) timing as given in Microchip application note AN1076 "Using a PIC Microcontroller for DMX512
Communication" (www.electro-tech-online.com/custompdfs/2009/02/01076A.pdf, table 2) and in the Open Lighting wiki
(wiki.openlighting.org/index.php/DMX).

WIRE  dmx: the logic level of the data line (the true line of the RS-485 pair, before the driver chip). Mark = high = rest, space = low.
  Always driven by the sender; nobody answers.
TALK  the chip is the lighting desk (transmitter).  LISTEN  the chip is a fixture's receiver.

THE PACKET, in order:
  break: low for at least 92 us (typically 100 to 180 us)
  mark after break: high for at least 12 us (at most 1 s)
  slot 0, the start code: 0x00 for ordinary levels
  slots 1 to n: the levels of channels 1 to n, one byte each. A packet may have 1 to 512 channels; here n is 1 to 24.
  then the line rests high. Breaks are at least 1204 us apart, so a short packet is followed by rest; only one packet is sent here.
A SLOT  11 bits of 4 us (allowed 3.92 to 4.08 us): start bit low, 8 data bits least significant first, 2 stop bits high.
  Between slots the line may stay high for longer (up to 1 s in all). In this test every slot is followed by at least 4 us more of high after its two
  stop bits, both in the listening signal (4 to 40 us, different after each slot) and when talking: sigrok's reader needs that gap to
  find its place again; without any gap it slips a little with every slot.
There is no checksum and no length: the packet ends when no more slots come.

WHEN  Talking: begin the break within 80 us of the engines' start. sigrok takes any level of more than 88 us as a break, the rest before the
  packet included. Do not stay high for more than 80 us before the break. No limit on how long the line rests after the packet.
  Listening: the line is high for about 40 us, then the break falls (92 to 180 us long), then the mark after break (12 to 60 us).
  A receiver must take a break of 88 us or more.

HOW IT IS RECORDED  The recording for sigrok gets about ten samples to the shortest level in it, and sigrok's DMX reader counts whole samples per
  bit. So every message has at least one bit that stands alone (a 4 us level), and the recording is only fine enough if 4 us is about 190
  or more of the recording's clocks: at 60 MHz it reads every bit time the standard allows, at slower clocks it can fail on a correct signal.

m = [0, level 1, ..., level n]: the start code and the levels, 2 to 25 bytes
rx = the same bytes in the same order, start code included. The break itself must not be reported as a byte or as an error.
"""
ID, WIRES, IDLE = "dmx512", ["dmx"], {"dmx": 1}
STACK, SHOW = "dmx512:dmx={dmx}", "dmx512=break:mab:startcode:channel:interframe:interpacket:data:error"
BIT = 4000
LIMITS = [("dmx", 0, 3920, 200_000), ("dmx", 1, 3920, 1e9)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def lone(b):
    """Does this byte have a bit that differs from both its neighbours on the wire?"""
    x = [1, 0] + [b >> i & 1 for i in range(8)] + [1, 1]; return any(x[i - 1] != x[i] != x[i + 1] for i in range(1, 11))
def message(rng):
    while True:
        m = [0] + [rng.randrange(256) for _ in range(rng.randint(1, 24))]
        if any(map(lone, m)): return m
def bits(m): return 8 * len(m)
def lines(m):
    out = ["Break", "MAB"]
    for i, b in enumerate(m): out += (["Interframe"] if i else []) + ["Channel %d" % i if i else "Start code", "%d / %s" % (b, hex(b))]
    return out
def rx(m): return m
def duration(m): return 40_000 + 180_000 + 60_000 + 84_000 * len(m) + 200_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    import random
    r = random.Random(bytes(m)); bit = 3980             # 0.5% fast, inside the 2% the standard allows; keeps sigrok's whole-sample bit length at 10 samples or more
    t = 40_000; out = [(t, {"dmx": 0})]; t += r.randrange(92_000, 180_000); out.append((t, {"dmx": 1})); t += r.randrange(12_000, 60_000)
    for b in m:
        for x in [0] + [b >> i & 1 for i in range(8)] + [1]: out.append((t, {"dmx": x})); t += bit
        t += bit + r.randrange(4_000, 40_000)
    return out
