"""Microchip ATSHA204A crypto authentication chip, I2C at 100 kHz: one message is one command block and the chip's answer to it.

Documents: ATSHA204A datasheet 40002025A (https://www.microchip.com/content/dam/mchp/documents/OTH/ProductDocuments/DataSheets/ATSHA204A-Data-Sheet-40002025A.pdf): blocks, CRC, opcodes, zones, times of the commands, I2C up to 1 MHz.
NXP UM10204 for I2C at 100 kHz. General knowledge: the parameters of Random, UpdateExtra and Pause, the order of the CRC's bits and bytes (checked with the well-known answer 04 11 33 43), the revision 00 02 00 09.

THE MESSAGE. 7-bit address 64, so C8 to write and C9 to read (all hex). Two transfers:
    1. START  C8  03  count opcode param1 param2L param2H [data] crcL crcH  STOP          all from the controller. 03 = "a command follows"
    2. the chip works; it takes 12 ms here for every command (the longest typical time of these commands) and acknowledges nothing before that. The controller waits at least 12.2 ms from STOP to START, 13 ms nominal, 15 ms at most
    3. START  C9  count [data] crcL crcH  STOP                                            all after C9 from the chip, the last one gets the NACK
    count = number of bytes of the block, itself and the CRC included, but not the 03.
    CRC-16 over everything in the block before it, count included: polynomial 8005, start 0, each byte least significant bit first: c = 0; for each bit b: f = b ^ (c >> 15); c = (c << 1) & FFFF; if f: c ^= 8005. Low byte first.
    Example: 07 30 00 00 00 -> CRC 03 5D.
    commands (param2 low byte, high byte)                                                                              answer between count and CRC
      02 Read         param1 zone 00 configuration, 01 OTP, 02 data, +80 for 32 bytes; param2 word address, 00          4 or 32 bytes
      12 Write        param1 as in Read; param2 word address, 00; then 4 or 32 bytes of data                            1 byte status
      08 MAC          param1 mode, param2 slot, 00; then 32 bytes of challenge, unless bit 0 of the mode is 1           32 bytes
      15 GenDig       param1 zone 00 to 02, param2 slot, 00; no data or 4 bytes                                         1 byte status
      1B Random       param1 00 or 01, param2 00 00                                                                     32 bytes
      20 UpdateExtra  param1 00 or 01, param2 the new value, 00                                                         1 byte status
      30 DevRev       param1 00, param2 00 00                                                                           4 bytes, 00 02 00 09
      01 Pause        param1 selector, param2 00 00                                                                     1 byte status
    status: 00 done, 0F couldn't be done.
    The chip is awake all the time; waking it (sda low for 60 us) and sending it to sleep are not part of the message.

THE WIRES (the same as in the other I2C cards)
    scl    clock, from the controller only. Open drain: pull low or let go, a pull-up makes the 1. Rests let go.
    sda    data, both ways. Open drain too, rests let go.
Bytes go most significant bit first, 9 clocks each: 8 bits, then the acknowledge (ACK = 0, NACK = 1), given by the side that RECEIVED the byte.
    START            sda falls while scl is 1; scl falls after that
    bits             sda changes only while scl is 0 and is taken while scl is 1 (sigrok: at the rising edge)
    repeated START   (not used here) after an acknowledge clock: sda let go while scl is 0, scl goes to 1, then sda falls with scl at 1, then scl falls
    STOP             sda pulled low while scl is 0, scl goes to 1, then sda is let go with scl at 1
    address byte     the first one after each START: 7-bit address, then 0 = the controller will write, 1 = it will read
    written bytes    from the controller; the device pulls sda low for the 9th clock of each (address bytes included) and lets go after it
    read bytes       from the device; the controller lets go of sda for the 8 bits, then acknowledges each byte except the last, which gets a NACK (let go).
                     After the NACK the device keeps off sda, so that the controller can make the STOP
TIMING, 100 kHz standard mode (UM10204)
    scl period 10 to 12 us when talking (12 us, because the run has room for no slower clock), low at least 4.7 us, high at least 4.0 us
    START: sda low 4.0 us or more before scl falls. Repeated START: scl high 4.7 us or more before sda falls. STOP: scl high 4.0 us or more before sda rises
    controller's sda: steady 250 ns or more before scl rises; changes 300 ns or more after scl falls
    device's sda (acknowledge and read bits): changes 0.3 to 3.45 us after scl falls
    The card's own signal: low 5.3 us, high 4.9 us, sda 0.6 us after the fall; START, repeated START and STOP wait 4.9 us each.
Nobody stretches the clock: the card's device doesn't, and a listening chip must not touch scl.

m = {"cmd": the command block, count to CRC (7 to 39 bytes), "back": the answer block, count to CRC (4, 7 or 35 bytes)}.
TALK    the chip is the controller; class Partner is the ATSHA204A. The controller's host knows how long the answer is.
LISTEN  the chip is the ATSHA204A: acknowledges, and answers the second transfer with m["back"], which its host gives it before the message starts. (Real answers follow from the command and from what the ATSHA204A holds; working them
        out is not part of the wire's protocol.) It may acknowledge at any time; the card's controller waits 13 ms. Its NACK ends the answer.
rx, what the ATSHA204A's host gets: every byte the controller sent, address bytes and the 03 included, in the order on the wire. The answer is not handed back, nor are the acknowledges.
        Example: DevRev, answer 07 00 02 00 09 60 2B -> C8 03 07 30 00 00 00 03 5D C9.

READER  sigrok prints the I2C bytes and acknowledges, so every byte is compared, and its atsha204a part each block's count, opcode, parameters, data, CRC and status, and a warning if the count is wrong. It doesn't check the CRC."""
ID, WIRES, IDLE = "atsha204a", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},atsha204a", "i2c=addr-data:warnings,atsha204a"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x64, 300, (12_000_000, 13_000_000, 15_000_000)      # FREE: from STOP to START in ns: what the device needs, what the card's controller waits, the longest
OPS = {1: "Pause", 2: "Read", 8: "MAC", 0x12: "Write", 0x15: "GenDig", 0x1B: "Random", 0x20: "UpdateExtra", 0x30: "DevRev"}
def block(data):
    b, c = [len(data) + 3] + data, 0
    for x in b:
        for i in range(8): f = x >> i & 1 ^ c >> 15; c = c << 1 & 0xFFFF ^ (0x8005 if f else 0)
    return b + [c & 255, c >> 8]
def message(rng):
    r = rng.randrange; some = lambda n: [r(256) for _ in range(n)]; op = rng.choice([1, 2, 2, 2, 8, 8, 0x12, 0x12, 0x15, 0x1B, 0x20, 0x30]); p1 = p2 = 0; data, back = [], [rng.choice([0, 0, 0, 0x0F])]
    if op == 1: p1 = r(256)
    if op in (2, 0x12):
        zone, long = r(3), r(2); p1 = zone | long << 7; b = r([2, 2, 16][zone]); p2 = b << 3 | (0 if long else r(8)); n = 32 if long else 4
        if op == 2: back = some(n)
        else: data = some(n)
    if op == 8: p1 = r(2) | rng.choice([0, 0x10, 0x20, 0x40]); p2 = r(16); data = [] if p1 & 1 else some(32); back = some(32)
    if op == 0x15: p1 = r(3); p2 = r(16) if p1 == 2 else r(2); data = some(rng.choice([0, 4]))
    if op == 0x1B: p1 = r(2); back = some(32)
    if op == 0x20: p1 = r(2); p2 = r(256)
    if op == 0x30: back = [0, 2, 0, 9]
    return dict(cmd=block([op, p1, p2, 0] + data), back=block(back))
def wire(m): return ["S", ("C", 0xC8), ("C", 3)] + [("C", b) for b in m["cmd"]] + ["P", "S", ("C", 0xC9)] + [("D", b) for b in m["back"]] + ["P"]
def upper(m):
    """What the atsha204a decoder adds in front of the I2C lines of a packet: all of it at the STOPs."""
    got, z = [], ["CONFIG", "OTP", "DATA"]; hexed = lambda v: " ".join("%02x" % x for x in v)
    def f(name, b=None, *_):
        if name in ("read", "write"): got.append(b)
        if name != "P": return []
        g = got[:]; got.clear()
        if g[0] != 3:                                                                   # the answer
            return ["Count: %d" % g[0], "Data: " + hexed(g[1:-2]), "CRC: %02X %02X" % tuple(g[-2:])] + (["Status: " + {0: "Command success", 15: "Execution error"}[g[1]]] if g[0] == 4 else [])
        n, op, p, lo, hi = g[1:6]; d = g[6:-2]; out = ["Word addr: COMMAND", "Count: %d" % n, "Opcode: " + OPS[op]]; long = "32 bytes" if p & 0x80 else "4 bytes"
        out.append({1: "Selector: %02X" % p, 2: "Zone: %s, Length: %s" % (z[p & 3 if op == 2 else 0], long), 0x12: "Zone: %s, Encrypted: No, Length: %s" % (z[p & 3 if op == 0x12 else 0], long), 0x15: "Zone: " + z[p if op == 0x15 else 0],
            0x20: "Param1: %02X" % p}.get(op, "Mode: %02X" % p))
        q = "%02x %02x" % (hi, lo); out.append({1: "Zero: " + q, 0x1B: "Zero: " + q, 8: "SlotID: " + q, 0x15: "SlotID: " + q, 2: "Address: " + q, 0x12: "Address: " + q, 0x20: "NewValue: %02x" % lo}.get(op, "-"))
        if d: out.append({8: "Challenge", 0x12: "Value", 0x15: "OtherData"}[op] + ": " + hexed(d))
        return out + ["CRC: %02X %02X" % tuple(g[-2:])]
    return f
# ---- I2C, word for word the same as in the other I2C message cards ----
# wire(m) above: the message in order. "S" START, "Sr" repeated START, "P" STOP, ("C", byte) from the controller, ("D", byte) from the device
def bits(m): return 8 * sum(type(x) is tuple for x in wire(m))
def rx(m): return [x[1] for x in wire(m) if x[0] == "C"]
def duration(m): return 60_000 + sum(9 * 12_000 if type(x) is tuple else 25_000 for x in wire(m)) + (wire(m).count("S") - 1) * FREE[2]
def lines(m, alone=False):
    out, w, up, read = [], wire(m), upper(m), 0
    def put(name, *text): out.extend(up(name, *text)); out.extend(t for t in text if type(t) is str)
    for i, x in enumerate(w):
        if type(x) is str: put(x, {"S": "Start", "Sr": "Start repeat", "P": "Stop"}[x]); continue
        who, b = x
        if w[i - 1] in ("S", "Sr"): read = b & 1; put("address", b, "Read" if read else "Write", "Address %s: %02X" % ("read" if read else "write", b >> 1))
        else: b = 255 if alone and who == "D" else b; put("read" if read else "write", b, "Data %s: %02X" % ("read" if read else "write", b))
        ack = not alone if who == "C" else type(w[i + 1]) is tuple
        put("ACK" if ack else "NACK", "ACK" if ack else "NACK")
    return out
def lines_alone(m): return lines(m, True)                 # no device: every byte of the controller gets a NACK and FF is read
class Partner:
    """The device. Acknowledges its address and what is written, answers a read with the message's device bytes. Its sda changes DELAY ns after scl falls.
    A START sooner than FREE[0] ns after a STOP, or another address, gets no answer."""
    def __init__(s, m): s.answer = [x[1] for x in wire(m) if x[0] == "D"]; s.c = s.d = 1; s.on = False; s.stop = -1e9
    def see(s, ns, w):
        c, d = w["scl"], w["sda"]; pc, pd, s.c, s.d = s.c, s.d, c, d; act = []
        if c and pc:
            if pd and not d: s.on = ns - s.stop >= FREE[0]; s.n = s.byte = 0; s.first = True; s.tx = False         # START
            elif d and not pd: s.on = False; s.stop = ns                                                         # STOP
        elif c and s.on:                                                                                         # scl rises: take the bit
            if s.n == 9: s.ack = not d
            else: s.byte = (s.byte << 1 | d) & 255
        elif pc and not c and s.on:                                                                              # scl falls: bit n begins
            s.n += 1
            if s.n == 10:
                s.n = 1
                if s.first: s.first = False; s.tx = s.byte & 1
                elif s.tx and not s.ack: s.on = False
                act = [(DELAY, {"sda": None})]
            if not s.on: return act
            if s.tx and s.n < 9:
                if s.n == 1: s.out = s.answer.pop(0) if s.answer else 255
                act = [(DELAY, {"sda": None if s.out >> (8 - s.n) & 1 else 0})]
            elif s.n == 9:
                if s.first and s.byte >> 1 != ADDRESS: s.on = False
                else: act = [(DELAY, {"sda": None if s.tx else 0})]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. It lets go of sda wherever the device has to pull; what the device does is never drawn here."""
    L, H, X, t, out, w = 5300, 4900, 600, 20_000, [], wire(m)
    for i, x in enumerate(w):
        if x == "S": t += FREE[1] if i else 0; out += [(t, {"sda": 0}), (t + H, {"scl": 0})]; t += H
        elif x == "Sr": out += [(t + X, {"sda": None}), (t + L, {"scl": None}), (t + L + H, {"sda": 0}), (t + L + 2 * H, {"scl": 0})]; t += L + 2 * H
        elif x == "P": out += [(t + X, {"sda": 0}), (t + L, {"scl": None}), (t + L + H, {"sda": None})]; t += L + H
        else:
            who, b = x
            v = [b >> k & 1 if who == "C" else 1 for k in range(7, -1, -1)] + [0 if who == "D" and type(w[i + 1]) is tuple else 1]
            for z in v: out += [(t + X, {"sda": None if z else 0}), (t + L, {"scl": None}), (t + L + H, {"scl": 0})]; t += L + H
    return out
