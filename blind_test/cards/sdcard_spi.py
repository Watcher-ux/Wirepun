"""SD card in SPI mode, SPI mode 0 at 4 MHz: one message is one command to an SDHC card that is up and running, with all that belongs to it: response, and for some a data block read or written.

Documents: SD Association, "Physical Layer Simplified Specification", chapter 7 (SPI mode) and 4.5 (CRC) (https://www.cs.utexas.edu/~simon/378/resources/Part_1_Physical_Layer_Simplified_Specification_Ver_3.01_Final_100518.pdf); "How to use MMC/SDC"
(https://elm-chan.org/docs/mmc/mmc_e.html): mode 0, up to 25 MHz once the card is running, waits, busy. General knowledge: the token FE, the bits of R1 and of the data response, 4 MHz as an ordinary speed.

WIRES
    cs    chip select, active LOW, rests 1         driven by the host
    clk   clock, rests 0                           driven by the host
    mosi  DI, FF whenever the host has nothing to say; rests 1       driven by the host
    miso  DO, driven by the card while cs is low, FF whenever it has nothing to say; otherwise let go, a pull-up makes it 1
Everything goes in bytes, most significant bit first, without gaps being needed. Both sides take data on the RISING edge of clk and change it after the falling edge.

ONE MESSAGE, cs low all the time (numbers hex, except the names CMD0, 9 .. 59 and counts):
  1. the host sends the command, 6 bytes: 40 + command number, four bytes of argument (high byte first), CRC7 * 2 + 1
  2. the host sends FF; the card stays at FF for 1 to 8 bytes (the standard also has 0, which the reader can't take), then answers R1, a byte whose bit 7 is 0. The host does NOT know how many bytes that takes: it goes on until R1 comes.
  3. by command number, the host sending FF except where said:
     CMD0 reset, CMD16 block length, CMD55 application command follows, CMD59 CRC on/off:  nothing more
     CMD13 status:                      1 more byte from the card (together called R2)
     CMD58 read OCR:                    4 more bytes from the card (R3)
     CMD9 CSD, CMD10 CID, CMD17 read block:   the card stays at FF for 1 to 8 bytes (again unknown to the host), then FE, then the data (16 bytes; 512 for CMD17), then their CRC16, 2 bytes
     CMD24 write block:                 the host sends one FF, then FE, 512 bytes of data, their CRC16. In the very next byte the card answers E5 ("accepted"), then 00 for 2 to 8 bytes (busy, unknown to the host), then FF
  4. cs goes high after the last byte: of R1, R2, R3, of the CRC16, or the FF that ends the busy time.
CRC7   over the 5 bytes before it, most significant bit first: x^7 + x^3 + 1, start 0. Example: CMD0 = 40 00 00 00 00 95.
CRC16  over the data, without the FE: x^16 + x^12 + x^5 + 1 (1021), start 0, most significant bit first, high byte first. Example: 512 bytes FF -> 7F A1.
R1     bit 0 idle (only after CMD0 here), 1 erase reset, 2 illegal command, 3 CRC error, 4 erase sequence, 5 address, 6 parameter; 00 = all well. CMD9, 10, 17, 24 always get 00 here.

TIMES  nominal: clk 125 ns high, 125 ns low. Allowed: high and low at least 20 ns each, no longest time (pauses between bytes are fine, the whole message should take less than 1.25 times its nominal time); mosi steady from 10 ns before to
  10 ns after the rising edge; cs low at least 50 ns before the first rising edge; it rises at least 10 ns after the last falling edge. The card's next bit is out 14 ns after the falling edge at the latest.
  In listening mosi changes with the falling edge, cs falls 500 ns before the first rising edge and rises 250 ns after the last falling edge. It is enough if miso is right from 10 ns before the rising edge to 10 ns after it.

m = {"cmd": the 6 bytes, "block": for CMD24 all that the host sends as its block, FE to CRC16 (515 bytes), else [], "mosi": every byte on mosi from cs low to cs high, "miso": every byte on miso, as many}: 8 to 534 bytes.
TALK    the chip is the host. Its host software may use only m["cmd"] and m["block"], and what the command number says about the course of things: how long the waits are shows only on the wire. class Partner is the card.
LISTEN  the chip is the card's SPI side. Its host gives it m["miso"], which holds the waits too, before the start or as it goes: a real card knows its registers and data beforehand, but works out from the command which it is.
rx = every byte that came on mosi, the FFs included. Example: CMD13, answer after 2 bytes: mosi = 4D 00 00 00 00 0D FF FF FF FF, miso = FF FF FF FF FF FF FF FF 00 00, rx = the ten bytes of mosi.
READER  sigrok's spi decoder prints every byte of both wires in hex; its sdcard_spi decoder the command, R1 bit by bit, start block, data, data response and busy in words. Its oddities: it checks no CRC; it says "Ask card.." 20 times after
  CMD9 and calls the wrong 16 bytes the CSD unless both waits are 1; for R1 bits 5 and 6 it looks at bit 4; what comes after R1 for CMD10, 13 and 58 it leaves out. The hex bytes show it all anyway."""
ID, WIRES, IDLE = "sdcard_spi", ["cs", "clk", "mosi", "miso"], {"cs": 1, "clk": 0, "mosi": 1}
STACK, SHOW = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso},sdcard_spi", "spi=mosi-data:miso-data:warnings,sdcard_spi"
LIMITS = [("clk", None, 20, None), ("cs", 0, 3000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 125
def crc(data, n, poly):
    c = 0
    for x in data:
        for i in range(7, -1, -1): f = c >> n - 1 ^ x >> i & 1; c = c << 1 & (1 << n) - 1 ^ (poly if f else 0)
    return c
def crc16(data): c = crc(data, 16, 0x1021); return [c >> 8, c & 255]
def message(rng):
    r = rng.randrange; some = lambda n: [r(256) for _ in range(n)]; F = [255]; wait = rng.randint(1, 8); wait2 = rng.randint(1, 8)
    n = rng.choice([0, 9, 10, 13, 13, 16, 17, 17, 24, 24, 55, 58, 58, 59]); arg = {16: [0, 0, 2, 0], 17: [0] + some(3), 24: [0] + some(3), 59: [0, 0, 0, r(2)]}.get(n, [0] * 4)
    c = [0x40 | n] + arg; c.append(crc(c, 7, 9) << 1 | 1); r1 = 1 if n == 0 else 0 if n in (9, 10, 17, 24) else rng.choice([0, 0, 0, 4, 8, 0x20, 0x40]); back, block = [], []
    if n == 13: back = [rng.choice([0, 0, r(256)])]
    if n == 58: back = [0xC0, 0xFF, 0x80, 0] if r(2) else some(4)
    if n in (9, 10): d = some(15); d.append(crc(d, 7, 9) << 1 | 1); back = F * wait2 + [0xFE] + d + crc16(d)
    if n == 17: d = some(512); back = F * wait2 + [0xFE] + d + crc16(d)
    if n == 24: d = some(512); block = [0xFE] + d + crc16(d); back = F * 516 + [0xE5] + [0] * rng.randint(2, 8) + F
    miso = F * (6 + wait) + [r1] + back; mosi = c + F * (wait + 1) + (F + block if block else []); return dict(cmd=c, block=block, mosi=mosi + F * (len(miso) - len(mosi)), miso=miso)
def rx(m): return m["mosi"]
def bits(m): return 8 * len(m["mosi"])
NAMES = {0: "GO_IDLE_STATE", 9: "SEND_CSD", 10: "SEND_CID", 13: "SEND_STATUS", 16: "SET_BLOCKLEN", 17: "READ_SINGLE_BLOCK", 24: "WRITE_BLOCK", 55: "APP_CMD", 58: "READ_OCR", 59: "CRC_ON_OFF"}
def lines(m, back=None):
    a, b = m["mosi"], back or m["miso"]; n, arg = a[0] & 63, int.from_bytes(bytes(a[1:5]), "big"); up = {}; put = lambda i, *t: up.setdefault(i, []).extend(t)      # up: what the sdcard_spi decoder says at which byte
    put(5, "Start bit: 0", "Transmitter bit: 1", "Command: CMD%d (%s)" % (n, NAMES[n]), "Argument: 0x%04x" % arg, "CRC7: 0x%x" % (a[5] >> 1), "End bit: 1")
    text = {0: "Reset the SD card", 9: "Ask card to send its card specific data (CSD)", 16: "Set the block length to %d bytes" % arg, 17: "Read a block from address 0x%04x" % arg, 24: "Write a block to address 0x%04x" % arg,
        55: "Next command is an application-specific command", 59: "Turn the SD card CRC option " + ("on" if arg & 1 else "off")}.get(n)
    if text is None: put(5, "CMD%d: %s" % (n, " ".join("%02x" % x for x in a[:6])))
    for i in range(6, 26 if n == 9 else 7):
        if text: put(i, "CMD%d (%s): %s" % (n, NAMES[n], text))
    if n == 9: put(25, "CSD: %s" % b[10:26])
    i = next((i for i in range(7, len(b)) if b[i] != 255), None)
    if n != 9 and i:
        v = b[i]; no = lambda k, s="not ": "" if v >> k & 1 else s
        put(i, "R1: 0x%02x" % v, "Card is %sin idle state" % no(0), "Erase sequence %scleared" % no(1), ("I" if v & 4 else "No i") + "llegal command detected", "CRC check of last command " + ("failed" if v & 8 else "was successful"),
            ("E" if v & 16 else "No e") + "rror in the sequence of erase commands", ("M" if v & 16 else "No m") + "isaligned address used in command", "Command argument %soutside allowed range" % no(4), "Bit 7 (always 0)")
        if n in (17, 24):
            s = b if n == 17 else a; j = s.index(0xFE, i + 1); put(j, "Start Block"); put(j + 512, "Block data: %s" % s[j + 1:j + 513])
            put(j + 514, "CRC") if n == 17 else (put(j + 515, "Don't care", "Always 0", "Data accepted", "Always 1", "Data Response"), put(len(b) - 1, "Card is busy"))
    return [t for i, (x, y) in enumerate(zip(a, b)) for t in up.get(i, []) + ["%02X" % y, "%02X" % x]]
def lines_alone(m): return lines(m, [255] * len(m["miso"]))                           # no card: miso stays at the pull-up's 1
def duration(m): return 30_000 + 1.25 * 16 * HALF * len(m["mosi"])
class Partner:
    """The card's DO pin: m["miso"], most significant bit first, the first bit 14 ns after cs falls, each next one 14 ns after a falling edge of clk; lets go when cs rises."""
    def __init__(s, m): s.q, s.cs, s.clk = [b >> i & 1 for b in m["miso"] for i in range(7, -1, -1)][::-1], 1, 0
    def see(s, ns, w):
        act = []
        if not s.cs and w["cs"]: act = [(14, {"miso": None})]
        elif s.cs and not w["cs"] or not w["cs"] and s.clk and not w["clk"]: act = [(14, {"miso": s.q.pop() if s.q else None})]
        s.cs, s.clk = w["cs"], w["clk"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, [(4500, {"cs": 0})]
    for b in m["mosi"]:
        for i in range(7, -1, -1): out += [(t - HALF, {"mosi": b >> i & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
    return out + [(t - HALF + 250, {"cs": 1, "mosi": 1})]
