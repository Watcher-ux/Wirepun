"""SPI NOR flash (the "25" series), Winbond W25Q80DV (1 MByte), SPI mode 0 at 8 MHz: one message is one ordinary driver step: a read, a status or ID read, or a write enable followed by a
page program, sector erase, chip erase or status write.

Document: W25Q80DV datasheet, sections 6 to 9 (https://dtsheet.com/doc/1361523/w25q80dv---winbond): commands, edges, timing; CLK up to 50 MHz for Read Data, 104 MHz otherwise.
General knowledge: 8 MHz as a usual microcontroller speed, and that DO is let go until the answer starts (the datasheet's drawings show it as high impedance there).

WIRES
    cs    /CS, active LOW, rests 1           driven by the host
    clk   CLK, rests 0                       driven by the host
    mosi  DI, rests 0                        driven by the host
    miso  DO, driven by the flash ONLY in the answer bytes; otherwise the flash lets go and a pull-up makes it 1. The reader prints all of miso, so those bytes must read FF
Every byte goes most significant bit first. Both sides take data on the RISING edge of clk and change it after the falling edge.

TRANSACTION  cs low, the bytes (8 clocks each, no gaps), cs high. "a a a" = 24-bit address, high byte first (000000 to 0FFFFF); "->" = answered by the flash, where the host sends 00.
    06                   write enable (WREN)
    01 s1 s2             write status registers 1 and 2                   02 a a a d1..dn   page program, n = 1 to 8, all inside one page of 256 bytes
    20 a a a             erase the sector of 4096 bytes at a a a          C7                erase the whole chip
    03 a a a -> d1..dn   read data, n = 1 to 8                            0B a a a 00 -> d1..dn   fast read: one dummy byte (00), then data, n = 1 to 8
    05 -> s              read status register 1                           35 -> s           read status register 2
    9F -> EF 40 14       read JEDEC ID                                    90 00 00 00 -> EF 13    read manufacturer and device ID        AB 00 00 00 -> 13   read device ID
ONE MESSAGE  one transaction for 03 0B 05 35 9F 90 AB; two for 01 02 20 C7: first 06 alone, then the command. (Waiting for the end of a write is a later message.)

m = {"send": [transaction, ...], "back": [...]}: a transaction is the list of all its mosi bytes, the 00s of a read included; back = the answer, always the last len(back) bytes of the
  last transaction; empty if nothing is read.
ANSWER  what the flash has in its memory or registers, known before the message starts. Its first bit is out after the falling edge that ends the byte before, each next bit after the next
  falling edge. The real part takes up to 6 ns; in listening it is enough if miso is right from 10 ns before the rising edge to 10 ns after it. When cs rises the flash lets go (7 ns; here
  any time within 200 ns will do).

TIMES  nominal: clk 62.5 ns high, 62.5 ns low. Allowed: high and low at least 6 ns by the datasheet, 20 ns here, no longest time; mosi steady from 10 ns before to 10 ns after the rising
  edge; cs low at least 10 ns before the first rising edge; cs stays low at least 10 ns after the last falling edge; cs high at least 50 ns between transactions.
  In listening mosi changes with the falling edge, cs falls 500 ns before the first rising edge, rises 250 ns after the last falling edge and stays high 500 ns between transactions.
TALK    the chip is the host; class Partner is the flash.
LISTEN  the chip is the flash's SPI side; its host gives it m["back"] before the start.
rx = all bytes that came on mosi, in order, the 00s of a read included, nothing between transactions.
    Examples: read 2 bytes at 012345: m = {"send": [[03, 01, 23, 45, 00, 00]], "back": [AA, 55]}, rx = 03 01 23 45 00 00. Program 7E at 000010: rx = 06 02 00 00 10 7E.
READER  sigrok's spi decoder prints every miso and mosi byte in hex; its spiflash decoder the command, address, data and IDs in words. Its text for the status registers has several lines, of which
  two are left here, and it words register 2 like register 1; it doesn't know 14 as a Winbond ID ("Unknown"). The hex bytes show it all anyway."""
ID, WIRES, IDLE = "spiflash", ["cs", "clk", "mosi", "miso"], {"cs": 1, "clk": 0, "mosi": 0}
STACK = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso},spiflash:chip=winbond_w25q80dv"
SHOW = "spi=miso-data:mosi-data:warnings,spiflash"
LIMITS = [("clk", None, 20, None), ("cs", 0, 8 * 40, None), ("cs", 1, 50, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 62.5
NAMES = {1: "Write status register (WRSR)", 2: "Page program (PP)", 3: "Read data (READ)", 5: "Read status register (RDSR)", 6: "Write enable (WREN)", 0x0B: "Fast read data (FAST/READ)",
    0x20: "Sector erase (SE)", 0x35: "Read status register 2 (RDSR2)", 0x90: "Read electronic manufacturer & device ID (REMS)", 0x9F: "Read identification (RDID)",
    0xAB: "Release from deep powerdown / Read electronic ID (RDP/RES)", 0xC7: "Chip erase (CE2)"}
def message(rng):
    r = rng.randrange; op = rng.choice([3, 3, 3, 0x0B, 0x0B, 5, 5, 0x35, 0x9F, 0x90, 0xAB, 1, 2, 2, 2, 0x20, 0x20, 0xC7]); n = rng.randint(1, 8); a = r(0x100000)
    data = [r(256) for _ in range(n)]
    if op == 2: a = a & 0xFFF00 | r(257 - n)
    if op in (3, 0x0B): a = min(a, 0x100000 - n)
    if op == 0x20: a &= 0xFF000
    a = [a >> 16, a >> 8 & 255, a & 255]
    if op in (1, 2, 0x20, 0xC7): return dict(send=[[6], [op] + {1: [r(256), r(256)], 2: a + data, 0x20: a, 0xC7: []}[op]], back=[])
    head, back = {3: (a, data), 0x0B: (a + [0], data), 5: ([], data[:1]), 0x35: ([], data[:1]), 0x9F: ([], [0xEF, 0x40, 0x14]), 0x90: ([0, 0, 0], [0xEF, 0x13]), 0xAB: ([0, 0, 0], [0x13])}[op]
    return dict(send=[[op] + head + [0] * len(back)], back=back)
def bits(m): return 8 * sum(map(len, m["send"]))
def rx(m): return [b for t in m["send"] for b in t]
def lines(m, back=None):
    out = []; back = m["back"] if back is None else back
    status = lambda b, name: ["%srite operation in progress." % ("W" if b & 1 else "No w"), "0x%x." % (b >> 2 & 15), name]
    for t in m["send"]:
        op, k = t[0], len(t) - len(back) if t is m["send"][-1] else len(t); so = [255] * k + (back if k < len(t) else []); cmd = "Command: " + NAMES[op]; name = NAMES[op]; end = []
        a = int.from_bytes(bytes(t[1:4]), "big")
        for i, (o, s) in enumerate(zip(t, so)):
            if i == 0: up = [cmd]
            elif op in (2, 3, 0x0B, 0x20) and i < 4:
                up = ["Address bits %d..%d: 0x%02x" % (31 - 8 * i, 24 - 8 * i, o)] + ["Address: 0x%06x" % a] * (i == 3) + ["Erase sector %d (0x%06x)" % (a, a)] * (i == 3 and op == 0x20)
            elif op == 0x0B and i == 4: up = ["Dummy byte: 0x00"]
            elif op in (2, 3, 0x0B): up = []
            elif op in (5, 0x35): up = status(s, "Status register" + " 2" * (op == 0x35)) + [cmd]
            elif op == 1: up = status(o, "Status register %d" % i) + [cmd] * (i == 2)
            elif op == 0x9F: up = [["Manufacturer ID: 0x%02x", "Memory type: 0x%02x", "Device ID: 0x%02x"][i - 1] % s] + [name + ": Device = Winbond Unknown"] * (i == 3)
            elif op == 0x90:
                up = ["Dummy byte: 0x00"] if i < 3 else ["Master wants manufacturer ID first"] if i == 3 else [["Manufacturer", "Device"][i - 4] + " ID: 0x%02x" % s]
                if i == 5: up += [name + ": Device = Winbond " + ("W25Q80DV" if s == 0x13 else "Unknown")]
            else: d = "W25Q80DV" if s == 0x13 else "Unknown"; up = ["Dummy byte: 00"] if i < 4 else ["Device ID: " + d, name + ": Device = Winbond " + d]
            out += up + ["%02X" % s, "%02X" % o]
        if op in (2, 3, 0x0B):
            d = t[4:] if op == 2 else so[k:]
            out += ["Data (%d bytes)" % len(d), "%s (addr 0x%06x, %d bytes): %s" % (name.split(" (")[0], a, len(d), " ".join("%02x" % b for b in d))]
    return out
def lines_alone(m): return lines(m, [255] * len(m["back"]))                           # nobody drives miso: it floats up
def duration(m): return 5000 + 16 * HALF * sum(map(len, m["send"])) + 1500 * len(m["send"]) + 20_000
class Partner:
    """The flash's DO pin: m["back"] in the last bytes of the last transaction, each bit 6 ns after a falling edge of clk; lets go when cs rises."""
    def __init__(s, m): s.q, s.wait, s.cs, s.clk, s.n = [b >> i & 1 for b in m["back"] for i in range(7, -1, -1)], len(m["send"]), 1, 0, 0; s.skip = 8 * (len(m["send"][-1]) - len(m["back"]))
    def see(s, ns, w):
        act = []
        if s.cs and not w["cs"]: s.wait -= 1; s.n = 0
        elif not s.cs and w["cs"]: act = [(7, {"miso": None})]
        elif not w["cs"] and s.clk and not w["clk"]:
            s.n += 1
            if s.n >= s.skip and not s.wait and s.q: act = [(6, {"miso": s.q.pop(0)})]
        s.cs, s.clk = w["cs"], w["clk"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, []
    for x in m["send"]:
        out.append((t - 500, {"cs": 0}))
        for i in range(8 * len(x)): out += [(t - HALF, {"mosi": x[i // 8] >> 7 - i % 8 & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
        t -= HALF; out += [(t + 250, {"cs": 1, "mosi": 0})]; t += 250 + 500 + 500
    return out
