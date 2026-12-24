"""Texas Instruments CC1101 radio chip, SPI mode 0 at 4 MHz: one message is one ordinary transaction: a command strobe, a register written or read, several registers written or read in a burst, a status register, the
FIFO or the power table.

Document: CC1101 datasheet SWRS061, table 22 (times), section 10 (4-wire serial interface) (https://www.ti.com/lit/gpn/CC1101): SCLK up to 6.5 MHz in bursts, 9 MHz in single accesses. 4 MHz is an ordinary choice (general knowledge).

WIRES
    cs    CSn, active LOW, rests 1                     driven by the host
    clk   SCLK, rests 0                                driven by the host
    mosi  SI, rests 0                                  driven by the host
    miso  SO                                           driven by the CC1101 while cs is low; otherwise it lets go and the level doesn't matter
Every byte goes most significant bit first. Both sides take data on the RISING edge of clk and change it after the falling edge.

TRANSACTION  cs low, a header byte, 0 to 8 more bytes, cs high. The header: bit 7 = read, bit 6 = burst, bits 5..0 address.
    00 to 2E          write one configuration register: 1 data byte            40 + address   write several from this one on: here 2 to 8 data bytes
    80 + address      read one: 1 more byte (mosi 00)                          C0 + address   read several: here 2 to 8 more bytes (mosi 00)
    30 to 3D          command strobe, one byte alone (37 doesn't exist)        F0 to FD       read one status register: 1 more byte (mosi 00)
    7F, FF            write to the transmit FIFO, read from the receive FIFO, burst, 1 to 8 bytes      7E, FE   write, read the power table PATABLE, burst, 1 to 8 bytes
  Bursts of configuration registers never run past 2E.
ANSWER  miso always carries something. During the header byte it is the chip status byte: bit 7 = CHIP_RDYn, always 0 here (so miso goes low as soon as cs falls), bits 6..4 = state of the radio, bits 3..0 = number of bytes
  in the receive FIFO (header with bit 7 set) or free in the transmit FIFO (header with bit 7 clear), 15 standing for 15 or more. During the data bytes of a write the status byte is sent again with each byte; here it
  stays the same. During the further bytes of a read it is the register's or FIFO's content. All that is known to the CC1101 before the message starts, apart from which FIFO's number is asked for; the test tells it as m["back"].
  The first bit is out after cs falls, each next one after a falling edge of clk. In listening it is enough if miso is right from 10 ns before the rising edge to 10 ns after it.

TIMES  nominal: clk 125 ns high, 125 ns low. Allowed: high and low at least 50 ns each (for bursts at most 6.5 MHz), no longest time; mosi steady from 76 ns before (55 in single accesses) to 20 ns after the rising edge; cs low at least
  20 ns before the first rising edge, and at least 20 ns after the last falling edge. The chip is awake, so nobody has to wait for miso to go low; but a host must leave the Partner its 30 ns.
  In listening mosi changes with the falling edge, cs falls 500 ns before the first rising edge and rises 250 ns after the last falling edge.

m = {"send": all bytes on mosi, "back": all bytes on miso}, both of the same length, 1 to 9.
TALK    the chip is the host.
LISTEN  the chip is the CC1101's SPI side and answers with m["back"].
rx = all bytes that came on mosi, the 00s of a read included. Example: read registers 0D to 0F, which hold 10 A7 62, in state IDLE: send = CD 00 00 00, back = 00 10 A7 62, rx = CD 00 00 00.
READER  sigrok's spi decoder prints every byte of both wires in hex; its cc1101 decoder the status byte in words, the strobe's name, or register name and data, and warnings (unknown command, missing or excess bytes). For a single read (80
  to AE) it says "free in TX FIFO" about the number that the datasheet gives as that of the receive FIFO; only its text differs."""
ID, WIRES, IDLE = "cc1101", ["cs", "clk", "mosi", "miso"], {"cs": 1, "clk": 0, "mosi": 0}
STACK = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso},cc1101"
SHOW = "spi=mosi-data:miso-data:warnings,cc1101=strobe:single_read:single_write:burst_read:burst_write:status:warning"
LIMITS = [("clk", None, 50, None), ("cs", 0, 790, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 125
REGS = ("IOCFG2 IOCFG1 IOCFG0 FIFOTHR SYNC1 SYNC0 PKTLEN PKTCTRL1 PKTCTRL0 ADDR CHANNR FSCTRL1 FSCTRL0 FREQ2 FREQ1 FREQ0 MDMCFG4 MDMCFG3 MDMCFG2 MDMCFG1 MDMCFG0 DEVIATN MCSM2 MCSM1 MCSM0 FOCCFG BSCFG "
        "AGCCTRL2 AGCCTRL1 AGCCTRL0 WOREVT1 WOREVT0 WORCTRL FREND1 FREND0 FSCAL3 FSCAL2 FSCAL1 FSCAL0 RCCTRL1 RCCTRL0 FSTEST PTEST AGCTEST TEST2 TEST1 TEST0 - PARTNUM VERSION FREQEST LQI RSSI MARCSTATE WORTIME1 "
        "WORTIME0 PKTSTATUS VCO_VC_DAC TXBYTES RXBYTES RCCTRL1_STATUS RCCTRL0_STATUS PATABLE FIFO").replace("AGCCTRL", "AGCTRL").split()          # the last as sigrok spells them
STROBES = "SRES SFSTXON SXOFF SCAL SRX STX SIDLE - SWOR SPWD SFRX SFTX SWORRST SNOP".split()
STATES = "IDLE RX TX FSTXON CALIBRATE SETTLING RXFIFO_OVERFLOW TXFIFO_OVERFLOW".split()
def message(rng):
    r = rng.randrange; k = rng.random(); n = rng.randint(1, 8); some = lambda n: [r(256) for _ in range(n)]
    st = r(8) << 4 | rng.choice([0, 15, r(16)])
    if k < .20: return dict(send=[0x30 + rng.choice([x for x in range(14) if x != 7])], back=[st])
    if k < .32: return dict(send=[0xF0 + r(14), 0], back=[st] + some(1))
    if k < .46: h, n = r(0x2F), 1
    elif k < .60: h, n = 0x80 + r(0x2F), 1
    elif k < .72: n = max(n, 2); h = 0x40 + r(0x30 - n)
    elif k < .84: n = max(n, 2); h = 0xC0 + r(0x30 - n)
    else: h = rng.choice([0x7F, 0xFF, 0x7F, 0xFF, 0x7E, 0xFE])
    if h & 0x80: return dict(send=[h] + [0] * n, back=[st] + some(n))
    return dict(send=[h] + some(n), back=[st] * (n + 1))
def bits(m): return 8 * len(m["send"])
def rx(m): return m["send"]
def lines(m, back=None):
    a, b = m["send"], back or m["back"]; h, s, g = a[0], b[0], a[0] & 63; strobe = 0x30 <= g < 0x3E and not h & 64; status = 0x30 <= g < 0x3E and not strobe
    cmd = "Status read" if status else ["Write", "Burst write", "Read", "Burst read"][h >> 6]
    out = ["Strobe " + STROBES[g - 48]] if strobe else []
    out += ["Status = %02X; %sSTATE is %s, %d bytes %s" % (s, "CHIP_RDYn is high! " if s & 128 else "", STATES[s >> 4 & 7], s & 15, "available in RX FIFO" if cmd in ("Status read", "Burst read") and not strobe else "free in TX FIFO")]
    for x, y in zip(a, b): out += ["%02X" % y, "%02X" % x]
    return out + ([] if strobe else ["%s: %s (%02X) = %s" % (cmd, REGS[g], g, " ".join("%02X" % x for x in (b if h & 128 else a)[1:]))])
def lines_alone(m): return lines(m, [255] * len(m["back"]))                           # nobody drives miso: it floats up
def duration(m): return 5000 + 16 * HALF * len(m["send"]) + 25_000
class Partner:
    """The CC1101's SO pin: m["back"], most significant bit first, the first bit 10 ns after cs falls, each next one 10 ns after a falling edge of clk; lets go when cs rises."""
    def __init__(s, m): s.q, s.cs, s.clk = [b >> i & 1 for b in m["back"] for i in range(7, -1, -1)], 1, 0
    def see(s, ns, w):
        act = []
        if not s.cs and w["cs"]: act = [(10, {"miso": None})]
        elif s.cs and not w["cs"] or not w["cs"] and s.clk and not w["clk"]: act = [(10, {"miso": s.q.pop(0) if s.q else None})]
        s.cs, s.clk = w["cs"], w["clk"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, [(4500, {"cs": 0})]
    for b in m["send"]:
        for i in range(7, -1, -1): out += [(t - HALF, {"mosi": b >> i & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
    return out + [(t - HALF + 250, {"cs": 1, "mosi": 0})]
