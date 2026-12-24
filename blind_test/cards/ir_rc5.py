"""RC-5, Philips' infrared remote control code. One message is one frame, 14 bits, as one press of a key sends it.

Documents: Wikipedia "RC-5" (fields, 1.778 ms a bit, repeat after 113.8 ms), Microchip's "RC5 Coding Scheme" (two start bits, always 1, control bit, 5 system
bits, 6 command bits), and sigrok's recording of a real remote behind a receiver (sigrok-dumps, ir/rc-5/hama_8in1), where polarity, bit order and
real lengths were checked: halves of 866 to 890 us. The +-10% allowed here is general knowledge about such receivers.

WIRE  ir: the demodulated signal, as a three-pin infrared receiver (TSOP type) gives it: 0 while it sees the 36 kHz light, 1 = dark = rest. The carrier is not
  on the wire (a real remote switches it with this signal). Always driven by the sending side; there is no answer.
CODE  two-phase code. Half a bit = 889 us (allowed 800 to 978 us), a bit = 1778 us:
    bit 1 = 1 (dark) for the first half, then 0 (light) for the second half: falling edge in the middle
    bit 0 = 0 (light) for the first half, then 1 (dark) for the second half: rising edge in the middle
  So inside a frame the wire is never at one level for more than two halves.
FRAME  14 bits, in this order:
    start bit 1, always 1 (its dark first half can't be told from rest: the first thing on the wire is the falling edge in its middle)
    start bit 2, always 1 (in extended RC-5 this is the inverted 7th command bit; not used here)
    toggle bit: changes with every new press of a key
    address, 5 bits, most significant first: the kind of device
    command, 6 bits, most significant first
  Then the wire goes to 1 (after a last bit 1 at the end of that bit; after a last bit 0 it is there already) and rests. No checksum.
EXAMPLE  toggle 1, address 5, command 1: bits 1 1 1 0 0 1 0 1 0 0 0 0 0 1. From the first falling edge the wire is, in halves:
  0 for 1, 1 for 1, 0 for 1, 1 for 1, 0 for 2, 1 for 1, 0 for 1, 1 for 2, 0 for 2, 1 for 2, 0 for 2, 1 for 1, 0 for 1, 1 for 1, 0 for 1, 1 for 1, 0 for 1, 1 for 1, 0 for 1, 1 for 2, 0 for 1, then rest.
A key held down repeats the frame every 113.8 ms. One frame is one message here.

m = {"toggle": 0 or 1, "address": 0..31, "command": 0..63}
TALK  the chip is the remote.  LISTEN  the chip is the set behind the infrared receiver; it only listens. The remote's clock may be 2% off.
rx = [toggle, address, command], three bytes. Example above: 01 05 01. The two start bits are not handed over.
sigrok prints the 14 bits and each field, with the names it knows for addresses and commands."""
ID, WIRES, IDLE = "ir_rc5", ["ir"], {"ir": 1}
STACK, SHOW = "ir_rc5:ir={ir}:polarity=active-low:protocol=standard", "ir_rc5=bit:startbit1:startbit2:togglebit-0:togglebit-1:address:command"
HALF = 889_000
LIMITS = [("ir", None, 800_000, 1_956_000)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
NAMES = {}                                                # sigrok's own list of names, only to know what it will print
exec(open("/usr/share/libsigrokdecode/decoders/ir_rc5/lists.py").read(), NAMES)
def message(rng): return dict(toggle=rng.randrange(2), address=rng.randrange(32), command=rng.choice([rng.randrange(64), rng.randrange(22)]))
def bits(m): return 24
def code(m): return [1, 1, m["toggle"]] + [m["address"] >> i & 1 for i in range(4, -1, -1)] + [m["command"] >> i & 1 for i in range(5, -1, -1)]
def lines(m):
    a, c = m["address"], m["command"]; kind = "VCR" if a in (5, 6) else "TV"
    return ["%d" % b for b in code(m)] + ["Startbit1: 1", "Startbit2: 1", "Togglebit: %d" % m["toggle"],
            "Address: %d (%s)" % (a, NAMES["system"].get(a, ["Unknown"])[0]), "Command: %d (%s)" % (c, NAMES["command"][kind].get(c, ["Unknown"])[0])]
def rx(m): return [m["toggle"], m["address"], m["command"]]
def duration(m): return 3e6 + 28 * HALF + 10e6
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    half = [x for b in code(m) for x in ((1, 0) if b else (0, 1))] + [1]
    return [(3e6 + i * HALF, {"ir": x}) for i, x in enumerate(half) if x != (half[i - 1] if i else 1)]
