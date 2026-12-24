"""SD card, SD mode: one command on the CMD line and the card's response, with the clock at 400 kHz (the speed of the start-up
phase, allowed for every command).

Documents: SD Association, "Physical Layer Simplified Specification", chapters 4.5 (CRC7), 4.7 (commands), 4.9 (responses), 4.10 (status), 4.12 (timing), 6.6/6.7
(bus timing); a copy: https://www.cs.utexas.edu/~simon/378/resources/Part_1_Physical_Layer_Simplified_Specification_Ver_3.01_Final_100518.pdf

Wires:
    clk   clock, driven by the host, rests 0
    cmd   commands and responses, with a pull-up: driven by the host during a command, by the card during a response, otherwise let go (reads 1). Rests let go.
The four data lines of the bus are not used: sigrok's reader doesn't look at them, so only commands that move no data block are sent.

Clock edges. Whoever sends changes cmd after a FALLING edge of clk; whoever receives takes cmd at the RISING edge. The host's bits must be steady from 5 ns
before to 5 ns after the rising edge; the card's bits are there at most 50 ns after the falling edge. One bit per clock, everything most significant bit first.

Command, 48 bits:    0 (start), 1 (from the host), command number (6 bits), argument (32 bits), CRC7 (7 bits), 1 (end)
Response, 48 bits:   0 (start), 0 (from the card), 6 bits, 32 bits, CRC7 (7 bits), 1 (end)       (kinds R1, R1b, R6, R7)
Response R2, 136 bits: 0, 0, 111111, then 128 bits: 120 bits of card data, their CRC7, 1 (end)
CRC7: polynomial x^7 + x^3 + 1, starting from 0, over all bits before it, start bit included (in an R2 only over the 120 data bits).
As bytes, a command is thus 0x40 | number, four argument bytes, CRC7 << 1 | 1. Examples: CMD0 = 40 00 00 00 00 95; CMD8 with argument 1AA = 48 00 00 01 AA 87.

The order of things:
    1. clk runs; the host sends the 48 bits of the command and lets go of cmd at the falling edge after the end bit
    2. cmd is at 1 for 2 to 64 clocks (rising edges between the one with the end bit and the one with the response's start bit).
       After CMD2 it is exactly 5. The host does not know the number: it keeps clocking and finds the start bit itself.
    3. the card sends the response, 48 or 136 bits, and lets go at the falling edge after the end bit
    4. the host gives at least 8 more clocks. CMD0 has no response: there the 8 clocks come right after the command. Then clk may stop, at 0, or go on.
Timing: clk 1250 ns high and 1250 ns low. Allowed when talking: at least 1000 ns each, no longest time. (The standard says 400 kHz at most in the start-up phase.)

Message: m = {"cmd": the 6 bytes of the command, "resp": the 6 or 17 bytes of the response, start bit to end bit, or [] after CMD0,
"wait": clocks between the two when the card's partner answers}.
Commands: CMD0 (no response), 2, 9, 10 (R2), 3 (R6), 7, 12 (R1b; the busy signal it may have is on a data line and left out), 8 (R7), 13, 16, 32, 33, 55 (R1).

Talk: the chip is the host: clk always, cmd for the command. The card's partner is the SD card and answers m["resp"] after m["wait"] clocks.
Whether a response comes, and whether it has 48 or 136 bits, is known from the command number. m["wait"] must not be used by the chip's host.
Listen: the chip is the SD card: it takes in the command and answers m["resp"] after 2 to 64 clocks (5 suits every command). After CMD0 it stays silent.
The other side then always gives 64 clocks more than the response needs, and 8 at the end. The response's content is known to the chip's host before.
Bytes (rx): the 6 bytes of the command as sent, start bit to end bit. Example: 48 00 00 01 AA 87. The CRC is right in all messages.

sigrok prints every bit of command and response, then the fields and the command's name. It checks no CRC, but it prints both, so they are compared here.
Its oddities, harmless: it calls the response to CMD7 "R6", and the one to CMD55 "Non-existant (55)"."""
ID, WIRES, IDLE = "sdcard_sd", ["clk", "cmd"], {"clk": 0, "cmd": None}
STACK = "sdcard_sd:clk={clk}:cmd={cmd}"
SHOW = "sdcard_sd=bits:field-start:field-transmission:field-cmd:field-arg:field-crc:field-end:" + ":".join("cmd%d" % i for i in range(64))
LIMITS = [("clk", None, 1000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["cmd"]
NAMES = {0: ("GO_IDLE_STATE", "Reset all SD cards"), 2: ("ALL_SEND_CID", "Ask card for CID number"),
         3: ("SEND_RELATIVE_ADDR", "Ask card for new relative card address (RCA)"), 7: ("SELECT/DESELECT_CARD", "Select / deselect card"),
         8: ("SEND_IF_COND", "Send interface condition to card"), 9: ("SEND_CSD", "Send card-specific data (CSD)"),
         10: ("SEND_CID", "Send card identification data (CID)"), 12: ("STOP_TRANSMISSION", "CMD12"), 13: ("SEND_STATUS", "Send card status register"),
         16: ("SET_BLOCKLEN", "CMD16"), 32: ("ERASE_WR_BLK_START", "CMD32"), 33: ("ERASE_WR_BLK_END", "CMD33"),
         55: ("APP_CMD", "Next command is an application-specific command")}
def crc7(bs):
    c = 0
    for b in bs:
        for i in range(7, -1, -1): c = (c << 1 ^ (0x09 if (c >> 6 ^ b >> i) & 1 else 0)) & 0x7F
    return c
def seal(bs): return list(bs) + [crc7(bs) << 1 | 1]                                       # CRC7 and the end bit
def words(x): return [x >> 24 & 255, x >> 16 & 255, x >> 8 & 255, x & 255]
def message(rng):
    n = rng.choice(list(NAMES)); rca = rng.randrange(1, 65536); r = lambda k: rng.randrange(1 << k)
    arg = {0: 0, 2: 0, 3: 0, 12: 0, 8: 0x100 | r(8), 16: rng.choice([512, 512, 1 << r(3), 1 + r(9)])}.get(n, r(32) if n in (32, 33) else rca << 16)
    status = rng.randrange(9) << 9 | r(1) << 8 | (n == 55) << 5 | rng.choice([0, 0, 0, 1 << rng.randrange(19, 32)])       # state, ready, APP_CMD, an error
    if n == 0: resp = []
    elif n in (2, 10): resp = [0x3F] + seal(rng.randrange(256) for _ in range(15))         # the card's CID
    elif n == 9: resp = [0x3F] + seal([0x40, 0x0E, 0, 0x32, 0x5B, 0x59, 0, r(6), r(8), r(8), 0x7F, 0x80, 0x0A, 0x40, 0x40])       # CSD of an SDHC card
    elif n == 3: resp = seal([3] + words(rca << 16 | status & 0x1FFF))
    elif n == 8: resp = seal([8] + words(arg))
    else: resp = seal([n] + words(status))
    return dict(cmd=seal([0x40 | n] + words(arg)), resp=resp, wait=5 if n == 2 else rng.choice([2, rng.randint(2, 10), rng.randint(2, 64)]))
def bits(m): return 8 * (6 + len(m["resp"]))
def tobits(bs): return [b >> i & 1 for b in bs for i in range(7, -1, -1)]
def token(bs, name):
    n = bs[0] & 63
    return ["%d" % b for b in tobits(bs)] + ["Start bit", "Transmission: " + ("host" if bs[0] >> 6 else "card"), "Command: %s (%d)" % (name, n),
            "Argument: 0x%08x" % int.from_bytes(bytes(bs[1:5]), "big"), "CRC: 0x%x" % (bs[5] >> 1), "End bit"]
def lines_alone(m):                                       # no card
    n = m["cmd"][0] & 63; what = NAMES[n][1]
    return token(m["cmd"], NAMES[n][0]) + ["CMD%d (%s): %s" % (n, NAMES[n][0], what)]
def lines(m):
    n, r = m["cmd"][0] & 63, m["resp"]
    if not r: return lines_alone(m)
    if len(r) == 17: return lines_alone(m) + ["%d" % b for b in tobits(r)] + ["Start bit", "Transmission: card", "Reserved", "Argument", "End bit", "R2"]
    return lines_alone(m) + token(r, "Non-existant" if n == 55 else NAMES[n][0]) + ["Reply: " + {3: "R6", 7: "R6", 8: "R7"}.get(n, "R1")]
def rx(m): return list(m["cmd"])
def clocks(m): return 48 + (64 + 8 * len(m["resp"]) if m["resp"] else 0) + 8
def duration(m): return 10_000 + 2500 * clocks(m) + 30_000
class Partner:
    """The SD card. It counts rising edges from the command's start bit on; after bit 48 and m["wait"] more clocks it sends its bits, 40 ns after falling edges."""
    def __init__(s, m): s.out, s.wait, s.clk, s.n = tobits(m["resp"]), m["wait"], 0, 0
    def see(s, ns, w):
        act = []
        if w["clk"] and not s.clk and (s.n or not w["cmd"]): s.n += 1
        elif s.clk and not w["clk"]:
            i = s.n - 48 - s.wait
            if 0 <= i < len(s.out): act = [(40, {"cmd": s.out[i]})]
            elif i == len(s.out) and s.out: act = [(40, {"cmd": None})]
        s.clk = w["clk"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The host. It gives the longest wait's clocks in any case, and lets go of cmd after the command."""
    t, out = 10_000, []; q = tobits(m["cmd"])
    for i in range(clocks(m)):
        if i <= 48: out.append((t - 1250 + 20, {"cmd": q[i] if i < 48 else None}))
        out += [(t, {"clk": 1}), (t + 1250, {"clk": 0})]; t += 2500
    return out
