"""TI TCA6408A, 8 input/output pins on I2C, 100 kHz: one message is one write of 1 to 3 bytes to one of its registers, or one read of 1 to 3 bytes from one.

Document: TCA6408A datasheet (https://www.ti.com/lit/ds/symlink/tca6408a.pdf): two addresses, command byte, the four registers and their values after power-on, repeated START, 100 and 400 kHz. NXP UM10204 for I2C.
General knowledge: the register number does not go up by itself, so all bytes of one message belong to the same register (the datasheet shows it for repeated reads of the inputs).

THE MESSAGE. 7-bit address 20 or 21 (pin ADDR low or high), so 40 or 42 to write and 41 or 43 to read (all hex).
    write   START  40  register  d0 .. dn  STOP                              the d come from the controller; the register takes each one in turn
    read    START  40  register  repeated START  41  d0 .. dn  STOP          the d come from the device, the last one gets the NACK
    00 input port: the levels at the pins, read only, may change from byte to byte     01 output port (FF after power-on)     02 polarity inversion (00)     03 configuration, 1 = input (FF)
    When registers 01 to 03 are read, every byte of one message is the same. Register 00 is never written here. There is no checksum.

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
TIMING, 100 kHz standard mode (UM10204)
    scl period 10 to 12 us when talking (12 us, because the run has room for no slower clock), low at least 4.7 us, high at least 4.0 us
    START: sda low 4.0 us or more before scl falls. Repeated START: scl high 4.7 us or more before sda falls. STOP: scl high 4.0 us or more before sda rises
    controller's sda: steady 250 ns or more before scl rises; changes 300 ns or more after scl falls
    device's sda (acknowledge and read bits): changes 0.3 to 3.45 us after scl falls
    The card's own signal: low 5.3 us, high 4.9 us, sda 0.6 us after the fall; START, repeated START and STOP wait 4.9 us each.
Nobody stretches the clock: the card's device doesn't, and a listening chip must not touch scl.

m = {"high": 0 or 1 (pin ADDR), "write": True/False, "reg": 0..3, "data": [1 to 3 bytes]}. For a read, data is what the device answers.
TALK    the chip is the controller; class Partner is the TCA6408A.
LISTEN  the chip is the TCA6408A: acknowledges, and answers a read with m["data"], what is in the register or at its pins, which its host gives it before the message starts. How many are read is the controller's choice: its NACK ends
        them. Every message is for this device; m["high"], which of the two addresses it has, is told to it before the message starts, as its pin ADDR would.
rx, what the device's host gets: every byte the controller sent, address bytes included, in the order on the wire. The bytes that the device answered are not handed back, nor are the acknowledges.
        Examples: set the outputs to 0F -> 40 01 0F. Read the inputs -> 40 00 41.

READER  sigrok prints the I2C bytes and acknowledges, so every byte is compared, and its tca6408a part the register's name and each value written or read."""
ID, WIRES, IDLE = "tca6408a", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},tca6408a", "i2c=addr-data:warnings,tca6408a"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
DELAY, FREE = 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
def message(rng):
    r = rng.randrange; w = rng.random() < .5; reg = rng.choice([1, 1, 2, 3] if w else [0, 0, 1, 2, 3]); n = rng.choice([1, 1, 2, 3]); d = [r(256) for _ in range(n)]
    return dict(high=r(2), write=w, reg=reg, data=d if w or not reg else d[:1] * n)
def wire(m):
    a = 0x40 | m["high"] << 1
    if m["write"]: return ["S", ("C", a), ("C", m["reg"])] + [("C", b) for b in m["data"]] + ["P"]
    return ["S", ("C", a), ("C", m["reg"]), "Sr", ("C", a | 1)] + [("D", b) for b in m["data"]] + ["P"]
def upper(m):
    """What the tca6408a decoder adds in front of the I2C lines of a packet."""
    first = [True]
    def f(name, b=None, *_):
        if name not in ("read", "write"): return []
        if first[0]: first[0] = False; return [["Input port", "Output port", "Polarity inversion register", "Configuration register"][b]]
        return [["State of inputs", "Outputs set", "Polarity inverted", "Configuration"][m["reg"]] + ": %02X" % b]
    return f
# ---- I2C, the same as in the other I2C cards ----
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
    def __init__(s, m): s.answer = [x[1] for x in wire(m) if x[0] == "D"]; s.address = wire(m)[1][1] >> 1; s.c = s.d = 1; s.on = False; s.stop = -1e9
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
                if s.first and s.byte >> 1 != s.address: s.on = False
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
