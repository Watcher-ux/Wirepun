"""National LM75 temperature sensor on I2C, 100 kHz: one message is one read or one write of one of its four registers.

Documents: LM75B datasheet (https://www.ti.com/document-viewer/LM75B/datasheet/detailed_description): slave address, pointer, registers, sequences. NXP UM10204 for I2C at 100 kHz (the sensor allows 400 kHz).

THE MESSAGE. 7-bit address 1001 A2 A1 A0 (48 to 4F hex), so the address byte is 90 to 9E to write and 91 to 9F to read (all hex).
    read, pointer first    START  90+  pointer  repeated START  91+  d0 (d1)  STOP          the d come from the sensor, the last one gets the NACK
    read, pointer as is    START  91+  d0 (d1)  STOP                                        the pointer still stands where the last message left it (at 00 after power-up)
    write                  START  90+  pointer  d0 (d1)  STOP                               the d come from the controller
    pointer 00  temperature, 2 bytes, read only: 9 bits two's complement in steps of 0.5 degrees, in d0 and the top bit of d1; the 7 bits below are 0 here (the datasheet leaves them open when read)
            01  configuration, 1 byte: bit 0 shutdown, 1 interrupt mode, 2 output active high, 4..3 fault queue, 7..5 are 0
            02  hysteresis temperature, 2 bytes, 03 over-temperature, 2 bytes: both like 00
    There is no checksum. Example: 25 degrees = 19 00, -0.5 degrees = FF 80.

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

m = {"addr": 48..4F, "write": True/False, "ptr": 0..3 or None, "data": [1 or 2 bytes]}. ptr None = read with the pointer as it is. For a read, data is what the sensor answers.
TALK    the chip is the controller; class Partner is the sensor.
LISTEN  the chip is the sensor: acknowledges, and answers a read with m["data"], the contents of the register, which its host gives it before the message starts. Every message is meant for it: it may answer
        any of the 8 addresses.
rx, what the sensor's host gets: every byte the controller sent, address bytes included, in the order on the wire. The bytes that the sensor answered are not handed back, nor are the acknowledges.
        Examples: read of the temperature at address 48 -> 90 00 91, with the pointer as it is -> 91. Write 80 degrees to the over-temperature register -> 90 03 50 00.

READER  sigrok prints the I2C bytes and acknowledges, so every byte is compared. Its lm75 part never looks at the pointer: it takes every two data bytes after the address, the pointer byte included, for a temperature, and also takes
        it as unsigned. So its temperatures are right only for a read with the pointer as it is, above 0 degrees; elsewhere they are wrong, and a write gets a warning about a read-only register. All that is expected here."""
ID, WIRES, IDLE = "lm75", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},lm75", "i2c=addr-data:warnings,lm75"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
DELAY, FREE = 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
def message(rng):
    temp = lambda lo, hi: (lambda v: [v >> 1 & 255, (v & 1) << 7])(rng.randint(2 * lo, 2 * hi))
    p = rng.choice([0, 0, 0, 1, 1, 2, 3]); w = p > 0 and rng.random() < .6; d = [rng.randrange(32)] if p == 1 else temp(-55, 125)
    return dict(addr=rng.randrange(0x48, 0x50), write=w, ptr=None if not w and rng.random() < .4 else p, data=d)
def wire(m):
    a = m["addr"] << 1; p = [("C", a), ("C", m["ptr"])]
    if m["write"]: return ["S"] + p + [("C", b) for b in m["data"]] + ["P"]
    return ["S"] + (p + ["Sr"] if m["ptr"] is not None else []) + [("C", a | 1)] + [("D", b) for b in m["data"]] + ["P"]
def upper(m):
    """What the lm75 decoder adds in front of the I2C lines of a packet: see READER."""
    had = []
    def f(name, b=None, *_):
        if name not in ("read", "write"): return []
        had.append(b)
        if len(had) % 2: return []
        c = had[-2] + (.5 if b & 128 else 0)
        return ["Temperature: %.1f \u00b0C" % c, "Temperature: %.1f K" % (c + 273.15)] + ["Warning: The temperature register is read-only!"] * (name == "write")
    return f
# ---- I2C, word for word the same as in the other I2C cards ----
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
    def __init__(s, m): s.addr = m["addr"]; s.answer = [x[1] for x in wire(m) if x[0] == "D"]; s.c = s.d = 1; s.on = False; s.stop = -1e9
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
                if s.first and s.byte >> 1 != s.addr: s.on = False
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
