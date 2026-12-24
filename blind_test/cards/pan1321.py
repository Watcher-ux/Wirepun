"""Panasonic PAN1321 Bluetooth module (eUniStone, serial port profile): one message is one AT command from the host and the module's answer, UART 115200 baud 8N1.

Documents: the module's AT command manual wasn't to be found on the web; the commands, their parameters and the answers are those described in sigrok's pan1321 decoder. General knowledge: 115200 baud 8N1, the time that the
module takes to answer, and that numbers have no leading zeros where the decoder doesn't say so.

WIRES  both rest at 1; the names are seen from the HOST, as in the decoder
    tx    host to module           rx    module to host
BYTES  start bit 0, 8 data bits least significant first, stop bit 1; 8.68 us a bit. Allowed: each level at least 0.97 bits; the two ends' clocks may differ by 2 %. Bytes may follow each other at once; pauses between them are
  allowed (keep them under 1 ms).
COMMAND on tx: ASCII text, then the two bytes 0D 0A. One of
    AT+JAAC=a                 accept connections by itself: a = 0 or 1
    AT+JPRO=p                 production mode: p = 0 or 1
    AT+JRES                   software reset
    AT+JSDA=l,d               send data over the air: l = number of characters of d, 1 to 8 here; d = these characters, 20..7E without the comma (sigrok's reader stops with an error at a comma in the data)
    AT+JSEC=s,1,t,04,pin      security mode s = 1 or 3; then always 1; t = 1 variable or 2 fixed PIN; PIN length in two digits, 04 here because the reader shows the last four characters; the PIN, 4 digits
    AT+JSLN=nn,name           the module's name: its length in two digits, 01 to 08 here (up to 18 is allowed), and the name: letters, digits, space, -
  There is no checksum.
ANSWER on rx, once the command's 0D 0A is complete: OK 0D 0A; after AT+JRES the module starts anew and says ROK 0D 0A. It starts between 0.5 bit times and 1 ms after the command's last stop bit; nominal 300 us. (A real reset takes
  longer; that is shortened here.) The module has to know where the command ends.

m = {"cmd": all bytes of the command with 0D 0A, "reply": all bytes of the answer with 0D 0A}: 9 to 24 and 4 or 5 bytes.
TALK    the chip is the host: it sends the command. The answer follows; the host has nothing to do with it but let it pass.
LISTEN  the chip is the module: it hands over the command and sends m["reply"]. Which of the two answers it will be is told to it beforehand by its host, though in a real module it follows from the command.
rx = all bytes of the command, 0D 0A included, as they came. The answer is not among them.
    Example: switch auto-accept on: 41 54 2B 4A 41 41 43 3D 31 0D 0A, answer 4F 4B 0D 0A. rx = 41 54 2B 4A 41 41 43 3D 31 0D 0A.
READER  sigrok's uart decoder prints every byte in hex on both wires and framing warnings; its pan1321 decoder says in words what was sent and answered, and warns of wrong parameters and lengths."""
ID, WIRES, IDLE = "pan1321", ["tx", "rx"], {"tx": 1}
STACK = "uart:rx={rx}:tx={tx}:baudrate=115200,pan1321"
SHOW = "uart=rx-data:tx-data:rx-warnings:tx-warnings,pan1321=text-verbose:warnings"
BIT = 1e9 / 115200
LIMITS = [("rx", None, BIT * .97, None), ("tx", None, BIT * .97, None)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["rx"]
def message(rng):
    k = rng.random(); c = rng.choice; n = rng.randint(1, 8); some = lambda chars, n: "".join(c(chars) for _ in range(n)); digits = "0123456789"
    if k < .12: s = "AT+JAAC=" + c("01")
    elif k < .20: s = "AT+JPRO=" + c("01")
    elif k < .28: s = "AT+JRES"
    elif k < .65: s = "AT+JSDA=%d,%s" % (n, some([chr(x) for x in range(0x20, 0x7F) if x != 0x2C], n))
    elif k < .80: s = "AT+JSEC=%s,1,%s,04,%s" % (c("13"), c("12"), some(digits, 4))
    else: s = "AT+JSLN=%02d,%s" % (n, some("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz -" + digits, n))
    return dict(cmd=list(s.encode() + b"\r\n"), reply=list(b"ROK\r\n" if s == "AT+JRES" else b"OK\r\n"))
def bits(m): return 8 * len(m["cmd"] + m["reply"])
def rx(m): return m["cmd"]
def lines_alone(m):
    s = bytes(m["cmd"][:-2]).decode(); k, p = s[3:7], s[8:]
    text = (["Don't auto", "Auto"][int(p)] + "-accept new connections" if k == "JAAC" else ["Leaving", "Entering"][int(p)] + " production mode" if k == "JPRO" else "Triggering a software reset" if k == "JRES" else
            "Sending %s data bytes: %s" % (p[0], p[2:].encode().hex(" ")) if k == "JSDA" else 'Host set the Bluetooth PIN to "%s"' % p[-4:] if k == "JSEC" else 'Host set the Bluetooth name to "%s"' % p[3:])
    return hexed(m["cmd"], text)
def hexed(b, text): x = ["%02X" % v for v in b]; return x[:-1] + [text] + x[-1:]     # the text comes before the last byte
def lines(m): return lines_alone(m) + hexed(m["reply"], "Device initialized correctly" if len(m["reply"]) == 5 else "Device acknowledged last command")
def duration(m): return BIT * (10 * len(m["cmd"] + m["reply"]) + 10) + 1_300_000
class Partner:
    """The module: reads tx as a UART and answers a complete command with m["reply"], 300 us after its last stop bit."""
    def __init__(s, m): s.reply, s.got, s.t0, s.now, s.old = m["reply"], [], None, [], 1
    def see(s, ns, w):
        while s.t0 is not None and len(s.now) < 10 and ns >= s.t0 + (len(s.now) + .5) * BIT: s.now.append(s.old)       # the level just before this moment
        act = []
        if len(s.now) == 10:
            if s.now[0] == 0 and s.now[9] == 1: s.got.append(sum(b << i for i, b in enumerate(s.now[1:9])))
            end = s.t0 + 10 * BIT; s.t0, s.now = None, []
            if s.got[-2:] == [13, 10]:
                s.got = []; v = [x for b in s.reply for x in [0] + [b >> i & 1 for i in range(8)] + [1]]
                act = [(end - ns + 300_000 + i * BIT, {"rx": x}) for i, x in enumerate(v)]
        if s.t0 is None and s.old and not w["tx"]: s.t0 = ns
        s.old = w["tx"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5 * BIT, []
    for b in m["cmd"]:
        for x in [0] + [b >> i & 1 for i in range(8)] + [1]: out.append((t, {"tx": x})); t += BIT
    return out
