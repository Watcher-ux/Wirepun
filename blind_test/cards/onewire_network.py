"""1-Wire network layer, regular speed: one message is one whole transaction: reset, presence, then one of the four ROM commands that choose a device (Read, Match, Skip, Search ROM), and after Match or Skip a function command with its data.

Documents: DS18B20 datasheet (https://www.analog.com/media/en/technical-documentation/data-sheets/DS18B20.pdf), the usual 1-Wire device: ROM commands, function commands, CRC, slots, limits. The way of a search (Maxim's application note 187),
the nominal low of 6 us and the 70 us slot (application note 126) are from general knowledge.

WIRE  owr: open drain with a pull-up. Both sides only ever pull it low (0) or let go. Rest = let go = high.
RESET     the master pulls low for 500 us (allowed 480 to 960), lets go, and leaves the wire alone for at least 480 us from there (nominal 500).
          At exactly 480 us the reader's sampling can find it just too short, so stay a little above.
PRESENCE  15 to 60 us after the master let go, the device pulls low for 60 to 240 us, then lets go.
SLOT      every bit is one slot, always begun by the MASTER's falling edge. A slot lasts 60 to 120 us; nominal here 70 us from falling edge to falling edge. Between two slots the wire is high
          for at least 1 us.
  write 1   master pulls low for 6 us (allowed 1 to 15), then lets go for the rest of the slot
  write 0   master pulls low for 62 us (allowed 60 to 120), then lets go; high for 8 us (at least 1)
  read      master pulls low for 6 us (allowed 1 to 15) and lets go. The device sends a 1 by leaving the wire alone. It sends a 0 by pulling low too, from soon after the falling edge (before the
            master lets go, so that the wire stays low without a gap) until at least 15 us and at most 60 us after the falling edge. The master looks at the wire just before 15 us after the falling edge.
  The device tells a written 1 from a 0 by looking at the wire 15 to 60 us after the falling edge (typically 30).
All bytes go LEAST significant bit first.

ROM CODE  8 bytes, every device its own: family code 28, 6 bytes serial number, CRC over these 7. It goes family code first.
CRC  8 bits, x^8 + x^5 + x^4 + 1, start 0, each byte least significant bit first: c = 0; for each bit b: f = (c ^ b) & 1; c >>= 1; if f: c ^= 8C.
  Example (general knowledge, from Maxim's note 27): 02 1C B8 01 00 00 00 -> CRC A2.
MESSAGE  after reset and presence one of ("->": from the device)
    Read ROM     33 -> its 8 ROM bytes
    Match ROM    55, the 8 ROM bytes from the master, then a function
    Skip ROM     CC, then a function
    Search ROM   F0, then for each of the 64 bits of the ROM code, in the same order as above, THREE slots: the device sends the bit, the device sends the opposite of the bit, the master writes the bit back (the direction it goes on in). A device whose
                 bit is not what the master wrote falls silent until the next reset. There is one device on this bus, so the master reads 0 1 or 1 0 and writes the first of the two.
  function: 44 (Convert T), nothing follows;  or 4E (Write Scratchpad) and 3 bytes: TH, TL, configuration (1F, 3F, 5F or 7F);  or BE (Read Scratchpad) -> 9 bytes, the last one the CRC over the 8 before.
m = {"rom": the 8 bytes of the device's ROM code, CRC included (always there, though Skip ROM doesn't use it), "cmd": 33, 55, CC or F0, "send": the function's bytes from the master, [] after 33 and F0, "back": the 9 bytes of the scratchpad, or []}.
TALK    the chip is the master; class Partner is the device. In a search the chip may take the direction bits from the wire or from its host: they are the same.
LISTEN  the chip is the device; the card plays the master, which in a search writes the right directions. The chip's host gives it m["rom"] and m["back"] before the start: the device's own code and its scratchpad.
        It learns which command it is only from the wire.
rx = the bytes the MASTER sent, all a device takes in; in a search the 64 direction bits are 8 bytes, the ROM code. The bits the device sent are not among them.
    Examples: Skip ROM, write scratchpad 4B 46 7F -> CC 4E 4B 46 7F.  Read ROM -> 33.  Search of the device 28 FF 4C 60 92 16 04 .. -> F0 28 FF 4C 60 92 16 04 ..
Message bits: one for each slot, so 8 + 192 in a search.

TALKING  the whole message must be over 2.5 ms + 85 us for each slot after the start (nominal: 1 ms + 70 us for each slot). The Partner pulls its presence pulse 30 us after the reset ends, for 120 us, and only if the
  reset was 480 to 960 us. It pulls each 0 from 1 us to 30 us after the falling edge. It takes a low of up to 15 us as a 1, one of 60 to 120 us as a 0, and says nothing more after any other length, after a wrong bit, after a slot
  shorter than 60 us, or if a slot comes earlier than 480 us after the reset.
LISTENING  the master is played with the nominal times. It lets go after 6 us in a read slot, so the device must have pulled low before then.
READER  sigrok's onewire_link prints reset, presence, every single bit and warnings about broken limits, its onewire_network the ROM command, the ROM code (in a search the direction bits) and every byte after it. The recording gets ten
  samples to its shortest level, and below 1 million samples a second the reader warns about the sample rate; so the 1s should be low for less than 10 us."""
ID, WIRES, IDLE = "onewire_network", ["owr"], {"owr": None}
STACK, SHOW = "onewire_link:owr={owr},onewire_network", "onewire_link=bit:warnings:reset:presence:overdrive,onewire_network=text"
LIMITS = [("owr", 0, 1000, 960_000), ("owr", 1, 1000, None)]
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
    r = rng.randrange; rom = [0x28] + [r(256) for _ in range(6)]; rom.append(crc8(rom)); cmd = rng.choice([0x33, 0x55, 0x55, 0xCC, 0xCC, 0xF0, 0xF0]); send, back = [], []
    if cmd in (0x55, 0xCC):
        f = rng.choice([0x44, 0x4E, 0x4E, 0xBE, 0xBE]); send = [f]
        if f == 0x4E: send += [r(256), r(256), rng.choice([0x1F, 0x3F, 0x5F, 0x7F])]
        if f == 0xBE: back = [r(256), r(256), r(256), r(256), rng.choice([0x1F, 0x3F, 0x5F, 0x7F]), 0xFF, r(256), 0x10]; back.append(crc8(back))
    return dict(rom=rom, cmd=cmd, send=send, back=back)
def lsb(data): return [x >> i & 1 for x in data for i in range(8)]
def slots(m):
    """Every slot after the presence pulse: (who sends the bit: "M" master or "D" device, the bit)."""
    M, D = (lambda data: [("M", b) for b in lsb(data)]), (lambda data: [("D", b) for b in lsb(data)])
    if m["cmd"] == 0x33: return M([0x33]) + D(m["rom"])
    if m["cmd"] == 0xF0: return M([0xF0]) + [x for b in lsb(m["rom"]) for x in (("D", b), ("D", 1 - b), ("M", b))]
    return M([m["cmd"]] + (m["rom"] if m["cmd"] == 0x55 else []) + m["send"]) + D(m["back"])
def bits(m): return len(slots(m))
def lines(m, alone=False):
    yes = "false" if alone else "true"; b = [1 if alone and who == "D" else b for who, b in slots(m)]; out = ["Reset", "Presence: " + yes, "Reset/presence: " + yes]
    num = lambda v: sum(x << i for i, x in enumerate(v)); c, i = m["cmd"], 8; note = {8: "ROM command: 0x%02x '%s'" % (c, {0x33: "Read ROM", 0x55: "Match ROM", 0xCC: "Skip ROM", 0xF0: "Search ROM"}[c])}
    if c == 0xF0: i = 200; note[i] = "ROM: 0x%016x" % num(b[10::3])
    elif c != 0xCC: i = 72; note[i] = "ROM: 0x%016x" % num(b[8:72])
    for k in range(i + 8, len(b) + 1, 8): note[k] = "Data: 0x%02x" % num(b[k - 8:k])
    for k, x in enumerate(b): out += ["Bit: %d" % x] + ([note[k + 1]] if k + 1 in note else [])
    return out
def lines_alone(m): return lines(m, True)
def rx(m): return [m["cmd"]] + (m["rom"] if m["cmd"] in (0x55, 0xF0) else []) + m["send"]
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
            s.on, s.left = low <= 960_010, list(s.plan)
            if not s.on: return []
            s.reset, s.own = ns, ns + 150_100; return [(30_000, {"owr": 0}), (150_000, {"owr": None})]
        if not s.on or not s.left: return []
        if not (990 <= low <= 15_010 or 59_990 <= low <= 120_010): s.on = False; return []
        if s.left.pop(0)[1] != int(low < 20_000): s.on = False          # a wrong bit; in its own 1s the master must be short
        return []
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The master. The device's lows are never drawn here."""
    t = 100_000; out = [(t, {"owr": 0}), (t + 500_000, {"owr": None})]; t += 1_000_000
    for who, b in slots(m): out += [(t, {"owr": 0}), (t + (6000 if b or who == "D" else 62_000), {"owr": None})]; t += 70_000
    return out
