"""Maxim DS28EA00 1-Wire thermometer with two I/O pins, regular speed: one message is one whole transaction: reset, presence, Match ROM or Skip ROM, then one function command with its data.

Document: DS28EA00 datasheet (https://www-cce.cldnet.analog.com/media/en/technical-documentation/data-sheets/DS28EA00.pdf): commands, scratchpad, CRC, slot times. The 70 us slot and the 62 us low of a 0 are ordinary values inside its limits.

WIRE  owr: open drain with a pull-up. Both sides only ever pull it low (0) or let go. Rest = let go = high.
RESET     the master pulls low for 500 us (allowed 480 to 640), lets go, and leaves the wire alone for at least 480 us from there (nominal 500).
          At exactly 480 us the reader's sampling can find it just too short, so stay a little above.
PRESENCE  15 to 60 us after the master let go, the device pulls low for 60 to 240 us, then lets go.
SLOT      every bit is one slot, always begun by the MASTER's falling edge. A slot lasts at least 65 us; nominal here 70 us from falling edge to falling edge. Between two slots the wire is high for at least 5 us.
  write 1   master pulls low for 6 us (allowed 5 to 15), then lets go for the rest of the slot
  write 0   master pulls low for 62 us (allowed 60 to 120), then lets go; high for 8 us (at least 5)
  read      master pulls low for 6 us (allowed 5 to 15) and lets go. The device sends a 1 by leaving the wire alone. It sends a 0 by pulling low too, from soon after the falling edge (before the
            master lets go, so that the wire stays low without a gap) until at least 15 us and at most 60 us after the falling edge. The master looks at the wire just before 15 us after the falling edge.
  The device tells a written 1 from a 0 by looking at the wire 15 to 60 us after the falling edge (typically 30).
All bytes go LEAST significant bit first.

ROM CODE  8 bytes, every device its own: family code 42 (hex, as all codes here), 6 bytes serial number, CRC over these 7. It goes family code first.
CRC  8 bits, x^8 + x^5 + x^4 + 1, start 0, each byte least significant bit first: c = 0; for each bit b: f = (c ^ b) & 1; c >>= 1; if f: c ^= 8C.
  Example (general knowledge, from Maxim's note 27): 02 1C B8 01 00 00 00 -> CRC A2.
MESSAGE  after reset and presence:  55 and the 8 ROM bytes (Match ROM), or CC alone (Skip ROM), all from the master; then one function ("->": from the device):
    44  Convert Temperature         nothing follows here
    48  Copy Scratchpad             nothing follows here
    4E  Write Scratchpad            3 bytes TH, TL, configuration (1F, 3F, 5F or 7F)
    BE  Read Scratchpad             -> 9 bytes: temperature low, high, TH, TL, configuration, FF, 0C (any value here), 10, CRC over the 8 before
    B4  Read Power Mode             -> 8 read slots, all 1 = powered from its supply pin: FF; all 0 = powered from the wire: 00
    F5  PIO Access Read             -> 1 or 2 status bytes: bits 3..0 = latch B, pin B, latch A, pin A; bits 7..4 their opposites
    A5  PIO Access Write            the new state (FC + bit 1 for B, bit 0 for A), then the same byte inverted  -> AA, "taken over"
    99  Chain                       3C (off), 5A (on) or 96 (done), then the same byte inverted  -> AA, "taken over"
  AA after A5 and 99 is the only answer that depends on the message just received: the device gives it when the second byte is the inverse of the first, which it always is here.
m = {"rom": the 8 bytes of the device's ROM code, CRC included (always there, though Skip ROM doesn't use it), "cmd": 55 or CC, "send": the function's bytes from the master, "back": the device's bytes, or []}.
TALK    the chip is the master; class Partner is the device.
LISTEN  the chip is the device; the card plays the master. The chip's host gives it m["rom"] and m["back"] before the start: its own code and what it will answer. Every message is meant for this device. Which command it is, and
        so when to answer, it learns only from the wire.
rx = the bytes the MASTER sent, all a device takes in. The bits the device sent are not among them.
    Examples: Skip ROM, write scratchpad 4B 46 7F -> CC 4E 4B 46 7F.  Skip ROM, chain on -> CC 99 5A A5.  Skip ROM, read scratchpad -> CC BE.
Message bits: one for each slot.

TALKING  the whole message must be over 2.5 ms + 85 us for each slot after the start (nominal: 1 ms + 70 us for each slot). The Partner pulls its presence pulse 30 us after the reset ends, for 120 us, and only if the
  reset was 480 to 640 us. It pulls each 0 from 1 us to 30 us after the falling edge. It takes a low of 5 to 15 us as a 1, one of 60 to 120 us as a 0, and says nothing more after any other length, after a wrong bit, after a slot
  shorter than 60 us, or if a slot comes earlier than 480 us after the reset.
LISTENING  the master is played with the nominal times. It lets go after 6 us in a read slot, so the device must have pulled low before then.
READER  sigrok's three layers: onewire_link prints reset, presence and warnings about broken limits, onewire_network the ROM command, the ROM code and every byte after it, ds28ea00 names the command and its data. After Skip ROM
  ds28ea00 says nothing (it waits for a ROM code); the bytes are still all compared through onewire_network. For A5, F5, B4 and 99 it prints the bytes with a TODO. The recording gets ten samples to its shortest level, and below
  1 million samples a second the reader warns about the sample rate; so the 1s should be low for less than 10 us."""
ID, WIRES, IDLE = "ds28ea00", ["owr"], {"owr": None}
STACK, SHOW = "onewire_link:owr={owr},onewire_network,ds28ea00", "onewire_link=warnings:reset:presence:overdrive,onewire_network=text,ds28ea00=text"
LIMITS = [("owr", 0, 5000, 640_000), ("owr", 1, 5000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["owr"]
def crc8(data):
    c = 0
    for x in data:
        for i in range(8): f = (c ^ x >> i) & 1; c = c >> 1 ^ (0x8C if f else 0)
    return c
def message(rng):
    r = rng.randrange; rom = [0x42] + [r(256) for _ in range(6)]; rom.append(crc8(rom)); conf = rng.choice([0x1F, 0x3F, 0x5F, 0x7F]); f = rng.choice([0x44, 0x48, 0x4E, 0x4E, 0xBE, 0xBE, 0xBE, 0xB4, 0xF5, 0xA5, 0x99]); send, back = [f], []
    if f == 0x4E: send += [r(256), r(256), conf]
    if f == 0xBE: back = [r(256), rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 0xFC, 0xFD, 0xFE, 0xFF]), r(256), r(256), conf, 0xFF, r(256), 0x10]; back.append(crc8(back))
    if f == 0xB4: back = [rng.choice([0xFF, 0xFF, 0])]
    if f == 0xF5: back = [(15 - x) << 4 | x for x in [r(16)] * rng.randint(1, 2)]
    if f in (0xA5, 0x99): x = 0xFC | r(4) if f == 0xA5 else rng.choice([0x3C, 0x5A, 0x96]); send += [x, 255 - x]; back = [0xAA]
    return dict(rom=rom, cmd=rng.choice([0x55, 0x55, 0xCC]), send=send, back=back)
def slots(m):
    """Every slot after the presence pulse: (who sends the bit: "M" master or "D" device, the bit)."""
    return [(who, x >> i & 1) for who, data in (("M", rx(m)), ("D", m["back"])) for x in data for i in range(8)]
def bits(m): return len(slots(m))
FUNCTION = {0x44: "Convert temperature", 0x48: "Copy scratchpad", 0x4E: "Write scratchpad", 0xBE: "Read scratchpad", 0xB4: "Read power mode", 0xF5: "PIO access read", 0xA5: "PIO access write", 0x99: "Chain"}
def lines(m, alone=False):
    p = "Reset/presence: " + ("false" if alone else "true"); f, name = m["send"][0], FUNCTION[m["send"][0]]; match = m["cmd"] == 0x55
    out = ["Reset", p[6:7].upper() + p[7:]] + [p] * 2 + ["ROM command: 0x%02x '%s'" % (m["cmd"], "Match ROM" if match else "Skip ROM")]
    if match: out += ["ROM: 0x%016x" % int.from_bytes(bytes(m["rom"]), "little")] * 2
    for i, x in enumerate(m["send"] + [255 if alone else x for x in m["back"]]):
        out.append("Data: 0x%02x" % x)
        if match: out.append("Function command: 0x%02x '%s'" % (f, name) if not i else "Scratchpad data: 0x%02x" % x if f == 0xBE else "TODO '%s': 0x%02x" % (name.upper(), x))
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
            s.on, s.left = low <= 640_010, list(s.plan)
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
