"""HopeRF RFM12 / RFM12B radio module, SPI mode 0 at 2 MHz: one message is one 16-bit command: a setting written, a byte given to the transmitter, a byte fetched from the receive FIFO, or the status read.

Documents: "RF12 programming guide" (https://www.futurlec.com/Datasheet/RF12_code.pdf): the commands and their bits; RF12 datasheet, control interface (https://www.manualsdir.com/manuals/280779/rainbow-electronics-rf12.html?page=12): times.
General knowledge: SCK at most 2.5 MHz while the FIFO is read, the order of the status bits, what SDO shows outside the answers, the commands CC (PLL setting) and FE 00 (reset) of the RFM12B, the 2 MHz.

WIRES
    cs    nSEL, active LOW, rests 1             driven by the host
    clk   SCK, rests 0                          driven by the host
    mosi  SDI, rests 0                          driven by the host
    miso  SDO                                   driven by the module while cs is low; otherwise it lets go and the level doesn't matter
Everything goes most significant bit first. Both sides take data on the RISING edge of clk and change it after the falling edge.

ONE MESSAGE  cs low, two bytes (16 clocks), cs high. The command (hex; letters = bits, any value unless said otherwise):
    80 xx   configuration                      82 xx  power management           C6 xx  data rate
    90 to 97, xx  receiver control (bandwidth bits 7..5 are 1 to 6, threshold bits 2..0 are 0 to 5)     C2 xx  data filter (bits 5 and 3 are 1)      CA xx  FIFO and reset (bit 0..3 any, level 1 to F)
    C4 xx   automatic frequency control        98, 99 xx  transmitter control (bit 3 is 0)               CC xx  PLL setting (bits 7 and 4 are 0, bit 1 is 1)      B8 xx  byte to transmit
    E0 to FD, xx  wake-up timer                C8 xx  low duty cycle             C0 xx  low battery detector and clock output (bit 4 is 0)          FE 00  reset
    B0 00   read a byte from the receive FIFO  00 00  read the status
ANSWER  what the module holds, known before the message. Its first bit is out after cs falls, each next one after a falling edge of clk.
    B0 00: 80, then the FIFO's byte.        00 00: the status, 16 bits: FIFO or transmit register ready, power-on reset, FIFO overflow or underrun, wake-up timer, interrupt pin, low battery, FIFO empty, signal strength, data quality,
    clock locked, one toggling bit, 5 bits of frequency offset.        The others: 00 00, or 80 00 if FIFO or transmit register is ready (the first bit always says so; the rest is not defined in the documents, 0 here).
  There is no checksum.
TIMES  nominal: clk 250 ns high, 250 ns low. Allowed: high and low at least 200 ns each (25 ns for all but the FIFO), no longest time; mosi steady from 10 ns before to 10 ns after the rising edge; cs low at least 50 ns before the first rising
  edge (10 by the datasheet, but the Partner's first bit takes 20), and at least 10 ns after the last falling edge. In listening it is enough if miso is right from 10 ns before the rising edge to 10 ns after it.
  In listening mosi changes with the falling edge, cs falls 500 ns before the first rising edge and rises 250 ns after the last falling edge.

m = {"send": the two bytes on mosi, "back": the two bytes on miso}.
TALK    the chip is the host; class Partner is the module.
LISTEN  the chip is the module's SPI side and answers with m["back"], which its host gives it before the start.
rx = the two bytes that came on mosi. Example: status read, answer 40 00 (just powered on): rx = 00 00. Transmit AA: rx = B8 AA.
READER  sigrok's spi decoder prints every byte of both wires in hex; its rfm12 decoder the command and its settings in words, and for 00 00 and B0 00 the answer. Its row "interpretation" is left out: it only compares with the settings before.
  Two commands are never sent, because sigrok's decoder has a mistake in each and stops with an error: the frequency setting (A0 to AF) and the RFM12B's synchron pattern (CE). On the wire they are like the other settings."""
ID, WIRES, IDLE = "rfm12", ["cs", "clk", "mosi", "miso"], {"cs": 1, "clk": 0, "mosi": 0}
STACK = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso},rfm12"
SHOW = "spi=mosi-data:miso-data:warnings,rfm12=cmd:params:disabled:return:disabled_return"
LIMITS = [("clk", None, 200, None), ("cs", 0, 6400, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 250
def message(rng):
    r = rng.randrange; k = rng.random(); x = r(256); ready = [r(2) << 7, 0]
    if k < .20: return dict(send=[0, 0], back=[r(256), r(256)])
    if k < .40: return dict(send=[0xB0, 0], back=[0x80, x])
    if k < .55: return dict(send=[0xB8, x], back=ready)
    c = rng.choice([0x80, 0x82, 0xC6, 0x90, 0xC2, 0xCA, 0xC4, 0x98, 0xCC, 0xE0, 0xC8, 0xC0, 0xFE])
    if c == 0x90: c, x = c + r(8), rng.randint(1, 6) << 5 | r(4) << 3 | r(6)
    if c == 0xC2: x |= 0x28
    if c == 0xCA: x = rng.randint(1, 15) << 4 | r(16)
    if c == 0x98: c, x = c + r(2), x & 0xF7
    if c == 0xCC: x = x & 0x6F | 2
    if c == 0xE0: c += r(30)
    if c == 0xC0: x &= 0xEF
    if c == 0xFE: x = 0
    return dict(send=[c, x], back=ready)
def bits(m): return 16
def rx(m): return m["send"]
def words(c, x, b):
    """What the rfm12 decoder says about the command c x and the answer b."""
    pick = lambda v, s: s.split(",")[v]; on = lambda names: names.split(",")
    if c == 0x80: return ["Configuration command"] + on("Internal data register,FIFO mode") + ["Frequency: %sMHz" % pick(x >> 4 & 3, "315,433,868,915"), "Capacitance: %.1fpF" % (8.5 + (x & 15) / 2)]
    if c == 0x82: return ["Power management"] + on("Receiver chain,Baseband circuit,Transmission,Synthesizer,Crystal oscillator,Low battery detector,Wake-up timer,Clock output off switch")
    if c == 0xC6: return ["Data rate command", "%3.1fkbps" % (10000 / 29.0 / ((x & 127) + 1) / (8 if x > 127 else 1))]
    if c >> 3 == 0x12: return ["Receiver control command", "pin16 = " + pick(c >> 2 & 1, "VDI output,interrupt input"), "VDI: " + pick(c & 3, "Fast,Medium,Slow,Always on"), "Bandwidth: " + pick(x >> 5, ",400kHz,340kHz,270kHz,200kHz,134kHz,67kHz"),
        "LNA gain: %sdB" % pick(x >> 3 & 3, "0,-6,-14,-20"), "RSSI threshold: " + pick(x & 7, "-103,-97,-91,-85,-79,-73")]
    if c == 0xC2: return ["Data filter command", "Clock recovery: %s mode" % pick(x >> 6, "slow,fast,auto,auto"), "Data filter: " + pick(x >> 4 & 1, "digital,analog"), "DQD threshold: %d" % (x & 7)]
    if c == 0xCA: return ["FIFO and reset command", "FIFO trigger level: %d" % (x >> 4), "Synchron length: " + pick(x >> 3 & 1, "two bytes,one byte"), "FIFO fill: " + pick(x >> 1 & 3, "Never,After synchron pattern,Always,Always"), "Reset mode: " + pick(x & 1, "sensitive,non-sensitive")]
    if c == 0xC4: return ["AFC command", "Mode: " + pick(x >> 6, "Off,Once,During receiving,Always"), "Range: " + pick(x >> 4 & 3, "No limit,+/-0kHz,+/-0kHz,+/-0kHz")] + on("Strobe edge,High accuracy mode,Enable offset register,Enable offset calculation")
    if c >> 1 == 0x4C: return ["Transceiver control command", "FSK frequency delta: %dkHz" % (15 * (x >> 4)), "Relative power: %dB" % (x & 7)]
    if c == 0xCC: return ["PLL setting command", "Clock buffer rise and fall time"] + on("Delay in phase detector,Disable dithering") + ["Max bit rate: %s noise" % ["86.2kbps, low", "256kbps, high"][x & 1]]
    if c == 0xB8: return ["Transmitter register command", "Data: %d" % x]
    if c == 0xB0: return ["FIFO read command", "Data: %02X" % b[1]]
    if c == 0xFE: return ["Software reset command"]
    if c >> 5 == 7: return ["Wake-up timer command", "Time: %7.2f" % (1.03 * x * 2 ** (c & 31) + .5)]
    if c == 0xC8: return ["Low duty cycle command"]
    if c == 0xC0: return ["Low battery detector command", "Clock output: %sMHz" % pick(x >> 5, "1,1.25,1.66,2,2.5,3.33,5,10"), "Low battery voltage: %1.2fV" % (2.25 + (x & 15) * .1)]
    return ["Status read command"] + on("RGIT/FFIT,POR,RGUR/FFOV,WKUP,EXT,LBD,FFEM,RSSI/ATS,DQD,CRL,ATGL,AFC offset")
def lines(m, back=None): a, b = m["send"], back or m["back"]; return ["%02X" % b[0], "%02X" % a[0]] + words(*a, b) + ["%02X" % b[1], "%02X" % a[1]]
def lines_alone(m): return lines(m, [255, 255])                                       # nobody drives miso: it floats up
def duration(m): return 45_000
class Partner:
    """The module's SDO pin: m["back"], most significant bit first, the first bit 20 ns after cs falls, each next one 20 ns after a falling edge of clk; lets go when cs rises."""
    def __init__(s, m): s.q, s.cs, s.clk = [b >> i & 1 for b in m["back"] for i in range(7, -1, -1)], 1, 0
    def see(s, ns, w):
        act = []
        if not s.cs and w["cs"]: act = [(20, {"miso": None})]
        elif s.cs and not w["cs"] or not w["cs"] and s.clk and not w["clk"]: act = [(20, {"miso": s.q.pop(0) if s.q else None})]
        s.cs, s.clk = w["cs"], w["clk"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, [(4500, {"cs": 0})]
    for b in m["send"]:
        for i in range(7, -1, -1): out += [(t - HALF, {"mosi": b >> i & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
    return out + [(t - HALF + 250, {"cs": 1, "mosi": 0})]
