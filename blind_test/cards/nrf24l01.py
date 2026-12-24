"""Nordic nRF24L01+ 2.4 GHz radio chip on its SPI port, mode 0 at 8 MHz: one message is one command of the host: a register read or write, a payload read or write, or a one-byte command.

Document: nRF24L01+ product specification 1.0, chapter 8 (commands, SPI timing) and 9 (register map) (https://cdn.sparkfun.com/assets/home_page_posts/2/6/7/3/nRF24L01P.pdf). SCK up to 10 MHz, 8 MHz with a
load of 10 pF. General knowledge: that the usual driver sends FF (NOP) while it reads.

WIRES
    csn   chip select, active LOW, rests 1     driven by the host
    sck   clock, rests 0                       driven by the host
    mosi  rests 0                              driven by the host
    miso  driven by the radio while csn is low, let go while csn is high
Every byte goes most significant bit first; numbers of several bytes (the 5-byte addresses) go least significant BYTE first. Both sides take data on the RISING edge of sck and change it after
the falling edge.

ONE MESSAGE  csn low, the command byte, 0 to 8 data bytes (no gaps), csn high:
    000aaaaa  R_REGISTER   read register aaaaa: 1 byte, 5 for the addresses 0A 0B 10. The host sends FF for each
    001aaaaa  W_REGISTER   write register aaaaa: 1 byte, or 5
    61  R_RX_PAYLOAD       read 1 to 8 bytes of received payload, host sends FF        (the part allows up to 32 bytes; 8 here in all payload commands)
    A0  W_TX_PAYLOAD       B0  W_TX_PAYLOAD_NOACK      A8+p  W_ACK_PAYLOAD for pipe p = 0..5: write 1 to 8 bytes of payload
    60  R_RX_PL_WID        read 1 byte, the width of the payload received (1..32), host sends FF
    E1  FLUSH_TX    E2  FLUSH_RX    E3  REUSE_TX_PL    FF  NOP: one byte alone
  Registers written only where they can be, reserved bits 0.
ANSWER  EVERY command is answered: during the command byte the radio sends its STATUS register on miso, and in a read the data after it. Both are what it has in its registers and FIFO, known before the
  message starts. The first bit of STATUS is out after csn falls (the real part takes up to 42 ns), each next bit after a falling edge of sck (up to 58 ns). In a write, miso after the STATUS byte doesn't
  matter. In listening it is enough if miso is right from 4 ns before the rising edge to 10 ns after it, and let go within 200 ns after csn rises.

TIMES  nominal: sck 62.5 ns high, 62.5 ns low. Allowed: high and low at least 40 ns each, no longest time; mosi steady from 10 ns before to 10 ns after the rising edge; csn low at least 50 ns
  before the first rising edge; csn stays low at least 10 ns after the last falling edge; csn high at least 50 ns.
  In talking the radio's first STATUS bit comes 40 ns after csn falls, each other bit 40 ns after sck falls; so sck must stay low for clearly more than that.
  In listening mosi changes with the falling edge, csn falls 500 ns before the first rising edge and rises 250 ns after the last falling edge.

m = {"send": [all mosi bytes, the FFs of a read included], "back": [STATUS, then the bytes read]}.
TALK    the chip is the host; class Partner is the radio.
LISTEN  the chip is the radio's SPI side; its host gives it m["back"] before the start.
rx = all bytes that came on mosi, in order. Example: read TX_ADDR (10) that holds E7E7E7E7C2: m = {"send": [10, FF, FF, FF, FF, FF], "back": [0E, C2, E7, E7, E7, E7]}, rx = 10 FF FF FF FF FF.
READER  sigrok's spi decoder prints each mosi byte in hex; its nrf24l01 decoder the command, STATUS, and what was read or written: registers in hex, most significant byte first; payload as text, with \\xNN
  for bytes that can't be printed. It would warn of unknown commands and of missing or extra bytes."""
ID, WIRES, IDLE = "nrf24l01", ["csn", "sck", "mosi", "miso"], {"csn": 1, "sck": 0, "mosi": 0}
STACK = "spi:cs={csn}:clk={sck}:mosi={mosi}:miso={miso},nrf24l01"
SHOW = "spi=mosi-data:warnings,nrf24l01=cmd:tx-data:register:rx-data:warning"
LIMITS = [("sck", None, 40, None), ("csn", 0, 8 * 80, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 62.5
REGS = dict(enumerate("CONFIG EN_AA EN_RXADDR SETUP_AW SETUP_RETR RF_CH RF_SETUP STATUS OBSERVE_TX RPD RX_ADDR_P0 RX_ADDR_P1 RX_ADDR_P2 RX_ADDR_P3 RX_ADDR_P4 RX_ADDR_P5 TX_ADDR "
    "RX_PW_P0 RX_PW_P1 RX_PW_P2 RX_PW_P3 RX_PW_P4 RX_PW_P5 FIFO_STATUS".split())); REGS.update({0x1C: "DYNPD", 0x1D: "FEATURE"})
MASK = {0: 0x7F, 1: 0x3F, 2: 0x3F, 3: 3, 5: 0x7F, 6: 0xBE, 7: 0x70, 9: 1, 0x17: 0x73, 0x1C: 0x3F, 0x1D: 7, **{a: 0x1F for a in range(0x11, 0x17)}}     # the bits that aren't reserved
CMDS = {0x61: "R_RX_PAYLOAD", 0x60: "R_RX_PL_WID", 0xA0: "W_TX_PAYLOAD", 0xB0: "W_TX_PAYLOAD_NOACK", 0xE1: "FLUSH_TX", 0xE2: "FLUSH_RX", 0xE3: "REUSE_TX_PL", 0xFF: "NOP"}
def message(rng):
    r = rng.randrange; k = rng.random(); n = rng.randint(1, 8); data = [r(256) for _ in range(n)]
    status = r(8) << 4 | rng.choice([0, 1, 2, 3, 4, 5, 7, 7, 7]) << 1 | r(2)
    if k < .12: return dict(send=[rng.choice([0xE1, 0xE2, 0xE3, 0xFF])], back=[status])
    if k < .30: return dict(send=[rng.choice([0xA0, 0xA0, 0xB0, 0xA8 + r(6)])] + data, back=[status])
    if k < .42: return dict(send=[0x61] + [255] * n, back=[status] + data)
    if k < .47: return dict(send=[0x60, 255], back=[status, r(1, 33)])
    write = k < .75; a = rng.choice([x for x in REGS if not (write and x in (8, 9, 0x17))])
    v = [r(256) & MASK.get(a, 255) for _ in range(5 if a in (0x0A, 0x0B, 0x10) else 1)]
    if a == 7 and not write: v = [status]
    return dict(send=[0x20 | a] + v, back=[status]) if write else dict(send=[a] + [255] * len(v), back=[status] + v)
def bits(m): return 8 * len(m["send"])
def rx(m): return m["send"]
def lines(m, back=None):
    s, d = (m["back"] if back is None else back)[0], (m["back"] if back is None else back)[1:]; c, w = m["send"][0], m["send"][1:]
    hx = lambda x: "".join("%02X" % b for b in reversed(x)); text = lambda x: "".join(chr(b) if chr(b).isprintable() else "\\x%02X" % b for b in x)
    if c < 0x20: first, last = ['Cmd R_REGISTER "%s"' % REGS[c]], ['Reg %s = "%s"' % (REGS[c], hx(d))]
    elif c < 0x40: first, last = [], ['Cmd W_REGISTER: %s = "%s"' % (REGS[c & 31], hx(w))]
    elif c & 0xF8 == 0xA8: first, last = ["Cmd W_ACK_PAYLOAD"], ['ACK payload for pipe %d = "%s"' % (c & 7, text(w))]
    else: first, last = ["Cmd " + CMDS[c]], {0x61: ['RX payload = "%s"' % text(d)], 0x60: ["Payload width = %d" % (d or [0])[0]], 0xA0: ['TX payload = "%s"' % text(w)], 0xB0: ['TX payload = "%s"' % text(w)]}.get(c, [])
    return first + ['Reg STATUS = "%02X"' % s] + ["%02X" % b for b in m["send"]] + last
def lines_alone(m): return lines(m, [255] * len(m["back"]))                           # nobody drives miso: it floats up
def duration(m): return 5000 + 16 * HALF * len(m["send"]) + 1500 + 20_000
class Partner:
    """The radio's MISO pin: m["back"], first bit 40 ns after csn falls, each next one 40 ns after sck falls; lets go 40 ns after csn rises."""
    def __init__(s, m): s.q, s.csn, s.sck = [b >> i & 1 for b in m["back"] for i in range(7, -1, -1)], 1, 0
    def see(s, ns, w):
        act = []
        if s.csn and not w["csn"]: act = [(40, {"miso": s.q.pop(0) if s.q else 0})]
        elif not s.csn and w["csn"]: act = [(40, {"miso": None})]
        elif not w["csn"] and s.sck and not w["sck"]: act = [(40, {"miso": s.q.pop(0) if s.q else 0})]
        s.csn, s.sck = w["csn"], w["sck"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, x = 5000, m["send"]; out = [(t - 500, {"csn": 0})]
    for i in range(8 * len(x)): out += [(t - HALF, {"mosi": x[i // 8] >> 7 - i % 8 & 1}), (t, {"sck": 1}), (t + HALF, {"sck": 0})]; t += 2 * HALF
    return out + [(t - HALF + 250, {"csn": 1, "mosi": 0})]
