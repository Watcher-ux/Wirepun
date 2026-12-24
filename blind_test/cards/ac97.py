"""AC'97 (AC-link): one complete audio frame, 256 bits each way, slowed down to BIT_CLK = 1.024 MHz (the real link runs at 12.288 MHz).

Documents: IDT STAC9752A/9753A datasheet, AC-link chapter (https://www.mouser.com/datasheet/2/666/STAC9752A-9753A-DS1-6-532729.pdf), and STAC9766/9767
(https://media.digikey.com/pdf/Data%20Sheets/IDT/STAC9766_67.pdf); both follow Intel's "Audio Codec '97", rev. 2.3, which could not be opened.
That a codec with number 01 also takes its sound from slots 3 and 4 rests on general knowledge.

The two sides: the controller (in the PC's chipset) and a secondary codec, number 01. BIT_CLK comes from the primary codec next to it, so for both sides
it is an INPUT; the card always makes it, whichever side the chip plays.
Wires:
    clk    BIT_CLK, 976.6 ns period, half high, half low. Never driven by the chip. It runs all the time, from a few us after the start of the test.
    sync   SYNC, driven by the controller. Rests 0.
    out    SDATA_OUT, driven by the controller. Rests 0.
    in     SDATA_IN, driven by the codec. Rests 0.
RESET# stays high during a frame and is left out.
sync, out and in change right after a RISING edge of clk and are taken at the next FALLING edge. They must be steady from 10 ns before to 10 ns after
that falling edge (when talking, change them within 400 ns of the rising edge).

The frame: count clocks from rising edge to rising edge. sync goes to 1 one clock BEFORE the first bit: in clock 0 sync = 1 for the first time;
clocks 1 to 256 carry the 256 bits, out and in at the same time. sync is 1 for exactly 16 clocks (0 to 15) and 0 from clock 16 on. The codec notices sync = 1
at the falling edge in clock 0 and puts its first bit on `in` after the next rising edge.
256 bits = slot 0 with 16 bits, then slots 1 to 12 with 20 bits each. MOST significant bit first everywhere.
One frame is the message. After it sync, out and in are 0 (a running link would start the next frame during clock 256; this one stops).

Output frame (out), controller to codec number 01:
    slot 0   16 bits   1 00 11 00000000 0 01 = 9801, always the same here: bit 15 = frame valid; bits 14, 13 = 0, as they must be for a secondary codec (its
                       number says instead that slots 1 and 2 count); bits 12, 11 = slots 3 and 4 valid; bits 10 to 3 = slots 5 to 12 not; bit 2 = 0; bits 1, 0 = codec number 01
    slot 1   20 bits   bit 19 = 1 for read, 0 for write; bits 18 to 12 = register address (even); bits 11 to 0 = 0
    slot 2   20 bits   bits 19 to 4 = the 16 data bits to write; bits 3 to 0 = 0. All 0 for a read.
    slot 3, slot 4     20 bits each: left and right sample
    slots 5 to 12      all 0
Input frame (in), codec to controller, at the same time:
    slot 0   16 bits   bit 15 = 1 (codec ready); bits 14, 13 = slots 1 and 2 valid; bits 12, 11 = 1 (slots 3 and 4 valid); the rest 0. So F800 or 9800.
    slot 1   20 bits   answer to the read in the frame BEFORE this one, if there was one: bit 19 = 0, bits 18 to 12 = that register's address, bits 11 to 0 = 0
    slot 2   20 bits   bits 19 to 4 = that register's 16 bits, bits 3 to 0 = 0
                       With no such answer, slots 1 and 2 are all 0 and tag bits 14, 13 are 0.
    slot 3, slot 4     20 bits each: left and right sample from the codec's converter
    slots 5 to 12      all 0
Nothing the codec sends depends on the frame it is just receiving. There is no checksum.

Message: m = {"read": bool, "reg": 0..126 even, "data": 0..65535 (0 for a read), "left", "right": 0..2^20-1,
              "status": None or (register, value), "in_left", "in_right": 0..2^20-1}. The last three are the input frame.
Talk: the chip is the controller: it drives sync and out. The card's partner makes clk and sends the input frame on `in`. What the controller
does with the input frame is not judged (it has no rx in this direction).
Listen: the chip is the codec: it takes the output frame and sends the input frame on `in`.
Bytes (rx), what the codec's host gets, 9 bytes: slot 1's upper 8 bits (read bit and register address), the data (2 bytes, high first, 00 00 for a read), left and
right sample (3 bytes each, right-aligned, high byte first). Not the tag, nor the reserved bits and empty slots.
Example: write 0808 to register 02, left = 12345, right = ABCDE: slots 9801 02000 08080 12345 ABCDE, then eight times 00000; rx = 02 08 08 01 23 45 0A BC DE.

sigrok prints all 13 slots of both directions as numbers, the tags' parts, the valid slots' content, and an error for reserved bits that are not 0.
It knows no codec numbers, so it shows slots 1 and 2 of the output frame only as numbers."""
ID, WIRES, IDLE = "ac97", ["clk", "sync", "out", "in"], {"clk": 0, "sync": 0, "out": 0, "in": None}
STACK = "ac97:sync={sync}:clk={clk}:out={out}:in={in}"
SHOW = "ac97=" + ":".join("slot-%s-%s" % (d, x) for d in ("out", "in") for x in ["raw", "tag"] + (["cmd-addr", "cmd-data"] if d == "out" else ["sts-addr", "sts-data"])
                          + ["%02d" % i for i in range(3, 12)] + ["io-ctrl" if d == "out" else "io-sts"]) + ":warning:error"
P = 1e9 / 1.024e6
LIMITS = [("sync", 1, 15.5 * P, 16.5 * P), ("out", None, .6 * P, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = "clock fixed at 12.288 MHz, 41 ns a level; the chip needs 50 ns"
LISTENER_DRIVES = ["in"]
def message(rng):
    rd = rng.random() < .5; s = lambda: rng.getrandbits(20)
    return dict(read=rd, reg=2 * rng.randrange(64), data=0 if rd else rng.randrange(65536), left=s(), right=s(),
                status=(2 * rng.randrange(64), rng.randrange(65536)) if rng.random() < .5 else None, in_left=s(), in_right=s())
def out_slots(m): return [0x9801, m["read"] << 19 | m["reg"] << 12, m["data"] << 4, m["left"], m["right"]] + [0] * 8
def in_slots(m):
    r, v = m["status"] or (0, 0)
    return [0xF800 if m["status"] else 0x9800, r << 12, v << 4, m["in_left"], m["in_right"]] + [0] * 8
def frame_bits(slots): return [v >> i & 1 for n, v in enumerate(slots) for i in range(19 if n else 15, -1, -1)]
def bits(m): return 16 + 12 * 24                          # the output frame: all 13 slots
def show(n, v, tag, out):
    """What sigrok says about one slot besides its number."""
    if n == 0: return ["READY: 1", "VALID: %3x" % (v >> 3 & 0xfff)] + (["reserved bit error"] if v & 4 else []) + ["CODEC: %x" % (v & 3)]
    if not tag >> 15 - n & 1: return []
    if n > 2: return ["%05x" % v]
    if n == 2: return ["DATA: %4x" % (v >> 4)] + (["reserved bits error"] if v & 15 else [])
    a = v >> 12 & 127; l = [("READ" if v >> 19 else "WRITE")] if out else ["reserved bit error"] if v >> 19 else []
    l += ["ADDR: %2x" % a] + (["odd register address"] if a & 1 else [])
    if not out: l.append("REQ: %3x" % (v >> 2 & 0x3ff))
    elif v >> 2 & 0x3ff: l.append("reserved bit error")
    return l + (["reserved bit error"] if v & 3 else [])
def both(o, i):
    r = []
    for n in range(13): w = 5 if n else 4; r += ["%0*x" % (w, o[n]), "%0*x" % (w, i[n])] + show(n, o[n], o[0], True) + show(n, i[n], i[0], False)
    return r
def lines(m): return both(out_slots(m), in_slots(m))
def lines_alone(m): return both(out_slots(m), [0xffff] + [0xfffff] * 12)          # nobody drives `in`: the pull-up makes it 1
def rx(m): return [m["read"] << 7 | m["reg"], m["data"] >> 8, m["data"] & 255] + [b for x in (m["left"], m["right"]) for b in x.to_bytes(3, "big")]
def duration(m): return 400_000                           # the frame takes 251 us
class Partner:
    """The primary codec's clock, and the codec that sends the input frame when it sees sync go to 1."""
    def __init__(s, m): s.bits, s.q, s.sync, s.clk, s.t = frame_bits(in_slots(m)), [], 1, 0, None
    def see(s, ns, w):
        if s.t is None:
            s.t, s.clk = ns, 1 if w["clk"] else None
            return [(1, {"clk": 0, "in": 0})]
        if w["clk"] == s.clk: return []
        s.clk = w["clk"]; s.t += P / 2; act = []
        if s.clk: act = [(10, {"in": s.q.pop(0) if s.q else 0})]
        else:
            if w["sync"] and not s.sync: s.q = list(s.bits)
            s.sync = w["sync"]
        return act + [(s.t - ns, {"clk": 1 - s.clk})]
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller, with the primary codec's clock."""
    out, d = [], frame_bits(out_slots(m))
    for k in range(350):
        t = 2000 + k * P; i = k - 6                       # i = the frame's clock number
        out += [(t, {"clk": 1}), (t + 15, {"sync": int(0 <= i < 16), "out": d[i - 1] if 1 <= i <= 256 else 0}), (t + P / 2, {"clk": 0})]
    return out
