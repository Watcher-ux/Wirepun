"""Modbus RTU over a serial line, 19200 baud 8E1: one message is one request of the client (master) and the answer of the server (slave), for the eight everyday functions.

Documents: MODBUS over Serial Line, Specification and Implementation Guide V1.02 (https://www.modbus.org/file/secure/modbusoverserial.pdf): 19200 baud and even parity are its defaults, character format, silent intervals, CRC. The formats of
the functions are those of the MODBUS Application Protocol Specification, from general knowledge and as sigrok's modbus decoder reads them.

WIRES  logic level, behind the RS232 or RS485 driver; both rest at 1. The names are seen from the CLIENT
    tx    client to server          rx    server to client
BYTES  11 bits: start bit 0, 8 data bits least significant first, even parity (data bits and parity bit together have an even number of ones), stop bit 1; 52.08 us a bit. Allowed: each level at least 0.97 bits; the two ends' clocks may
  differ by 1 %. The bytes of one frame follow each other at once or with at most 1.5 characters (16.5 bits, 859 us) of rest between them.
FRAME  device address (1 to 247), function, the function's fields, CRC. Two-byte fields go high byte first, the CRC low byte first. A frame has no length mark of its own: it ends with 3.5 characters (38.5 bits, 2005 us) of silence.
REQUEST on tx                                                                            ANSWER on rx
    01 read coils, 02 read discrete inputs:         first address (2), how many (2)        byte count, the bits: first one in bit 0 of the first byte, unused bits 0
    03 read holding, 04 read input registers:       first address (2), how many (2)        byte count, the registers, 2 bytes each
    05 write one coil:                              address (2), FF 00 on or 00 00 off     the same bytes as the request
    06 write one register:                          address (2), value (2)                 the same bytes as the request
    0F write several coils:                         first address (2), how many (2), byte count, the bits as above           first address (2), how many (2)
    10 write several registers:                     first address (2), how many (2), byte count, 2 bytes each                first address (2), how many (2)
  Here 1 to 32 coils or 1 to 4 registers at a time. Instead of these answers the server may refuse: function + 80, then one byte: 01 illegal function, 02 illegal address, 03 illegal value, 04 device failure (one message in ten here).
CRC  start with FFFF; for each byte: crc = crc xor byte, then 8 times: if bit 0 is 1, crc = (crc >> 1) xor A001, else crc = crc >> 1. Over all bytes from the address on.
  Example: 11 03 00 6B 00 03 gives 8776, sent 76 87.
WHEN  The server waits at least the 3.5 characters after the request's last stop bit, then sends its answer: it starts 2005 us to 10 ms after it, nominal 2.4 ms. (Real servers may take much longer.)

m = {"request": all bytes on tx, "reply": all bytes on rx}, both from address to CRC: 8 to 17 and 5 to 13 bytes.
TALK    the chip is the client: it sends the request. The answer follows; the client has nothing to do with it but let it pass.
LISTEN  the chip is the server: it hands over the request and sends m["reply"]. This is told to it beforehand by its host: the registers' contents, though a real server's software puts the answer together after it has read the request.
rx = all bytes of the request, CRC included, as they came. The answer is not among them.
    Example: device 17 (11 hex), 3 holding registers from 006B: rx = 11 03 00 6B 00 03 76 87; the answer may be 11 03 06 AE 41 56 52 43 40 49 AD.
READER  sigrok's uart decoder prints every byte in hex on both wires and parity or framing errors; its modbus decoder says in words what is asked and answered, and whether the CRC is right. It splits frames at 28 bits of rest."""
ID, WIRES, IDLE = "modbus", ["tx", "rx"], {"tx": 1}
STACK = "uart:rx={rx}:tx={tx}:baudrate=19200:parity=even,modbus"
SHOW = "uart=rx-data:tx-data:rx-parity-err:tx-parity-err:rx-warnings:tx-warnings,modbus"
BIT = 1e9 / 19200
LIMITS = [(w, x, BIT * .97, BIT * most) for w in ("tx", "rx") for x, most in ((0, 10.2), (1, 25.7))]       # at 1: 7 ones, parity and stop bit, then 1.5 characters of rest
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["rx"]
def crc(b):
    c = 0xFFFF
    for x in b:
        c ^= x
        for _ in range(8): c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return [c & 255, c >> 8]
def message(rng):
    r = rng.randrange; f = rng.choice([1, 2, 3, 3, 4, 5, 6, 15, 16, 16]); two = lambda v: [v >> 8, v & 255]; dev = rng.randint(1, 247)
    n = rng.randint(1, 32) if f in (1, 2, 15) else rng.randint(1, 4)
    some = [r(256) for _ in range(-(-n // 8) if f in (1, 2, 15) else 2 * n)]
    if f in (1, 2, 15) and n % 8: some[-1] &= (1 << n % 8) - 1
    a = [dev, f] + two(r(65536 - n) if r(3) else r(200))
    if f < 5: q, p = a + two(n), [dev, f, len(some)] + some
    elif f == 5: q = p = a + [255 * r(2), 0]
    elif f == 6: q = p = a + two(r(65536))
    else: q, p = a + two(n) + [len(some)] + some, a + two(n)
    if rng.random() < .1: p = [dev, f | 128, rng.choice([1, 2, 2, 3, 4])]
    return dict(request=q + crc(q), reply=p + crc(p))
def bits(m): return 8 * len(m["request"] + m["reply"])
def rx(m): return m["request"]
NAMES = {1: "Read Coils", 2: "Read Discrete Inputs", 3: "Read Holding Registers", 4: "Read Input Registers", 5: "Write Single Coil", 6: "Write Single Register", 15: "Write Multiple Coils", 16: "Write Multiple Registers"}
def frame(b, answer):
    """The decoder's words, each before the byte that completes it."""
    say = {0: "Slave ID: %d" % b[0], len(b) - 1: "CRC correct"}; f = b[1]; w = lambda i: b[i] << 8 | b[i + 1]
    if f > 128:
        say[1] = "Error for function %d: %s" % (f - 128, NAMES[f - 128]); say[2] = "Error %d: %s" % (b[2], ["", "Illegal Function", "Illegal Data Address", "Illegal Data Value", "Slave Device Failure"][b[2]])
    else:
        say[1] = "Function %d: %s" % (f, NAMES[f])
        if answer and f < 5:
            say[2] = "Byte count: %d" % b[2]
            for i in range(3, len(b) - 2):
                if f < 3: say[i] = "{:08b}".format(b[i])
                elif i % 2 == 0: say[i] = "0x{0:04X} / {0}".format(w(i - 1))
        elif f in (5, 6):
            say[3] = "Address 0x%X / %d" % (w(2), w(2) + (10000 if f == 5 else 30000))
            say[5] = "Coil Value " + ("ON" if b[4] else "OFF") if f == 5 else "Register Value 0x{0:X} / {0}".format(w(4))
        else:
            say[3] = "Start at address 0x%X / %d" % (w(2), w(2) + 1 + (10000 * f if f < 5 else 10000 if f == 15 else 30000))
            say[5] = "Read %d units of data" % w(4) if f < 5 else "Write %d %s" % (w(4), "Coils" if f == 15 else "Registers")
            if f > 6 and not answer: say[6] = "Byte count: %d" % b[6]; say.update({i: "Value 0x%X" % b[i] for i in range(7, len(b) - 2)})
    return [x for i, v in enumerate(b) for x in ([say[i]] if i in say else []) + ["%02X" % v]]
def lines_alone(m): return frame(m["request"], False)
def lines(m): return lines_alone(m) + frame(m["reply"], True)
def duration(m): return BIT * 11 * (len(m["request"] + m["reply"]) + 1.5 * 6) + 13_000_000
def levels(b): return [x for v in b for x in [0] + [v >> i & 1 for i in range(8)] + [bin(v).count("1") & 1, 1]]
class Partner:
    """The server: reads tx and, if the whole request came right, answers with m["reply"] 2.4 ms after its last stop bit."""
    def __init__(s, m): s.want, s.reply, s.got, s.t0, s.now, s.old = m["request"], m["reply"], [], None, [], 1
    def see(s, ns, w):
        while s.t0 is not None and len(s.now) < 11 and ns >= s.t0 + (len(s.now) + .5) * BIT: s.now.append(s.old)       # the level just before this moment
        act = []
        if len(s.now) == 11:
            v = sum(b << i for i, b in enumerate(s.now[1:9])); s.got.append(v if s.now == levels([v]) else None)
            end = s.t0 + 11 * BIT; s.t0, s.now = None, []
            if s.got == s.want: act = [(end - ns + 2_400_000 + i * BIT, {"rx": x}) for i, x in enumerate(levels(s.reply))]
        if s.t0 is None and s.old and not w["tx"]: s.t0 = ns
        s.old = w["tx"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m): return [((5 + i) * BIT, {"tx": x}) for i, x in enumerate(levels(m["request"]))]
