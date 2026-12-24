"""Microchip ENC28J60 Ethernet controller, SPI mode 0,0 at 8 MHz: one message is one ordinary driver step: a register access with the bank selected first, a read or write of its
buffer memory, or a reset.

Document: ENC28J60 datasheet, sections 3.1 (register map) and 4 (SPI) (https://ew.lens.unifi.it/datasheets/Ethernet_Controller_ENC28J60[21].pdf); SCK may go up to 20 MHz.
General knowledge: the figures of its SPI timing table (the web copies stop before it), and that 8 MHz is usual (errata of early revisions ask for at least 8 MHz).

WIRES
    cs    chip select, active LOW, rests 1             driven by the host
    clk   SCK, rests 0                                 driven by the host
    mosi  the chip's SI pin, rests 0                   driven by the host
    miso  the chip's SO pin                            driven by the ENC28J60, only while it answers a read; otherwise it lets go and the level doesn't matter
Every byte goes most significant bit first. Both sides take data on the RISING edge of clk and change it after the falling edge.

TRANSACTION  cs low, 1 to 9 bytes of 8 clocks, cs high. The first byte is opcode (upper 3 bits) and argument (lower 5 bits, a register address):
    RCR  000aaaaa  read a register. Addresses in the ETH group answer with the value in the 2nd byte. The MAC and MII registers (names with M) answer with a dummy byte in the 2nd
                   and the value in the 3rd byte.
    WCR  010aaaaa  write a register: 2nd byte = value (mosi)
    BFS  100aaaaa  set bits: 2nd byte = mask (mosi)       BFC  101aaaaa  clear bits: 2nd byte = mask (mosi).       Both only for ETH registers.
    RBM  00111010  read buffer memory: each further byte is answered with the next byte of the memory
    WBM  01111010  write buffer memory: each further byte on mosi is stored
    SRC  11111111  reset, one byte alone
  The registers lie in 4 banks of 32; the bank is in bits 1..0 of ECON1, address 1F, which is there in every bank. Bit 2 of ECON1 turns reception on.
  While the host reads, it sends 00 in the bytes that carry nothing (all after the opcode byte).
ONE MESSAGE  one of
    register:  first transaction WCR ECON1 with 0 or 4 plus the bank (bytes 5F 00..07); second transaction RCR, WCR, BFS or BFC of a register of that bank
    buffer:    one transaction, RBM or WBM with 1 to 8 bytes            reset:  one transaction, SRC
  Registers that are reserved are never used, read-only ones never written.
ANSWER  what the ENC28J60 has in the register or memory, so it is known before the message starts: m["back"], the bytes on miso from the 2nd byte of the last transaction on. For a MAC or
  MII register it is the dummy byte (always 00 here) and the value. Its first bit is out after the falling edge that ends the opcode byte, each next bit after the next falling edge.
  The real part needs up to 10 ns for that; in listening it is enough if miso is right from 10 ns before the rising edge to 10 ns after it.

TIMES  nominal: clk 62.5 ns high, 62.5 ns low. Allowed: high and low at least 25 ns each, no longest time; mosi steady from 10 ns before to 10 ns after the rising edge; cs low at least
  50 ns before the first rising edge; cs stays low at least 10 ns after the last falling edge, 210 ns if a MAC or MII register was accessed; cs high at least 50 ns between transactions.
  In listening mosi changes with the falling edge, cs falls 500 ns before the first rising edge, rises 250 ns after the last falling edge and stays high 500 ns between transactions.

m = {"send": [transaction, ...], "back": [...]}; a transaction is the list of all its mosi bytes, the 00s of a read included; back is empty if nothing is read.
TALK    the chip is the host.
LISTEN  the chip is the ENC28J60's SPI side and answers with m["back"].
rx = all bytes that came on mosi, in order, the 00s of a read included, nothing between transactions.
    Example: read MACON3 (bank 2, address 02), which holds 32: m = {"send": [[5F, 02], [02, 00, 00]], "back": [00, 32]}, rx = 5F 02 02 00 00.
READER  sigrok's spi decoder prints each mosi byte in hex; its enc28j60 decoder prints for each transaction, once cs is high, the command, the register's name, and the data written
  (mosi) or read (miso). It would warn of a wrong length for the register."""
ID, WIRES, IDLE = "enc28j60", ["cs", "clk", "mosi", "miso"], {"cs": 1, "clk": 0, "mosi": 0}
STACK = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso},enc28j60"
SHOW = "spi=mosi-data:warnings,enc28j60=rcr:rbm:wcr:wbm:bfs:bfc:src:data:reg-addr:warning"
LIMITS = [("clk", None, 25, None), ("cs", 0, 8 * 50, None), ("cs", 1, 50, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 62.5
BANKS = [dict(enumerate(b.split())) for b in (                                       # "-": reserved or not there
    "ERDPTL ERDPTH EWRPTL EWRPTH ETXSTL ETXSTH ETXNDL ETXNDH ERXSTL ERXSTH ERXNDL ERXNDH ERXRDPTL ERXRDPTH ERXWRPTL ERXWRPTH EDMASTL EDMASTH EDMANDL EDMANDH EDMADSTL EDMADSTH EDMACSL EDMACSH - - -",
    "EHT0 EHT1 EHT2 EHT3 EHT4 EHT5 EHT6 EHT7 EPMM0 EPMM1 EPMM2 EPMM3 EPMM4 EPMM5 EPMM6 EPMM7 EPMCSL EPMCSH - - EPMOL EPMOH - - ERXFCON EPKTCNT -",
    "MACON1 - MACON3 MACON4 MABBIPG - MAIPGL MAIPGH MACLCON1 MACLCON2 MAMXFLL MAMXFLH - - - - - - MICMD - MIREGADR - MIWRL MIWRH MIRDL MIRDH -",
    "MAADR5 MAADR6 MAADR3 MAADR4 MAADR1 MAADR2 EBSTSD EBSTCON EBSTCSL EBSTCSH MISTAT - - - - - - - EREVID - - ECOCON - EFLOCON EPAUSL EPAUSH -")]
for b in BANKS: b.update({27: "EIE", 28: "EIR", 29: "ESTAT", 30: "ECON2", 31: "ECON1"})
READ_ONLY = "ERXWRPTL ERXWRPTH EDMACSL EDMACSH EPKTCNT MIRDL MIRDH EBSTCSL EBSTCSH MISTAT EREVID".split()
def message(rng):
    r = rng.randrange; k = rng.random(); n = rng.randint(1, 8)
    if k < .05: return dict(send=[[0xFF]], back=[])
    if k < .22: return dict(send=[[0x3A] + [0] * n], back=[r(256) for _ in range(n)])
    if k < .40: return dict(send=[[0x7A] + [r(256) for _ in range(n)]], back=[])
    bank, op = r(4), rng.choice([0, 0, 2, 2, 4, 5])
    if op > 3 and bank == 2: bank = r(2)                                             # hardly an ETH register in bank 2
    regs = [a for a, x in BANKS[bank].items() if x != "-" and (op == 0 or x not in READ_ONLY) and (op < 4 or x[0] == "E")]
    a = rng.choice(regs); first = [0x5F, r(2) << 2 | bank]
    if op: return dict(send=[first, [op << 5 | a, r(256)]], back=[])
    back = [0] * (BANKS[bank][a][0] == "M") + [r(256)]; return dict(send=[first, [a] + [0] * len(back)], back=back)
def bits(m): return 8 * sum(map(len, m["send"]))
def rx(m): return [b for t in m["send"] for b in t]
def lines(m, back=None):
    out, bank = [], 0; back = m["back"] if back is None else back
    for t in m["send"]:
        op, a = t[0] >> 5, t[0] & 31; out += ["%02X" % b for b in t]; reg = "Reg " + BANKS[bank].get(a, "?")
        if t == [0x5F, t[-1]]: reg = "Reg Bank ? Addr 0x1F" if t is m["send"][0] else reg
        warn = ["Warning: Register bank not known yet."] if "?" in reg else []
        hx = ["Data 0x%02X" % b for b in (back if op in (0, 1) else t[1:])]
        if op == 7: out += ["System Reset Command"]
        elif op == 1: out += ["Read Buffer Memory: Length %d" % len(hx)] + hx
        elif op == 3: out += ["Write Buffer Memory: Length %d" % len(hx)] + hx
        elif op == 0: out += ["Read Control Register", reg] + ["Dummy Byte"] * (len(hx) - 1) + hx[-1:]
        elif op == 2: out += ["Write Control Register", reg] + warn + hx
        else: out += [{4: "Bit Field Set", 5: "Bit Field Clear"}[op], reg, "Data 0b{0:08b}".format(t[1])]
        if len(m["send"]) == 2: bank = m["send"][0][1] & 3
    return out
def lines_alone(m): return lines(m, [255] * len(m["back"]))                           # nobody drives miso: it floats up
def duration(m): return 5000 + 16 * HALF * sum(map(len, m["send"])) + 1500 * len(m["send"]) + 20_000
class Partner:
    """The ENC28J60's SO pin: from the falling edge that ends the opcode byte of the last transaction on, m["back"], most significant bit first; lets go when cs rises."""
    def __init__(s, m): s.q, s.wait, s.cs, s.clk, s.n = [b >> i & 1 for b in m["back"] for i in range(7, -1, -1)], len(m["send"]), 1, 0, 0
    def see(s, ns, w):
        act = []
        if s.cs and not w["cs"]: s.wait -= 1; s.n = 0
        elif not s.cs and w["cs"]: act = [(10, {"miso": None})]
        elif not w["cs"] and s.clk and not w["clk"]:
            s.n += 1
            if s.n >= 8 and not s.wait and s.q: act = [(10, {"miso": s.q.pop(0)})]
        s.cs, s.clk = w["cs"], w["clk"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, []
    for x in m["send"]:
        out.append((t - 500, {"cs": 0}))
        for i in range(8 * len(x)): out += [(t - HALF, {"mosi": x[i // 8] >> 7 - i % 8 & 1}), (t, {"clk": 1}), (t + HALF, {"clk": 0})]; t += 2 * HALF
        t -= HALF; out += [(t + 250, {"cs": 1, "mosi": 0})]; t += 250 + 500 + 500
    return out
