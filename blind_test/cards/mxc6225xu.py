"""MEMSIC MXC6225XU orientation and shake sensor (2-axis accelerometer) on I2C, 100 kHz: one message is one whole read of 1 to 3 registers, or one write of its setup register.

Documents: datasheet of the sister part MXC6255XC (https://www.memsic.com/Public/Uploads/uploadfile/files/20220119/MXC6255XCDatasheetRev.E.pdf): address 15, registers, read with repeated START,
address counter that goes up by itself, 0 to 400 kHz; the MXC6225XU's own datasheet wasn't to be found. NXP UM10204 for I2C. General knowledge: that the MXC6225XU has the same address.
Where the two disagree: the setup register DETECTION is 04 in the MXC6255XC's datasheet, 03 in sigrok's reader for the MXC6225XU, which stops with an error at 04. This card uses 03.

THE MESSAGE. 7-bit address 15, so 2A to write and 2B to read (all hex).
    read    START  2A register  repeated START  2B  d0 .. dn  STOP          the d come from the sensor, the last one gets the NACK
    write   START  2A 03 d  STOP                                            d comes from the controller
    Registers: 00 XOUT, 01 YOUT (acceleration, signed bytes), 02 STATUS, 03 DETECTION (write only). A read starts at 00, 01 or 02 and doesn't run past 02; mostly it is all three.
    STATUS     7 INT   6:5 SH shake direction (0..2)   4 TILT   3:2 ORI   1:0 OR orientation
    DETECTION  7 PD power-down   6 SHM   5:4 SHTH shake threshold   3:2 SHC   1:0 ORC
    There is no checksum.

THE WIRES (the same as in the other I2C cards)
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

m = {"write": True/False, "reg": 0..3, "data": [bytes]}. For a read, data is what the sensor answers.
TALK    the chip is the controller; class Partner is the sensor.
LISTEN  the chip is the sensor: acknowledges, and answers a read with m["data"], the contents of its registers from that one on, which its host gives it before the message starts. How many are
        read is the controller's choice: its NACK ends them.
rx, what the sensor's host gets: every byte the controller sent, address bytes included, in the order on the wire. The bytes that the sensor answered are not handed back, nor are the acknowledges.
        Examples: read of XOUT, YOUT, STATUS -> 2A 00 2B. Write of 5A to DETECTION -> 2A 03 5A.

sigrok prints the I2C bytes and acknowledges, so every byte is compared, and its mxc6225xu part the registers in words. It shows XOUT and YOUT as 0 to 255, not signed, and leaves out PD."""
ID, WIRES, IDLE = "mxc6225xu", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},mxc6225xu", "i2c=addr-data:warnings,mxc6225xu=text"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x15, 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
def message(rng):
    r = rng.randrange
    if rng.random() < .35: return dict(write=True, reg=3, data=[r(256)])
    g, n = rng.choice([(0, 3), (0, 3), (0, 2), (0, 1), (1, 1), (1, 2), (2, 1)]); d = [r(256), r(256), r(2) << 7 | r(3) << 5 | r(32)]
    return dict(write=False, reg=g, data=d[g:g + n])
def wire(m):
    if m["write"]: return ["S", ("C", 0x2A), ("C", m["reg"])] + [("C", b) for b in m["data"]] + ["P"]
    return ["S", ("C", 0x2A), ("C", m["reg"]), "Sr", ("C", 0x2B)] + [("D", b) for b in m["data"]] + ["P"]
ORI = ["vertical in upright orientation", "rotated 90 degrees clockwise", "vertical in inverted orientation", "rotated 90 degrees counterclockwise"]
def words(g, b):
    if g < 2: return ["%s: %d" % ("XY"[g] + "OUT", b)]
    if g == 2: return ["INT = %d: Orientation %s shake event occurred" % (b >> 7, ["unchanged and no", "changed or"][b >> 7]), "Shake event: " + ["none", "shake left", "shake right", "undefined"][b >> 5 & 3],
        "Orientation measurement is %svalid" % ("not " if b & 16 else ""), ORI[b >> 2 & 3], ORI[b & 3]]
    return ["SHM = %d: Set shake mode to %d" % (b >> 6 & 1, b >> 6 & 1), "Set shake threshold to " + ["0.5g", "1.0g", "1.5g", "2.0g"][b >> 4 & 3],
        "Set shake count to %d readings" % (16 << (b >> 2 & 3)), "Set orientation count to %d readings" % (16 << (b & 3))]
def upper(m):
    """What the mxc6225xu decoder adds in front of the I2C lines of a packet."""
    reg = [None]
    def f(name, b=None, *_):
        if name not in ("read", "write"): return []
        if reg[0] is None: reg[0] = b; return []
        reg[0] += 1; return words(reg[0] - 1, b)
    return f
# ---- I2C, word for word the same as in the cards nunchuk, hdcp, xfp and mlx90614 ----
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
