"""Analog Devices ADE7758 3-phase energy meter chip on its SPI port, mode 1 at 4 MHz: one message is one register read or write of 8, 16 or 24 bits.

Document: ADE7758 datasheet, table 2 (timing), pin descriptions, register list (https://www.mikrocontroller.net/attachment/520854/ADE7758.pdf). SCLK up to 10 MHz.
General knowledge (that part of the web copy couldn't be read): how short registers fill whole bytes, that the pause after the command is needed only in reads, 4 MHz as a usual speed.

WIRES
    cs    chip select, active LOW, rests 1      driven by the host
    sclk  clock, rests 0                        driven by the host
    din   data to the meter, rests 0            driven by the host
    dout  data from the meter, which drives it only during the data bytes of a read; otherwise let go, level doesn't matter
Every byte goes most significant bit first. Data changes after the RISING edge of sclk and is taken by the other side at the FALLING edge, in both directions.

ONE MESSAGE  cs low, the command byte (bit 7: 1 = write, 0 = read; bits 6..0 the register), a pause, then the register's 1, 2 or 3 bytes, most significant byte first, cs high.
    write   the data bytes come from the host on din
    read    the data bytes come from the meter on dout, the host sends 00 meanwhile
  Registers of 12 bits take 2 bytes, those of 7 bits one: right-aligned, the upper bits filled with the sign bit in signed registers (gains, offsets, phase calibration), with 0 in the others.
  REGS below: number, name, bits, signed or unsigned, writable or not.
ANSWER  the register's value, known to the meter before the message starts. Its first bit is out after the FIRST rising edge of sclk after the pause, each next bit after the next rising edge.
  In listening it is enough if dout is right from 40 ns before the falling edge to 5 ns after it, and let go within 200 ns after cs rises.

TIMES  nominal: sclk 125 ns high, 125 ns low; 1.5 us from the last falling edge of the command to the next rising edge (reads and writes alike); no gaps between the data bytes.
  Allowed: sclk high and low at least 50 ns each, no longest time; the pause at least 1.1 us in a read (t9), 50 ns in a write; the ends of two bytes at least 900 ns apart (t6);
  din steady from 10 ns before to 10 ns after the falling edge; cs low at least 50 ns before the first rising edge and at least 100 ns after the last falling edge.
  In talking the meter's bits come 40 ns after the rising edge; after a pause shorter than 1.1 us it doesn't answer.
  In listening din changes with the rising edge, cs falls 500 ns before the first rising edge and rises 250 ns after the last falling edge.

m = {"write": True/False, "reg": number, "data": [1 to 3 bytes]}; in a read, data is what the meter answers.
TALK    the chip is the host; class Partner is the meter.
LISTEN  the chip is the meter's SPI side; in a read its host gives it m["data"] before the start.
rx = all bytes that came on din, in order, the 00s of a read included. Examples: read AIRMS (0A), which holds 012345: rx = 0A 00 00 00. Write -2 to AWG (2A): data = FF FE, rx = AA FF FE.
READER  sigrok's spi decoder prints each din byte in hex; its ade77xx decoder the register's name and value (from dout in a read, din in a write), and warns of a wrong length."""
ID, WIRES, IDLE = "ade77xx", ["cs", "sclk", "din", "dout"], {"cs": 1, "sclk": 0, "din": 0}
STACK = "spi:cs={cs}:clk={sclk}:mosi={din}:miso={dout}:cpol=0:cpha=1,ade77xx"
SHOW = "spi=mosi-data:warnings,ade77xx=read:write:warning"
LIMITS = [("sclk", None, 50, None), ("cs", 0, 1800, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["dout"]
HALF = 125
REGS = {}
for first, sort, names in (                                                          # sort: bits, S signed or U unsigned, R read only or W also writable
    (1, "16SR", "AWATTHR BWATTHR CWATTHR AVARHR BVARHR CVARHR AVAHR BVAHR CVAHR"), (0x0A, "24SR", "AIRMS BIRMS CIRMS AVRMS BVRMS CVRMS"), (0x10, "12UR", "FREQ"), (0x11, "8SR", "TEMP"), (0x12, "24SR", "WFORM"),
    (0x13, "8UW", "OPMODE MMODE WAVMODE COMPMODE LCYCMODE"), (0x18, "24UW", "Mask"), (0x19, "24UR", "Status RSTATUS"), (0x1B, "16UW", "ZXTOUT LINECYC"),
    (0x1D, "8UW", "SAGCYC SAGLVL VPINTLVL IPINTLVL"), (0x21, "8UR", "VPEAK IPEAK"), (0x23, "8UW", "Gain"), (0x24, "12SW", "AVRMSGAIN BVRMSGAIN CVRMSGAIN"),
    (0x2A, "12SW", "AWG BWG CWG AVARG BVARG CVARG AVAG BVAG CVAG AVRMSOS BVRMSOS CVRMSOS AIRMSOS BIRMSOS CIRMSOS AWATTOS BWATTOS CWATTOS AVAROS BVAROS CVAROS"),
    (0x3F, "7SW", "APHCAL BPHCAL CPHCAL"), (0x42, "8UW", "WDIV VARDIV VADIV"), (0x45, "16UW", "APCFNUM"), (0x46, "12UW", "APCFDEN"), (0x47, "16UW", "VARCFNUM"), (0x48, "12UW", "VARCFDEN"),
    (0x7E, "8UR", "CHKSUM Version")):
    for i, x in enumerate(names.split()): REGS[first + i] = (x, int(sort[:-2]), sort[-2] == "S", sort[-1] == "W")
def message(rng):
    write = rng.random() < .5; a = rng.choice([a for a, x in REGS.items() if x[3] or not write]); _, n, signed, _ = REGS[a]
    v = rng.randrange(1 << n); size = (n + 7) // 8
    if signed and v >> n - 1: v += (1 << 8 * size) - (1 << n)
    return dict(write=write, reg=a, data=list(v.to_bytes(size, "big")))
def send(m): return [m["write"] << 7 | m["reg"]] + (m["data"] if m["write"] else [0] * len(m["data"]))
def bits(m): return 8 * len(send(m))
def rx(m): return send(m)
def lines(m, data=None):
    x = ["%02X" % b for b in send(m)]; return x[:-1] + ["%s: %#x" % (REGS[m["reg"]][0], int.from_bytes(bytes(data or m["data"]), "big"))] + x[-1:]
def lines_alone(m): return lines(m, None if m["write"] else [255] * len(m["data"]))   # nobody drives dout: it floats up
def duration(m): return 5000 + 16 * HALF * 4 + 3000 + 20_000
class Partner:
    """The meter's DOUT pin: the data of a read, each bit 40 ns after a rising edge of sclk; lets go 50 ns after the last falling edge."""
    def __init__(s, m): s.m, s.cs, s.sclk, s.n, s.fell = m, 1, 0, 0, 0; s.q = [] if m["write"] else [b >> i & 1 for b in m["data"] for i in range(7, -1, -1)]; s.all = len(s.q)
    def see(s, ns, w):
        act = []
        if w["cs"]: act = [(50, {"dout": None})] if not s.cs else []; s.n = 0
        elif s.sclk and not w["sclk"]:
            s.n += 1; s.fell = ns
            if s.all and s.n == 8 + s.all: act = [(50, {"dout": None})]
        elif not s.sclk and w["sclk"] and s.n >= 8 and s.q:
            if s.n == 8 and ns - s.fell < 1090: s.q = []
            else: act = [(40, {"dout": s.q.pop(0)})]
        s.cs, s.sclk = w["cs"], w["sclk"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t = 5000; out = [(t - 500, {"cs": 0})]; x = send(m)
    for i in range(8 * len(x)):
        if i == 8: t += 1500 - HALF
        out += [(t, {"sclk": 1, "din": x[i // 8] >> 7 - i % 8 & 1}), (t + HALF, {"sclk": 0})]; t += 2 * HALF
    return out + [(t - HALF + 250, {"cs": 1, "din": 0})]
