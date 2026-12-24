"""XFP, the 10 Gbit/s optical module, on its management wires (I2C), 100 kHz: one message is one whole read of 1 to 8 bytes, or one write of 1 to 4 bytes.

Documents: INF-8077i (XFP MSA) chapters 4 and 5 as told by https://www.coherent.com/resources/application-note/networking/digital-diagnostics-for-xfp-transceivers-an-2035.pdf
(address, memory map, what can be written) and by the DS1862 datasheet, an XFP controller chip,
https://wcm-cce.cldnet.analog.com/media/en/technical-documentation/data-sheets/DS1862.pdf (read with repeated START, NACK on the last byte, at most 4 bytes a write
inside one row of 4). NXP UM10204 for I2C. The module allows 0 to 400 kHz; 100 kHz is inside that.

THE MESSAGE. 7-bit address 50, so A0 to write and A1 to read (all hex).
    read    START  A0 register  repeated START  A1  d0 ... dn  STOP          the d come from the module, dn gets the NACK
    write   START  A0 register  d0 ... dn  STOP                             the d come from the host board
    Registers are 0 to 255: the lower half is fixed, the upper half is the table that register 127 selects. Successive bytes are successive registers.
    A read starts at any register (one in five at 0) and doesn't run past 127 or 255. Data random; register 0 holds 06, "XFP".
    A write goes to register 1, 110 or 127 (1 byte; 127 gets 0, 1 or 2), or to 1 to 4 registers inside one row of 4 of 88-95 (interrupt masks) or 128-255
    (the user memory). There is no checksum: the module's optional packet error checking is off, as after power-up. The module's select pin isn't part of this card.

THE WIRES (the same in the cards nunchuk, hdcp, xfp and mlx90614, except where this card says so above)
    scl    clock, from the controller only. Open drain: pull low or let go, a pull-up makes the 1. Rests let go.
    sda    data, both ways. Open drain too, rests let go.
Bytes go most significant bit first, 9 clocks each: 8 bits, then the acknowledge (ACK = 0, NACK = 1), given by the side that RECEIVED the byte.
    START            sda falls while scl is 1; scl falls after that
    bits             sda changes only while scl is 0 and is taken while scl is 1 (sigrok: at the rising edge)
    repeated START   after an acknowledge clock: sda let go while scl is 0, scl goes to 1, then sda falls with scl at 1, then scl falls
    STOP             sda pulled low while scl is 0, scl goes to 1, then sda is let go with scl at 1
    address byte     the first one after each START: 7-bit address, then 0 = the controller will write, 1 = it will read
    written bytes    from the controller; the device pulls sda low for the 9th clock of each (address bytes included) and lets go after it
    read bytes       from the device; the controller lets go of sda for the 8 bits, then acknowledges each byte except the last, which gets a NACK (let go).
                     After the NACK the device keeps off sda, so that the controller can make the STOP
TIMING, 100 kHz standard mode (UM10204, and SMBus alike)
    scl period 10 to 12 us when talking (12 us, because the run has room for no slower clock), low at least 4.7 us, high at least 4.0 us
    START: sda low 4.0 us or more before scl falls. Repeated START: scl high 4.7 us or more before sda falls. STOP: scl high 4.0 us or more before sda rises
    controller's sda: steady 250 ns or more before scl rises; changes 300 ns or more after scl falls
    device's sda (acknowledge and read bits): changes 0.3 to 3.45 us after scl falls
    The card's own signal: low 5.3 us, high 4.9 us, sda 0.6 us after the fall; START, repeated START and STOP wait 4.9 us each.
Nobody stretches the clock: the card's device doesn't, and a listening chip must not touch scl.

m = {"write": True/False, "reg": 0..255, "data": [bytes]}. For a read, data is what the module answers.
TALK    the chip is the host board, the controller; class Partner is the module.
LISTEN  the chip is the module: acknowledges, and answers a read with m["data"], the contents of its registers from that one on, which its host gives it before
        the message starts. It answers any register number with those bytes. How many are read is the controller's choice: its NACK ends them.
rx, what the device's host gets: every byte the controller sent, address bytes included, in the order on the wire. The bytes that the device answered are not
        handed back, nor are the acknowledges.
        Examples: read of registers 96 and 97 (temperature) -> A0 60 A1. Write of 11 22 to registers 88 and 89 -> A0 58 11 22.

sigrok prints the I2C bytes and acknowledges, so every byte is compared. Its xfp part doesn't look at the register number: it takes the first byte ever read for
register 0 ("Module identifier") and the second for register 1 ("Signal Conditioner Control", not shown when 0). For reads that start elsewhere these two names
are wrong, but expected here. It says nothing of writes."""
ID, WIRES, IDLE = "xfp", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},xfp", "i2c=addr-data:warnings,xfp=fieldnames-and-values"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x50, 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
KIND = {1: "GBIC", 2: "Integrated module/connector", 3: "SFP", 4: "300-pin XBI", 5: "XENPAK", 6: "XFP", 7: "XFF", 8: "XFP-E", 9: "XPAK", 10: "X2"}
def message(rng):
    if rng.random() < .4:
        g = rng.choice([1, 110, 127, 88, 88, 128, 128, 128])
        if g in (88, 128): g = rng.randrange(88, 96) if g == 88 else rng.randrange(128, 256); n = rng.randint(1, 4 - g % 4)
        else: n = 1
        return dict(write=True, reg=g, data=[rng.randrange(3)] if g == 127 else [rng.randrange(256) for _ in range(n)])
    g = 0 if rng.random() < .2 else rng.randrange(256); n = rng.randint(1, min(8, 128 - g % 128)); d = [rng.randrange(256) for _ in range(n)]
    if not g: d[0] = 6
    return dict(write=False, reg=g, data=d)
def wire(m):
    if m["write"]: return ["S", ("C", 0xA0), ("C", m["reg"])] + [("C", b) for b in m["data"]] + ["P"]
    return ["S", ("C", 0xA0), ("C", m["reg"]), "Sr", ("C", 0xA1)] + [("D", b) for b in m["data"]] + ["P"]
def upper(m):
    """What the xfp decoder adds in front of the I2C lines of a packet."""
    rd = []
    def f(name, b=None, *_):
        if name != "read": return []
        rd.append(b)
        return ["Module identifier: " + KIND.get(b, "Unknown")] if len(rd) == 1 else ["Signal Conditioner Control: %.2x" % b] if len(rd) == 2 and b else []
    return f
# ---- I2C, word for word the same in nunchuk, hdcp, xfp and mlx90614 ----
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
