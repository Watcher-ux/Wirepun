"""Nintendo Wii Nunchuk on I2C, 100 kHz: one message is one whole poll (point at register 0, then read the 6 report bytes), or one of the start-up writes.

Documents: https://raw.org/software/drivers/nintendo-nunchuk-driver/ (address, the start-up writes, pointer write with its own STOP, 1 ms wait, 6 bytes with a
NACK on the last), https://www.mikrocontroller.net/attachment/387531/nunchuk.pdf (100 kHz, the six bytes), NXP UM10204 for I2C. The Nunchuk can also do
400 kHz; 100 kHz is as usual. The 0.5 ms lower bound for the wait is this card's choice.

THE MESSAGE. 7-bit address 52, so A4 to write and A5 to read (all hex).
    poll    START  A4 00  STOP   wait   START  A5  b0 b1 b2 b3 b4 b5  STOP          b0..b5 come from the Nunchuk, b5 gets the NACK
            There is no repeated START here: the Nunchuk wants the STOP. The wait, from STOP to START, is 1 ms, allowed 0.5 to 1.5 ms. A read that starts sooner
            isn't acknowledged by the card's device.
    init    START  A4 reg value  STOP          with (reg, value) = (40, 00), (F0, 55) or (FB, 00)
    b0 stick X, b1 stick Y, b2 b3 b4 bits 9..2 of acceleration X, Y, Z; b5: bit 0 = Z button, bit 1 = C button (0 = pressed), bits 3:2, 5:4 and 7:6 = bits 1..0 of
    acceleration X, Y and Z. All random here. There is no checksum. (After the init 40 00 a real one scrambles the six bytes; the wire carries bytes all the same.)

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

m = {"init": None or [reg, value], "report": [b0..b5]}. report is empty for an init.
TALK    the chip is the controller (the Wii Remote's side); class Partner is the Nunchuk.
LISTEN  the chip is the Nunchuk: acknowledges, and answers the read with m["report"], its sensors' values, which its host gives it before the message starts.
rx, what the device's host gets: every byte the controller sent, address bytes included, in the order on the wire. The bytes that the device answered are not
        handed back, nor are the acknowledges.
        Examples: a poll -> A4 00 A5. The init 40 00 -> A4 40 00.

sigrok prints the I2C bytes and acknowledges, and what they mean. Two things it says of correct messages can't be helped and are expected: the pointer write of a
poll gives "Init sequence was 1 bytes long (2 expected)", and the two newer inits give "Unknown init sequence (expected: 0x40 0x00)"."""
ID, WIRES, IDLE = "nunchuk", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},nunchuk", "i2c=addr-data:warnings,nunchuk=regs:summary:warnings"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x52, 300, (500_000, 1_000_000, 1_500_000)      # FREE: the wait between STOP and START in ns: shortest, usual, longest
def message(rng):
    if rng.random() < .25: return dict(init=rng.choice([[0x40, 0], [0xF0, 0x55], [0xFB, 0]]), report=[])
    return dict(init=None, report=[rng.randrange(256) for _ in range(6)])
def wire(m):
    if m["init"]: return ["S", ("C", 0xA4)] + [("C", b) for b in m["init"]] + ["P"]
    return ["S", ("C", 0xA4), ("C", 0), "P", "S", ("C", 0xA5)] + [("D", b) for b in m["report"]] + ["P"]
def upper(m):
    """What the nunchuk decoder adds in front of the I2C lines of a packet."""
    wr, rd = [], []
    def f(name, b=None, *_):
        if name == "write": wr.append(b); return ["Nunchuk write: 0x%02X" % b]
        if name == "read":
            rd.append(b); n = len(rd) - 1
            if n < 2: return ["Analog stick %s position: 0x%02X" % ("XY"[n], b)]
            if n < 5: return ["Accelerometer %s value bits[9:2]: 0x%03X" % ("XYZ"[n - 2], b << 2)]
            return ["%s: %spressed" % (k, "not " * (b >> i & 1)) for i, k in enumerate("ZC")] + ["Accelerometer %s value bits[1:0]: 0x%X" % (k, b >> 2 + 2 * i & 3) for i, k in enumerate("XYZ")]
        if name == "P" and rd:
            a = [rd[2 + i] << 2 | rd[5] >> 2 + 2 * i & 3 for i in range(3)]; z, c = ["not " * (rd[5] >> i & 1) + "pressed" for i in (0, 1)]
            return ["Analog stick: %d/%d, accelerometer: %d/%d/%d, Z: %s, C: %s" % (*rd[:2], *a, z, c)]
        if name == "P": return ["Init sequence was 1 bytes long (2 expected)" if len(wr) == 1 else "Initialize Nunchuk" if wr == [0x40, 0] else "Unknown init sequence (expected: 0x40 0x00)"]
        return []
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
