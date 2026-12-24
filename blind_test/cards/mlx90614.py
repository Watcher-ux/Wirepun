"""Melexis MLX90614 infrared thermometer on SMBus (I2C wires), 100 kHz: one message is one whole read word, write word or sleep command, with its check byte (PEC).

Documents: Melexis "SMBus communication with MLX90614", https://www.melexis.com/-/media/files/documents/application-notes/mlx90614-smbus-communication-application-note-melexis.pdf
(formats, commands, PEC, 10 to 100 kHz, the timing below, "ACK or NACK" after the PEC); the RAM and EEPROM addresses, the 0.02 K step and the default address
are from general knowledge of the MLX90614 datasheet. SMBus 2.0 for the NACK after the last byte.

THE MESSAGE. 7-bit address 5A, so B4 to write and B5 to read (all hex). Words go low byte first.
    read word    START  B4 command  repeated START  B5  low high PEC  STOP          the last three come from the sensor; low and high get an ACK, PEC the NACK
    write word   START  B4 command  low high PEC  STOP                             all from the controller, all acknowledged by the sensor
    sleep        START  B4 FF PEC  STOP
    Read commands:   06 ambient, 07 object 1, 08 object 2 temperature: word x 0.02 = kelvin, word 27AD to 7FFF here
                     04 05 raw infrared, any word        20 to 25, 2E, 3C to 3F EEPROM, any word        F0 flags, bits 7, 5 and 4 of the low byte, high byte 0
    Write commands:  20, 21, 22, 24 EEPROM, any word or 0000 (which erases the cell, as is needed before a new value)
PEC: CRC-8, polynomial x^8 + x^2 + x + 1 (07), start 00, most significant bit first, nothing inverted, over ALL bytes of the message before it, address bytes included.
    Read example: B4 07 B5 D2 3A -> 30 (3AD2 x 0.02 = 301.16 K). Write example: B4 22 07 C8 -> 48. Sleep: B4 FF -> E8.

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
    Here alone: scl is never high for more than 50 us inside a message (SMBus), and the sensor is slow with its sda: 1.5 to 2 us after scl falls.

m = {"command": 0..255, "write": True/False, "word": 0..65535}. For a read, word is what the sensor answers. Sleep: command FF, write True, word None.
TALK    the chip is the controller; class Partner is the sensor. The PEC of a read comes from the sensor.
LISTEN  the chip is the sensor: acknowledges, and answers a read with low, high and PEC. The word is its own register's content; its host gives it before the message
        starts, with the PEC, because it knows which command will come (the PEC covers the command, so it isn't something a sensor knows by itself). A chip that
        works out the PEC itself is as good. Neither side has to act on a wrong PEC: there are none.
rx, what the device's host gets: every byte the controller sent, address bytes included, in the order on the wire. The bytes that the device answered are not
        handed back, nor are the acknowledges.
        The PEC of a write is one of them. Examples: the read above -> B4 07 B5. The write above -> B4 22 07 C8 48. Sleep -> B4 FF E8.

READER: an own one. sigrok's mlx90614 decoder can't read a correct message: after the repeated START it waits for "ADDRESS WRITE" and "DATA WRITE", but a read has a
read address and read data there, so it never prints anything. reader() below takes the two wires, prints the I2C lines just as sigrok's i2c decoder does
(which prints the same for this card's signals, tried), and at the STOP the PEC's result and the temperature."""
def reader(log, end):
    """The own reader: I2C from the two wires, then the message's meaning. log = [(ns, {wire: level})]."""
    out, bs, sh, pc, pd, rd, first = [], [], None, 1, 1, 0, False
    for t, w in log:
        c, d = w["scl"], w["sda"]
        if c and pc and pd and not d:
            out.append("Start" if sh is None else "Start repeat"); sh, first = [], True          # START; one inside a message is a repeated one
            if out[-1] == "Start": bs = []
        elif c and pc and d and not pd and sh is not None:
            if len(sh) > 1: out.append("STOP inside a byte")
            out += meaning(bs) + ["Stop"]; sh = None
        elif c and not pc and sh is not None:
            sh.append(d)
            if len(sh) == 8:
                b = sum(x << 7 - i for i, x in enumerate(sh)); bs.append(b)
                if first: rd = b & 1; out += ["Read" if rd else "Write", "Address %s: %02X" % ("read" if rd else "write", b >> 1)]
                else: out.append("Data %s: %02X" % ("read" if rd else "write", b))
            elif len(sh) == 9: out.append("NACK" if d else "ACK"); sh, first = [], False
        pc, pd = c, d
    return out + ([] if sh is None else ["no STOP"])
ID, WIRES, IDLE = "mlx90614", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = reader, ""
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, 50_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x5A, 1700, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
def crc8(bs):
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8): c = (c << 1 ^ (7 if c & 128 else 0)) & 255
    return c
def message(rng):
    x = rng.random(); w = rng.randrange(65536)
    if x < .5: return dict(command=rng.choice([6, 7, 8]), write=False, word=rng.randrange(0x27AD, 0x8000))
    if x < .7: return dict(command=rng.choice([4, 5, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x2E, 0x3C, 0x3D, 0x3E, 0x3F]), write=False, word=w)
    if x < .75: return dict(command=0xF0, write=False, word=w & 0xB0)
    if x < .95: return dict(command=rng.choice([0x20, 0x21, 0x22, 0x24]), write=True, word=rng.choice([w, w, 0]))
    return dict(command=0xFF, write=True, word=None)
def wire(m):
    a = [0xB4, m["command"]]; d = [] if m["word"] is None else [m["word"] & 255, m["word"] >> 8]
    if m["write"]: return ["S"] + [("C", b) for b in a + d + [crc8(a + d)]] + ["P"]
    return ["S"] + [("C", b) for b in a] + ["Sr", ("C", 0xB5)] + [("D", b) for b in d + [crc8(a + [0xB5] + d)]] + ["P"]
def meaning(bs):
    """What the reader says at the STOP of a message with these bytes."""
    out = ["PEC ok" if len(bs) > 2 and crc8(bs[:-1]) == bs[-1] else "PEC wrong"]
    if len(bs) == 6 and bs[1] in (6, 7, 8) and bs[2] & 1: k = (bs[3] | bs[4] << 8) * .02; out += ["Temperature: %.2f C" % (k - 273.15), "Temperature: %.2f K" % k]
    return out
def upper(m):
    bs = []
    def f(name, b=None, *_):
        if type(b) is int: bs.append(b)
        return meaning(bs) if name == "P" else []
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
