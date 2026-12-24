"""USB Power Delivery: one PD message (header and 0 to 5 data objects) on the CC wire at 300 kbit/s, and the GoodCRC message that the other port must answer with.

Documents: the USB Power Delivery specification 2.0/3.x, chapters 5 (physical layer) and 6 (protocol layer); times as in TI's TUSB422 datasheet
(https://www.ti.com/document-viewer/TUSB422/datasheet/timing-requirements-a-1475067680-timingreq.html);
https://jason-cerundolo-dc1l.squarespace.com/blog/2017/2/1/usb-c-for-engineers-part-3 (orders, GoodCRC); 4b5b codes as in sigrok's decoder.

The wire `cc1` is shared by both ports, one speaks at a time. The speaker drives it high and low and lets go of it afterwards. Here it rests at 1.
Bits are biphase mark coded (BMC). One bit time (UI) is 3.33 us nominal (allowed 3.03 to 3.70 us):
    the level changes at the start of every bit; in a 1 it also changes in the middle; in a 0 it does not.
The speaker's first change is the falling edge that starts the first preamble bit: the preamble begins with a low level.
End: the level changes once more at the end of the last bit. If that made it low, it stays low; if it made it high, it stays high for about 1 UI and then goes
low. The line is held low for 1 to 23 us (nominal 2 us) and let go, at most 23 us after the end of the last bit.

One frame, in this order:
    preamble   64 bits: 0, 1, 0, 1, ... (starts with 0, ends with 1)
    SOP        four 5-bit symbols: Sync-1, Sync-1, Sync-1, Sync-2
    header     16 bits
    data       0 to 5 data objects of 32 bits (as many as the header says)
    CRC        32 bits
    EOP        one 5-bit symbol
From header to CRC every 4 bits become a 5-bit symbol. Order: the lowest byte first, in a byte the lower 4 bits first, and every symbol's 5 bits
from the lowest (rightmost here) to the highest:
    0 11110   1 01001   2 10100   3 10101   4 01010   5 01011   6 01110   7 01111
    8 10010   9 10011   A 10110   B 10111   C 11010   D 11011   E 11100   F 11101
    Sync-1 11000   Sync-2 10001   EOP 01101
So Sync-1 goes out as 0, 0, 0, 1, 1 and EOP as 1, 0, 1, 1, 0.

Header: bits 3..0 message type, bit 4 = 0, bit 5 data role (1 = DFP), bits 7..6 revision (01 = 2.0, 10 = 3.0), bit 8 power role (1 = source),
bits 11..9 message ID, bits 14..12 number of data objects, bit 15 = 0.
CRC: the usual CRC-32 of Ethernet and zip (polynomial 0x04C11DB7, bits taken in lowest first, start 0xFFFFFFFF, result inverted) over the header's and the data's bytes
in the order they are sent; it is itself sent lowest byte first like a data object. In Python zlib.crc32(bytes(m)).

GoodCRC: the port that received a frame with a right CRC answers with a frame of its own, built the same way (preamble, SOP, header, CRC, EOP), without data objects. It starts
25 to 195 us after the end of the last bit of the frame. Its header: type 1, the received message's ID and revision, the answering port's own roles, which are here always the opposite
of the sender's: header = 0x0001 | (received & 0x0EC0) | (~received & 0x0120). (The specification leaves the revision in a GoodCRC partly free; this card wants the copy.)

Message: m = list of bytes as sent, header and data objects, each lowest byte first, without the CRC. Used: control messages (Accept, Reject, PS_RDY, Get_Source_Cap, Get_Sink_Cap,
DR_Swap, PR_Swap, VCONN_Swap, Wait, Soft_Reset), Source_Capabilities with 1 to 5 objects, Sink_Capabilities with 1 or 2, Request with 1, vendor messages (structured VDM) with 1 to 4.
Example: [0x82, 0x16, 0x2C, 0xB1, 0x04, 0x23] = Request, object 0x2304B12C, from a sink that is UFP, revision 3.0, ID 3: header 0x1682, CRC 0xE5694685, sent as 85 46 69 E5.
The header's 20 bits go out as 00101 01001 01110 10010. The GoodCRC to it: header 0x07A1, sent as A1 07, CRC 0x68A10AF4, sent as F4 0A A1 68.

Talk: the chip is the port that sends the message. The card's partner answers with the GoodCRC, about 50 us after the line was let go. The chip need not read it.
Listen: the chip is the other port: it takes in the message and answers with the GoodCRC.
Bytes (rx): the message's bytes in the order they came, header and data objects, no CRC, for the example 2 + 4 bytes. The number of data objects is in the header.
All messages have a right CRC, so that a listener stays silent after a wrong one is not tested.
The other side's bit rate may be up to 10% off: a PD receiver has to take 270 to 330 kbit/s.

sigrok prints for each of the two frames: Preamble, SOP, H:.... (header in hex), who sent it and the message's name, [n]........ for each data object,
CRC:........, EOP; and warnings (bad CRC, no EOP...), of which there must be none. It does not check that the preamble has all 64 bits, nor when the answer came."""
import zlib
ID, WIRES, IDLE = "usb_power_delivery", ["cc1"], {"cc1": None}
STACK, SHOW = "usb_power_delivery:cc1={cc1}", "usb_power_delivery=type:preamble:sop:header:data:crc:eop:warnings:src:snk"
LIMITS = [("cc1", 0, 1000, 23_000), ("cc1", 1, 1400, 195_000)]        # half a bit is 1.5 to 1.85 us; the longest high is the wait for the answer
CLOCK_ERROR = 0.10
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["cc1"]
UI = 1e9 / 300e3
CODE = [0b11110, 0b01001, 0b10100, 0b10101, 0b01010, 0b01011, 0b01110, 0b01111, 0b10010, 0b10011, 0b10110, 0b10111, 0b11010, 0b11011, 0b11100, 0b11101]
SYNC1, SYNC2, EOP = 0b11000, 0b10001, 0b01101
CONTROL = {3: "ACCEPT", 4: "REJECT", 6: "PS RDY", 7: "GET SOURCE CAP", 8: "GET SINK CAP", 9: "DR SWAP", 10: "PR SWAP", 11: "VCONN SWAP", 12: "WAIT", 13: "SOFT RESET", 1: "GOOD CRC"}
DATA = {1: "SOURCE CAP", 2: "REQUEST", 4: "SINK CAP", 15: "VDM"}
def message(rng):
    r = rng.randrange; source, dfp, rev, mid = r(2), r(2), rng.choice([1, 2]), r(8)
    fixed = lambda volts: volts * 20 << 10 | rng.randint(50, 500)                                # 50 mV and 10 mA units
    kind = rng.choice(["control", "source", "sink", "request", "vdm"]); objs = []
    if kind == "control":
        typ = rng.choice([3, 4, 6, 7, 8, 9, 10, 11, 12, 13]); mid = 0 if typ == 13 else mid
    elif kind == "source": typ, source, objs = 1, 1, [r(64) << 24 | fixed(5)] + [fixed(v) for v in (9, 12, 15, 20)[:r(5)]]
    elif kind == "sink": typ, source, objs = 4, 0, [r(64) << 24 | fixed(5)] + [fixed(v) for v in (9,)[:r(2)]]
    elif kind == "request": typ, source, objs = 2, 0, [rng.randint(1, 5) << 28 | r(32) << 23 | r(1024) << 10 | r(1024)]
    else: typ, objs = 15, [rng.choice([0xFF00, 0xFF01, r(65536)]) << 16 | 0x8000 | r(4) << 13 | r(7) << 8 | r(4) << 6 | rng.randint(1, 6)] + [rng.getrandbits(32) for _ in range(r(4))]
    head = typ | dfp << 5 | rev << 6 | source << 8 | mid << 9 | len(objs) << 12
    return list(head.to_bytes(2, "little")) + [b for o in objs for b in o.to_bytes(4, "little")]
def answer(m):
    """The GoodCRC to message m, as bytes without its CRC."""
    h = m[0] | m[1] << 8; return list((0x0001 | h & 0x0EC0 | ~h & 0x0120).to_bytes(2, "little"))
def crc(m): return zlib.crc32(bytes(m))
def bits(m): return 8 * (len(m) + 4)
def frame_lines(m):
    h = m[0] | m[1] << 8; src, dfp = h >> 8 & 1, h >> 5 & 1; n = h >> 12 & 7
    who = ("SRC" if src else "SNK") + ("" if src == dfp else "/DFP" if dfp else "/UFP")
    return ["Preamble", "SOP", "H:%04x" % h, "(r%d) %s[%d]: %s" % ((h >> 6 & 3) + 1, who, h >> 9 & 7, (DATA if n else CONTROL)[h & 15])] \
        + ["[%d]%08x" % (i, int.from_bytes(bytes(m[2 + 4 * i:6 + 4 * i]), "little")) for i in range(n)] + ["CRC:%08x" % crc(m), "EOP"]
def lines(m): return frame_lines(m) + frame_lines(answer(m))
def lines_alone(m): return frame_lines(m)
def rx(m): return list(m)
def frame_bits(m):
    """All bits of the frame of m in the order they go out."""
    nib = [x for b in m + list(crc(m).to_bytes(4, "little")) for x in (b & 15, b >> 4)]
    return [0, 1] * 32 + [s >> i & 1 for s in [SYNC1] * 3 + [SYNC2] + [CODE[x] for x in nib] + [EOP] for i in range(5)]
def wave(m, t):
    """The frame of m on the wire, starting at t ns."""
    out, lvl = [], 1
    def flip(at):
        nonlocal lvl
        lvl ^= 1; out.append((at, {"cc1": lvl}))
    for b in frame_bits(m):
        flip(t)
        if b: flip(t + UI / 2)
        t += UI
    flip(t)
    if lvl: t += UI; flip(t)
    return out + [(t + 2000, {"cc1": None})]
def duration(m): return 20_000 + UI * 1.1 * (len(frame_bits(m)) + 2) + 195_000 + UI * 1.1 * 155 + 1_300_000     # sigrok needs 1 ms of rest to close a frame
class Partner:
    """The other port: once the message is over and the line has been at 1 for 12 us, it sends the GoodCRC 40 us later."""
    def __init__(s, m): s.m, s.line, s.last, s.n = m, 1, 0, 0
    def see(s, ns, w):
        if w["cc1"] != s.line: s.line, s.last, s.n = w["cc1"], ns, s.n + 1
        elif s.n >= 100 and s.line and ns - s.last > 12_000: s.n = -1e9; return wave(answer(s.m), 40_000)
        return []
# ---- the reference signal: not shown to the program writer ----
def reference(m): return wave(m, 20_000)
