"""1-Wire, regular speed: one message is one whole transaction with one device on the bus: reset pulse, presence pulse, then a command and its data,
either 5 bytes written (Write Scratchpad) or 1 byte written and 8 read (Read ROM).

Documents: DS18B20 datasheet (https://www.analog.com/media/en/technical-documentation/data-sheets/DS18B20.pdf), the usual 1-Wire device: limits, slots,
commands, CRC. The nominal low of 6 us and the 70 us slot are those of Maxim's application note 126, from general knowledge.

WIRE  owr: open drain with a pull-up. Both sides only ever pull it low (0) or let go. Rest = let go = high.
TALK  the chip is the master; class Partner is the device.   LISTEN  the chip is the device; the card plays the master.

RESET     the master pulls low for 500 us (allowed 480 to 960), lets go, and leaves the wire alone for at least 480 us from there (nominal 500).
          At exactly 480 us the reader's sampling can find it just too short, so stay a little above.
PRESENCE  15 to 60 us after the master let go, the device pulls low for 60 to 240 us, then lets go.
SLOT      every bit is one slot, always begun by the MASTER's falling edge. A slot lasts 60 to 120 us; nominal here 70 us from falling edge to falling
          edge. Between two slots the wire is high for at least 1 us.
  write 1   master pulls low for 6 us (allowed 1 to 15), then lets go for the rest of the slot
  write 0   master pulls low for 62 us (allowed 60 to 120), then lets go; high for 8 us (at least 1)
  read      master pulls low for 6 us (allowed 1 to 15) and lets go. The device sends a 1 by leaving the wire alone. It sends a 0 by pulling low too, from soon
            after the falling edge (before the master lets go, so that the wire stays low without a gap) until at least 15 us and at
            most 60 us after the falling edge. The master looks at the wire just before 15 us after the falling edge.
  The device tells a written 1 from a 0 by looking at the wire 15 to 60 us after the falling edge (typically 30).
All bytes go LEAST significant bit first.

MESSAGE  two kinds:
  write  CC (Skip ROM), 4E (Write Scratchpad), TH, TL, configuration: 5 bytes, all from the master. TH and TL are any bytes, the configuration
         is 1F, 3F, 5F or 7F.
  read   33 (Read ROM) from the master, then 8 bytes from the device, its ROM code: family code 28, 6 bytes serial number, CRC.
         The device knows its ROM code by itself; it sends it only after the command 33 and stays quiet after CC.
CRC  8 bits over the first 7 ROM bytes, x^8 + x^5 + x^4 + 1, start 0, each byte least significant bit first: c = 0; for each bit b: f = (c ^ b) & 1; c >>= 1; if
  f: c ^= 0x8C.  Example (general knowledge, from Maxim's note 27): 02 1C B8 01 00 00 00 -> CRC A2.  There is no checksum in the write.
m = {"write": True or False, "data": bytes}: write: [TH, TL, configuration]; read: the 8 bytes of the ROM code, CRC included. In a read, when talking,
  the Partner has them; when listening, the chip gets them from its own host before the start.
rx = the bytes the MASTER sent, all a device takes in. Example: write 4B 46 7F -> CC 4E 4B 46 7F. A read -> 33.

TALKING  the whole message must be over 11 ms after the start (nominal: 3.8 ms for the write, 6.1 ms for the read). The Partner pulls its presence pulse 30 us after
  the reset ends, for 120 us, and only if the reset was 480 to 960 us. In a read it pulls each 0 from 1 us to 30 us after the falling edge. It takes a low of up to
  15 us as a 1, one of 60 to 120 us as a 0, and says nothing more after any other length, after a slot shorter than 60 us, or if a slot comes earlier than 480 us
  after the reset. (In a write there is nothing more to say anyway, so there only the reader and LIMITS check the slots.)
LISTENING  the master is played with the nominal times. It lets go after 6 us in a read slot, so the device must have pulled low before then.
READER  sigrok's own: prints Reset, Presence, each bit (a low under 15 us is a 1, longer is a 0) and warnings about broken limits. The recording gets ten samples to
  its shortest level, and below 1 million samples a second the reader adds a warning about the sample rate; so the 1s should be low
  for less than 10 us, as in the application note."""
ID, WIRES, IDLE = "onewire_link", ["owr"], {"owr": None}
STACK, SHOW = "onewire_link:owr={owr}", "onewire_link=bit:warnings:reset:presence:overdrive"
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
    if rng.random() < .5: return dict(write=True, data=[rng.randrange(256), rng.randrange(256), rng.choice([0x1F, 0x3F, 0x5F, 0x7F])])
    rom = [0x28] + [rng.randrange(256) for _ in range(6)]; return dict(write=False, data=rom + [crc8(rom)])
def sent(m): return [0xCC, 0x4E] + m["data"] if m["write"] else [0x33]              # what the master sends
def answer(m): return [] if m["write"] else m["data"]                               # what the device sends
def bits(m): return 8 * len(sent(m) + answer(m))
def lsb(data): return [x >> i & 1 for x in data for i in range(8)]
def lines(m): return ["Reset", "Presence: true"] + ["Bit: %d" % b for b in lsb(sent(m) + answer(m))]
def lines_alone(m): return ["Reset", "Presence: false"] + ["Bit: %d" % b for b in lsb(sent(m)) + [1] * 8 * len(answer(m))]
def rx(m): return sent(m)
def duration(m): return 11_000_000
class Partner:
    """The device: presence after a good reset, takes in the command, and after 33 sends its ROM code."""
    def __init__(s, m): s.rom = lsb(m["data"]) if not m["write"] else []; s.level, s.fall, s.reset, s.own, s.got, s.out, s.on = 1, -1e9, -1e9, -1, [], [], False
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
        if len(s.got) < 8:
            s.got.append(int(low < 20_000))
            if s.got == lsb([0x33]): s.out = list(s.rom)
        return []
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The master. The device's lows are never drawn here."""
    t = 100_000; out = [(t, {"owr": 0}), (t + 500_000, {"owr": None})]; t += 1_000_000
    for b in lsb(sent(m)) + [1] * 8 * len(answer(m)): out += [(t, {"owr": 0}), (t + (6000 if b else 62_000), {"owr": None})]; t += 70_000
    return out
