"""Maxim DS2408, 1-Wire switch with eight pins, regular speed: one message is one whole transaction: reset, presence, Match ROM or Skip ROM, then one of the five function commands with its data.

Document: DS2408 datasheet (https://wcm-cce.cldnet.analog.com/media/en/technical-documentation/data-sheets/DS2408.pdf): commands, registers, CRC-16, slot times (supply above 4.5 V). The 70 us slot and the 62 us low of a 0
are ordinary values inside its limits.

WIRE  owr: open drain with a pull-up. Both sides only ever pull it low (0) or let go. Rest = let go = high.
RESET     the master pulls low for 500 us (allowed 480 to 720), lets go, and leaves the wire alone for at least 480 us from there (nominal 500).
          At exactly 480 us the reader's sampling can find it just too short, so stay a little above.
PRESENCE  15 to 60 us after the master let go, the device pulls low for 60 to 240 us, then lets go.
SLOT      every bit is one slot, always begun by the MASTER's falling edge. A slot lasts at least 65 us; nominal here 70 us from falling edge to falling edge. Between two slots the wire is high for at least 5 us.
  write 1   master pulls low for 6 us (allowed 5 to 15), then lets go for the rest of the slot
  write 0   master pulls low for 62 us (allowed 60 to 120), then lets go; high for 8 us (at least 5)
  read      master pulls low for 6 us (allowed 5 to 15) and lets go. The device sends a 1 by leaving the wire alone. It sends a 0 by pulling low too, from soon after the falling edge (before the
            master lets go, so that the wire stays low without a gap) until at least 15 us and at most 60 us after the falling edge. The master looks at the wire just before 15 us after the falling edge.
  The device tells a written 1 from a 0 by looking at the wire 15 to 60 us after the falling edge (typically 30).
All bytes go LEAST significant bit first.

ROM CODE  8 bytes, every device its own: family code 29 (hex, as all codes here), 6 bytes serial number, CRC over these 7. It goes family code first.
CRC  8 bits, x^8 + x^5 + x^4 + 1, start 0, each byte least significant bit first: c = 0; for each bit b: f = (c ^ b) & 1; c >>= 1; if f: c ^= 8C.
  Example (general knowledge, from Maxim's note 27): 02 1C B8 01 00 00 00 -> CRC A2.
MESSAGE  after reset and presence:  55 and the 8 ROM bytes (Match ROM), or CC alone (Skip ROM), all from the master; then one function ("->": from the device):
    F0  Read PIO Registers          address low byte, address high byte (0088 to 008F)  -> the registers from that one on: either 1 or more and the master just stops (never up to 008F), or all up to 008F and then CRC-16 low, high
    F5  Channel-Access Read         -> 1 to 4 bytes, the level of the eight pins each time (the device would go on; the master stops, long before the CRC that comes after 32)
    5A  Channel-Access Write        the new state of the pins, then the same byte inverted  -> AA, "taken over", then the level of the pins (a pin written 1 may be held low from outside)
    CC  Write Conditional Search Register    address low byte, address high byte (008B to 008D), then the registers from that one on, 1 or more, not past 008D
    C3  Reset Activity Latches      -> 1 or 2 bytes AA
  Registers: 88 pin levels, 89 output latches, 8A activity latches, 8B channel selection mask, 8C channel polarity, 8D control/status (bits 6..4 are 0; written: bits 3..0 only), 8E and 8F always FF.
CRC-16  the same way as the CRC above with 16 bits and A001 in place of 8C, start 0, at the end INVERTED; over F0, the two address bytes and all the registers. Low byte first.
    Example: F0 8D 00 88 FF FF -> 46 8A.
  AA after 5A is the only answer that depends on the message just received: the device gives it when the second byte is the inverse of the first, which it always is here.
m = {"rom": the 8 bytes of the device's ROM code, CRC included (always there, though Skip ROM doesn't use it), "cmd": 55 or CC, "send": the function's bytes from the master, "back": the device's bytes, or []}.
TALK    the chip is the master; class Partner is the device.
LISTEN  the chip is the device; the card plays the master. The chip's host gives it m["rom"] and m["back"] before the start: its own code and what it will answer. Every message is meant for this device. Which command it is, and
        so when to answer, it learns only from the wire.
rx = the bytes the MASTER sent, all a device takes in. The bits the device sent are not among them.
    Examples: Skip ROM, pins to 0F -> CC 5A 0F F0.  Skip ROM, read registers 8D to 8F -> CC F0 8D 00.  Skip ROM, mask 81 and polarity FF -> CC CC 8B 00 81 FF.
Message bits: one for each slot.

TALKING  the whole message must be over 2.5 ms + 85 us for each slot after the start (nominal: 1 ms + 70 us for each slot). The Partner pulls its presence pulse 30 us after the reset ends, for 120 us, and only if the
  reset was 480 to 720 us. It pulls each 0 from 1 us to 30 us after the falling edge. It takes a low of 5 to 15 us as a 1, one of 60 to 120 us as a 0, and says nothing more after any other length, after a wrong bit, after a slot
  shorter than 60 us, or if a slot comes earlier than 480 us after the reset.
LISTENING  the master is played with the nominal times. It lets go after 6 us in a read slot, so the device must have pulled low before then.
READER  sigrok's three layers: onewire_link prints reset, presence and warnings about broken limits, onewire_network the ROM command, the ROM code and every byte after it, ds2408 names the command
  and its data. It leaves out the first byte after F5 and after C3, but those are compared through onewire_network; it checks no CRC, only prints the bytes; it words a pin level of AA or FF after 5A as "Success" or "Fail".
  The recording gets ten samples to its shortest level, and below
  1 million samples a second the reader warns about the sample rate; so the 1s should be low for less than 10 us."""
ID, WIRES, IDLE = "ds2408", ["owr"], {"owr": None}
STACK, SHOW = "onewire_link:owr={owr},onewire_network,ds2408", "onewire_link=warnings:reset:presence:overdrive,onewire_network=text,ds2408=text"
LIMITS = [("owr", 0, 5000, 720_000), ("owr", 1, 5000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["owr"]
def crc8(data):
    c = 0
    for x in data:
        for i in range(8): f = (c ^ x >> i) & 1; c = c >> 1 ^ (0x8C if f else 0)
    return c
def crc16(data):
    c = 0
    for x in data:
        for i in range(8): f = (c ^ x >> i) & 1; c = c >> 1 ^ (0xA001 if f else 0)
    return [~c & 255, ~c >> 8 & 255]
def message(rng):
    r = rng.randrange; rom = [0x29] + [r(256) for _ in range(6)]; rom.append(crc8(rom)); f = rng.choice([0xF0, 0xF0, 0xF5, 0x5A, 0x5A, 0xCC, 0xC3]); send, back = [f], []
    if f == 0xF0:
        a = 0x88 + r(8); send += [a, 0]; back = [r(256) for _ in range(5)] + [r(2) << 7 | r(16), 255, 255]; back = back[a - 0x88:]
        if len(back) > 1 and rng.random() < .4: back = back[:rng.randint(1, len(back) - 1)]
        else: back += crc16(send + back)
    if f == 0xF5: back = [r(256)] * rng.randint(1, 4); back[-1] = r(256)
    if f == 0x5A: x = r(256); send += [x, 255 - x]; back = [0xAA, x & rng.choice([255, 255, r(256)])]
    if f == 0xCC: a = 0x8B + r(3); send += [a, 0] + [r(256), r(256), r(16)][a - 0x8B:][:rng.randint(1, 3)]
    if f == 0xC3: back = [0xAA] * rng.randint(1, 2)
    return dict(rom=rom, cmd=rng.choice([0x55, 0x55, 0xCC]), send=send, back=back)
def slots(m):
    """Every slot after the presence pulse: (who sends the bit: "M" master or "D" device, the bit)."""
    return [(who, x >> i & 1) for who, data in (("M", rx(m)), ("D", m["back"])) for x in data for i in range(8)]
def bits(m): return len(slots(m))
FUNCTION = {0xF0: "Read PIO Registers", 0xF5: "Channel Access Read", 0x5A: "Channel Access Write", 0xCC: "Write Conditional Search Register", 0xC3: "Reset Activity Latches"}
def lines(m, alone=False):
    p = "Reset/presence: " + ("false" if alone else "true"); f = m["send"][0]; match = m["cmd"] == 0x55
    out = ["Reset", p[6:7].upper() + p[7:]] + [p] * 2 + ["ROM command: 0x%02x '%s'" % (m["cmd"], "Match ROM" if match else "Skip ROM")]
    if match: x = "ROM: 0x%016x" % int.from_bytes(bytes(m["rom"]), "little"); out += [x, x + " (family code 0x29)"]
    b = m["send"] + [255 if alone else x for x in m["back"]]
    for i, x in enumerate(b):
        out.append("Data: 0x%02x" % x)
        if i == 0: out.append("%s (0x%02x)" % (FUNCTION[f], f))
        elif f in (0xF0, 0xCC) and i > 1: out.append("Target address: 0x%04x" % (b[2] << 8 | b[1]) if i == 2 else "Data: 0x%02x" % x)
        elif f == 0xF5 and i > 1: out.append("PIO sample: 0x%02x" % x)
        elif f == 0x5A and i == 2: out.append("Data: 0x%02x (bit-inversion correct: 0x%02x)" % (b[1], x))
        elif f == 0x5A and i > 2 and x in (0xAA, 0xFF): out.append("Success" if x == 0xAA else "Fail New State")
        elif f == 0xC3 and i > 1: out.append("Success" if x == 0xAA else "Invalid byte")
    return out
def lines_alone(m): return lines(m, True)
def rx(m): return [m["cmd"]] + (m["rom"] if m["cmd"] == 0x55 else []) + m["send"]
def duration(m): return 2_500_000 + 85_000 * bits(m)
class Partner:
    """The device: presence after a good reset, then slot by slot: takes in the master's bits, sends its own, and is silent for good after a wrong one."""
    def __init__(s, m): s.plan = slots(m); s.level, s.fall, s.reset, s.own, s.left, s.on = 1, -1e9, -1e9, -1, [], False
    def see(s, ns, w):
        x, was = w["owr"], s.level; s.level = x
        if x == was or ns < s.own: return []                            # its own edges
        if not x:                                                       # a slot, or a reset, begins
            if s.on and (ns - s.reset < 480_000 or ns - s.fall < 60_000): s.on = False
            s.fall = ns
            if s.on and s.left and s.left[0] == ("D", 0): s.left.pop(0); s.own = ns + 30_100; return [(1000, {"owr": 0}), (30_000, {"owr": None})]
            return []
        low = ns - s.fall
        if low >= 479_990:
            s.on, s.left = low <= 720_010, list(s.plan)
            if not s.on: return []
            s.reset, s.own = ns, ns + 150_100; return [(30_000, {"owr": 0}), (150_000, {"owr": None})]
        if not s.on or not s.left: return []
        if not (4_990 <= low <= 15_010 or 59_990 <= low <= 120_010): s.on = False; return []
        if s.left.pop(0)[1] != int(low < 20_000): s.on = False          # a wrong bit; in its own 1s the master must be short
        return []
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The master. The device's lows are never drawn here."""
    t = 100_000; out = [(t, {"owr": 0}), (t + 500_000, {"owr": None})]; t += 1_000_000
    for who, b in slots(m): out += [(t, {"owr": 0}), (t + (6000 if b or who == "D" else 62_000), {"owr": None})]; t += 70_000
    return out
