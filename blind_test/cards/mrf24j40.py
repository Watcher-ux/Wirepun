"""Microchip MRF24J40, a 2.4 GHz radio for IEEE 802.15.4 (ZigBee), SPI mode 0,0 at 8 MHz: one message is one read or write of a register, or a run of 2 to 4 of them in a row that fills or empties one of its frame buffers.

Document: MRF24J40 datasheet DS39776C, sections 2.13 and 2.14 (https://download.mikroe.com/documents/datasheets/mrf24j40-datasheet.pdf): mode, edges, both address forms, register map.
General knowledge (the web copy stops before its SPI timing table): SCK up to 10 MHz, and the setup and hold times below.

WIRES
    cs    chip select, active LOW, rests 1             driven by the host
    clk   SCK, rests 0                                 driven by the host
    mosi  the chip's SDI pin, rests 0                  driven by the host
    miso  the chip's SDO pin                           driven by the MRF24J40, only while it answers a read; otherwise it lets go and the level doesn't matter
Everything goes most significant bit first. Both sides take data on the RISING edge of clk and change it after the falling edge.

TRANSACTION  cs low, 2 or 3 bytes of 8 clocks, cs high. It moves one byte; there is no form for several.
    short address    0 aaaaaa w  dddddddd                    6-bit address 00 to 3F, w = 1 write, 0 read, then the data byte
    long address     1 aaaaaaaaaa w 0000  dddddddd           10-bit address 000 to 38F, w as above, four bits that don't matter (0 here), then the data byte
  Write: the data byte is on mosi. Read: it is on miso, and the host sends 00 meanwhile.
  Short addresses are control registers. Long: 000-07F transmit buffer, 080-0FF beacon buffer, 100-17F and 180-1FF buffers of the guaranteed time slots, 200-24C control registers, 280-2BF keys, 300-38F receive buffer.
  Reserved registers are never used here.
ONE MESSAGE  three times in four one transaction, else 2 to 4 of the same kind to addresses that follow each other in the transmit buffer (writes) or the receive buffer (reads): this is how a frame is loaded or fetched.
ANSWER  what the MRF24J40 has in the register or buffer, so it is known before the message starts: m["back"], one byte for each read transaction. Its first bit is out after the falling edge that ends the address (8 or 16 clocks), each
  next bit after the next falling edge. In listening it is enough if miso is right from 10 ns before the rising edge to 10 ns after it.

TIMES  nominal: clk 62.5 ns high, 62.5 ns low. Allowed: high and low at least 45 ns each, no longest time; mosi steady from 10 ns before to 10 ns after the rising edge; cs low at least 50 ns before the first rising edge and at least 50 ns
  after the last falling edge; cs high at least 50 ns between transactions.
  In listening mosi changes with the falling edge, cs falls 500 ns before the first rising edge, rises 250 ns after the last falling edge and stays high 500 ns between transactions.

m = {"send": [transaction, ...], "back": [...]}; a transaction is the list of all its mosi bytes, the 00 of a read included; back is empty for writes.
TALK    the chip is the host.
LISTEN  the chip is the MRF24J40's SPI side and answers with m["back"].
rx = all bytes that came on mosi, in order, the 00s of a read included, nothing between transactions.
    Examples: write 07 to PACON2 (short 18): 31 07. Read RSSI (long 210): C2 00 00.
READER  sigrok's spi decoder prints each mosi byte in hex; its mrf24j40 decoder prints for each transaction the register's name and the byte written (mosi) or read (miso), and in a read of TXSTAT also what it says about repeated sending. It
  would warn if cs rose in the middle."""
ID, WIRES, IDLE = "mrf24j40", ["cs", "clk", "mosi", "miso"], {"cs": 1, "clk": 0, "mosi": 0}
STACK, SHOW = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso},mrf24j40", "spi=mosi-data:warnings,mrf24j40"
LIMITS = [("clk", None, 45, None), ("cs", 0, 16 * 90, None), ("cs", 1, 50, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 62.5
SHORT = {i: n for i, n in enumerate(("RXMCR PANIDL PANIDH SADRL SADRH EADR0 EADR1 EADR2 EADR3 EADR4 EADR5 EADR6 EADR7 RXFLUSH - - ORDER TXMCR ACKTMOUT ESLOTG1 SYMTICKL SYMTICKH PACON0 PACON1 PACON2 - TXBCON0 TXNCON TXG1CON TXG2CON "
    "ESLOTG23 ESLOTG45 ESLOTG67 TXPEND WAKECON FRMOFFSET TXSTAT TXBCON1 GATECLK TXTIME HSYMTIMRL HSYMTIMRH SOFTRST - SECCON0 SECCON1 TXSTBL - RXSR INTSTAT INTCON GPIO TRISGPIO SLPACK RFCTL SECCR2 BBREG0 BBREG1 BBREG2 BBREG3 BBREG4 - "
    "BBREG6 CCAEDTH").split()) if n != "-"}
LONG = {0x200 + i: n for i, n in enumerate(("RFCON0 RFCON1 RFCON2 RFCON3 - RFCON5 RFCON6 RFCON7 RFCON8 SLPCAL0 SLPCAL1 SLPCAL2 - - - RFSTATE RSSI SLPCON0 " + "- " * 14 + "SLPCON1 - WAKETIMEL WAKETIMEH REMCNTL REMCNTH MAINCNT0 MAINCNT1 MAINCNT2 MAINCNT3 "
    + "- " * 5 + "TESTMODE " + " ".join("ASSOEADR%d" % i for i in range(8)) + " ASSOSADR0 ASSOSADR1 " + "- " * 6 + " ".join("UPNONCE%d" % i for i in range(13))).split()) if n != "-"}
READ_ONLY = (0x24, 0x30, 0x31, 0x20F, 0x210)                                        # TXSTAT RXSR INTSTAT RFSTATE RSSI
def name(a):
    if a in LONG: return LONG[a]
    return next(t for lo, t in ((0x300, "RX"), (0x280, "Security keys"), (0x180, "TX GTS2"), (0x100, "TX GTS1"), (0x80, "TX beacon"), (0, "TX")) if a >= lo) + ":%#x" % a
def message(rng):
    r = rng.randrange; k = rng.random(); n = 1
    short = lambda a, w: [a << 1 | w, r(256) if w else 0]
    long = lambda a, w: [128 | a >> 3, (a & 7) << 5 | w << 4, r(256) if w else 0]
    if k < .4: a = 0x24 if r(12) == 0 else rng.choice(sorted(SHORT)); send = [short(a, 0 if a in READ_ONLY else r(2))]
    elif k < .75:
        a = rng.choice(sorted(LONG)) if r(2) else rng.choice([r(0x80), r(0x80), 0x80 + r(0x180), 0x280 + r(0x40), 0x300 + r(0x90), 0x300 + r(0x90)]); send = [long(a, 0 if a in READ_ONLY or a >= 0x300 else r(2))]
    else: n = rng.randint(2, 4); w = r(2); a = r(0x80 - n) if w else 0x300 + r(0x90 - n); send = [long(a + i, w) for i in range(n)]
    return dict(send=send, back=[r(256) for t in send if not writes(t)])
def writes(t): return t[0] & 1 if t[0] < 128 else t[1] >> 4 & 1
def bits(m): return 8 * sum(map(len, m["send"]))
def rx(m): return [b for t in m["send"] for b in t]
def lines(m, back=None):
    out, q = [], list(m["back"] if back is None else back)
    for t in m["send"]:
        v = t[-1] if writes(t) else q.pop(0); say = ["%s: %#x" % (SHORT[t[0] >> 1] if t[0] < 128 else name((t[0] << 8 | t[1]) >> 5 & 0x3FF), v)]
        if t == [0x48, 0]: say += (["TX fail (>= 4 retries)"] if v & 1 else ["TX retries: %d" % (v >> 6)]) * (v > 63) + ["CCAFAIL (channel busy)"] * (v >> 5 & 1)
        out += ["%02X" % b for b in t[:-1]] + say + ["%02X" % t[-1]]
    return out
def lines_alone(m): return lines(m, [255] * len(m["back"]))                           # nobody drives miso: it floats up
def duration(m): return 5000 + 16 * HALF * sum(map(len, m["send"])) + 1500 * len(m["send"]) + 20_000
class Partner:
    """The MRF24J40's SDO pin: from the falling edge that ends the address of a read on, the next byte of m["back"], most significant bit first; lets go when cs rises."""
    def __init__(s, m): s.q, s.cs, s.clk, s.n, s.v = list(m["back"]), 1, 0, 0, 0
    def see(s, ns, w):
        act = []
        if s.cs and not w["cs"]: s.n = s.v = 0; s.out = []; s.size = 0
        elif not s.cs and w["cs"]: act = [(10, {"miso": None})]
        elif not w["cs"] and not s.clk and w["clk"]: s.v = s.v << 1 | w["mosi"]; s.n += 1
        elif not w["cs"] and s.clk and not w["clk"]:
            if s.n == 8: s.size = 16 if s.v >> 7 else 8
            if s.n == s.size and not (s.v >> 4 if s.size == 16 else s.v) & 1 and s.q: b = s.q.pop(0); s.out = [b >> i & 1 for i in range(7, -1, -1)]
            if s.size and s.n >= s.size and s.out: act = [(10, {"miso": s.out.pop(0)})]
        s.cs, s.clk = w["cs"], w["clk"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, []
    for x in m["send"]:
        out.append((t - 500, {"cs": 0}))
        for i in range(8 * len(x)): out += [(t - HALF, {"mosi": x[i // 8] >> 7 - i % 8 & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
        t -= HALF; out += [(t + 250, {"cs": 1, "mosi": 0})]; t += 250 + 500 + 500
    return out
