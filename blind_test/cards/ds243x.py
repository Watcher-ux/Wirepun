"""Maxim DS2432, 1-Wire EEPROM with 128 bytes: one message is one whole 1-Wire transaction: reset, presence, device selection, then Read Memory, Write Scratchpad or Read Scratchpad with address and data.

Documents: DS2432 abridged datasheet (https://www.mouser.com/datasheet/2/256/maxim%20integrated%20products_ds2432-1178831.pdf): E/S byte, what the CRC-16 of Write Scratchpad covers, ROM commands. The three
commands' byte order is in its full version only; it is taken from sigrok's reader and general knowledge (they are the same in Maxim's other 1-Wire EEPROMs). Slots, reset and limits: DS18B20 datasheet
(https://www.analog.com/media/en/technical-documentation/data-sheets/DS18B20.pdf); nominal low of 6 us and 70 us slot: Maxim's application note 126, general knowledge.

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
All bytes go LEAST significant bit first, numbers of 2 bytes least significant byte first.

MESSAGE  after reset and presence the master sends CC (Skip ROM), or 55 (Match ROM) and the device's 8-byte ROM code: family code 33, 6 bytes serial number, CRC-8. Then one of ("->": from the device)
    read memory        F0 TA1 TA2 -> d1 .. dn                       n = 1 to 8, from address TA2:TA1 = 0000 to 007F on, not past 007F. No CRC here; the master just stops
    write scratchpad   0F TA1 TA2 d1 .. d8 -> crcL crcH             the address is a multiple of 8, 0000 to 0078
    read scratchpad    AA -> TA1 TA2 E/S d1 .. d8 crcL crcH      what the last Write Scratchpad left. E/S = 5F, or DF after the data has been copied to the memory
  Nothing follows; the next reset would be the next message.
CRC-8 (in the ROM code)  over its first 7 bytes: c = 0; for each bit b, least significant first: f = (c ^ b) & 1; c >>= 1; if f: c ^= 8C.
CRC-16  the same way with 16 bits and A001 in place of 8C, start 0, at the end INVERTED; over the command byte and everything after it up to the CRC. Low byte first.
    Example: AA 08 00 5F 11 22 33 44 55 66 77 88 -> 12 FE.
m = {"rom": the 8 bytes of the ROM code, or [] for Skip ROM; "send": [command and what else the master sends after the ROM part]; "back": [all bytes from the device, CRC included]}.
TALK    the chip is the master; class Partner is the device, which answers only if everything the master sent is right.
LISTEN  the chip is the device; the card plays the master. The chip's host gives it m["back"] before the start: memory or scratchpad content. After Write Scratchpad that is the CRC-16 of what has just come in,
        so not something a device knows by itself; the host gives it because it knows what will come, and a chip that works it out itself is as good. The device sends nothing before
        the master's last byte, and needn't check the ROM code: it is its own.
rx = the bytes the MASTER sent, all a device takes in. Example: Skip ROM, read 2 bytes at 0010 -> CC F0 10 00.

TALKING  the whole message must be over 2.5 ms + 85 us for each bit after the start (nominal: 1 ms + 70 us for each bit). The Partner pulls its presence pulse 30 us after the reset ends, for 120 us, and only if the
  reset was 480 to 960 us. It pulls each 0 from 1 us to 30 us after the falling edge. It takes a low of up to 15 us as a 1, one of 60 to 120 us as a 0, and says nothing more after any other length, after a slot
  shorter than 60 us, or if a slot comes earlier than 480 us after the reset.
LISTENING  the master is played with the nominal times. It lets go after 6 us in a read slot, so the device must have pulled low before then.
READER  sigrok's three layers: onewire_link prints reset, presence and warnings about broken limits, onewire_network the ROM command, the ROM code and every byte after it, ds243x the command, address, data and
  whether the CRC-16 is right. The recording gets ten samples to its shortest level, and below 1 million samples a second the reader warns about the sample rate; so the 1s should be low for less than 10 us."""
ID, WIRES, IDLE = "ds243x", ["owr"], {"owr": None}
STACK, SHOW = "onewire_link:owr={owr},onewire_network,ds243x", "onewire_link=warnings:reset:presence:overdrive,onewire_network=text,ds243x=text"
LIMITS = [("owr", 0, 1000, 960_000), ("owr", 1, 1000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["owr"]
def crc(data, poly):
    c = 0
    for x in data:
        for i in range(8): f = (c ^ x >> i) & 1; c = c >> 1 ^ (poly if f else 0)
    return c
def crc16(data): return list((crc(data, 0xA001) ^ 0xFFFF).to_bytes(2, "little"))
def message(rng):
    r = rng.randrange; rom = [0x33] + [r(256) for _ in range(6)]; rom = rom + [crc(rom, 0x8C)] if rng.random() < .5 else []
    kind = rng.choice([0xF0, 0xF0, 0x0F, 0xAA]); data = [r(256) for _ in range(8)]; a = r(16) * 8
    if kind == 0xF0: a = r(128); return dict(rom=rom, send=[kind, a, 0], back=data[:rng.randint(1, min(8, 128 - a))])
    if kind == 0x0F: x = [kind, a, 0] + data; return dict(rom=rom, send=x, back=crc16(x))
    x = [a, 0, rng.choice([0x5F, 0x5F, 0xDF])] + data; return dict(rom=rom, send=[kind], back=x + crc16([kind] + x))
def sent(m): return ([0x55] + m["rom"] if m["rom"] else [0xCC]) + m["send"]           # what the master sends
def bits(m): return 8 * len(sent(m) + m["back"])
def lsb(data): return [x >> i & 1 for x in data for i in range(8)]
def lines(m, alone=False):
    yes = "false" if alone else "true"; out = ["Reset", "Presence: " + yes] + ["Reset/presence: " + yes] * 2; back = [255] * len(m["back"]) if alone else m["back"]; rom = int.from_bytes(bytes(m["rom"]), "little")
    out += ["ROM command: 0x55 'Match ROM'", "ROM: 0x%016x" % rom, "ROM: 0x%016x (family code is 0x33, DS2432 detected)" % rom] if m["rom"] else ["ROM command: 0xcc 'Skip ROM'"]
    x, k = m["send"] + back, m["send"][0]; hx = lambda d: "Data: " + ",".join("0x%02x" % b for b in d); ok = "CRC: " + ("ok" if crc16(x[:-2]) == x[-2:] else "error")
    up = {0: "Function command: %s (0x%02x)" % ({0xF0: "Read memory", 0x0F: "Write scratchpad", 0xAA: "Read scratchpad"}[k], k), 2: "Target address: 0x%04x" % (x[2] << 8 | x[1])}
    if k == 0xF0: up.update({i: "Data: 0x%02x" % x[i] for i in range(3, len(x))})
    if k == 0x0F: up.update({10: hx(x[3:11]), 12: ok})
    if k == 0xAA: up.update({3: "Data status (E/S): 0x%02x" % x[3], 11: hx(x[4:12]), 13: ok})
    for i, b in enumerate(x): out += ["Data: 0x%02x" % b] + ([up[i]] if i in up else [])
    return out
def lines_alone(m): return lines(m, True)
def rx(m): return sent(m)
def duration(m): return 2_500_000 + 85_000 * bits(m)
class Partner:
    """The device: presence after a good reset, takes in what the master sends, and then sends m["back"]."""
    def __init__(s, m): s.want, s.back = lsb(sent(m)), lsb(m["back"]); s.level, s.fall, s.reset, s.own, s.got, s.out, s.on = 1, -1e9, -1e9, -1, [], [], False
    def see(s, ns, w):
        x, was = w["owr"], s.level; s.level = x
        if x == was or ns < s.own: return []                            # its own edges
        if not x:                                                       # a slot, or a reset, begins
            if s.on and (ns - s.reset < 480_000 or ns - s.fall < 60_000): s.on = False
            s.fall = ns
            if s.on and s.out and not s.out.pop(0): s.own = ns + 30_100; return [(1000, {"owr": 0}), (30_000, {"owr": None})]
            return []
        low = ns - s.fall
        if low >= 479_990:
            s.on, s.got, s.out = low <= 960_010, [], []
            if not s.on: return []
            s.reset, s.own = ns, ns + 150_100; return [(30_000, {"owr": 0}), (150_000, {"owr": None})]
        if not s.on: return []
        if not (990 <= low <= 15_010 or 59_990 <= low <= 120_010): s.on = False; return []
        if len(s.got) < len(s.want):
            s.got.append(int(low < 20_000))
            if s.got == s.want: s.out = list(s.back)
        return []
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The master. The device's lows are never drawn here."""
    t = 100_000; out = [(t, {"owr": 0}), (t + 500_000, {"owr": None})]; t += 1_000_000
    for b in lsb(sent(m)) + [1] * 8 * len(m["back"]): out += [(t, {"owr": 0}), (t + (6000 if b else 62_000), {"owr": None})]; t += 70_000
    return out
