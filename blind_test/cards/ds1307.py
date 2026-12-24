"""Dallas/Maxim DS1307 real-time clock on I2C, 100 kHz: one message is one read or one write of 1 to 8 of its registers or RAM bytes, mostly the whole time and date.

Documents: DS1307 datasheet (https://ece-classes.usc.edu/ee459/library/datasheets/DS1307.pdf): slave address, registers, sequences, timing (100 kHz at most). NXP UM10204 for I2C.

THE MESSAGE. 7-bit address 68, so D0 to write and D1 to read (all hex).
    read    START  D0  register  repeated START  D1  d0 .. dn  STOP          the d come from the clock chip, the last one gets the NACK
    write   START  D0  register  d0 .. dn  STOP                              the d come from the controller
    The first d belongs to that register, each next one to the next register. Never past 3F here (the chip would go on at 00). Half of the messages are 7 or 8 registers from 00 on (time and date, maybe control); the others start
    anywhere, 1 to 8 registers.
    00 seconds, bit 7 = CH clock halt     01 minutes     02 hours: bit 6 = 1: 12-hour mode, bit 5 = PM, bits 4..0 = 1 to 12; bit 6 = 0: bits 5..0 = 0 to 23     03 day of the week, 1 to 7     04 date     05 month     06 year
    07 control: bit 7 OUT, bit 4 SQWE, bits 1..0 rate     08 to 3F RAM, any byte.      Time and date are BCD, unused bits are 0.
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
TIMING, 100 kHz standard mode (UM10204, and the same in the DS1307 datasheet)
    scl period 10 to 12 us when talking (12 us, because the run has room for no slower clock), low at least 4.7 us, high at least 4.0 us
    START: sda low 4.0 us or more before scl falls. Repeated START: scl high 4.7 us or more before sda falls. STOP: scl high 4.7 us or more before sda rises
    controller's sda: steady 250 ns or more before scl rises; changes 300 ns or more after scl falls
    device's sda (acknowledge and read bits): changes 0.3 to 3.45 us after scl falls
    The card's own signal: low 5.3 us, high 4.9 us, sda 0.6 us after the fall; START, repeated START and STOP wait 4.9 us each.
Nobody stretches the clock: the card's device doesn't, and a listening chip must not touch scl.

m = {"write": True/False, "reg": 0..3F, "data": [1 to 8 bytes]}. For a read, data is what the clock chip answers.
TALK    the chip is the controller; class Partner is the clock chip.
LISTEN  the chip is the clock chip: acknowledges, and answers a read with m["data"], the contents of its registers from that one on, which its host gives it before the message starts. How many are
        read is the controller's choice: its NACK ends them.
rx, what the clock chip's host gets: every byte the controller sent, address bytes included, in the order on the wire. The bytes that the clock chip answered are not handed back, nor are the acknowledges.
        Examples: read of the time, 7 registers -> D0 00 D1. Write 45 seconds and 30 minutes -> D0 00 45 30.

READER  sigrok prints the I2C bytes and acknowledges, so every byte is compared, and its ds1307 part each register with its name and value, and at the STOP a date and time, in which a part that was not in this message is -1 (and the
        weekday then Friday). It calls unused bits reserved. It leaves out AM and PM in the date line."""
ID, WIRES, IDLE = "ds1307", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},ds1307", "i2c=addr-data:warnings,ds1307"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x68, 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
def message(rng):
    r = rng.randrange; bcd = lambda lo, hi: (lambda v: v // 10 << 4 | v % 10)(rng.randint(lo, hi)); one = lambda p: rng.random() < p
    hour = 0x40 | r(2) << 5 | bcd(1, 12) if one(.4) else bcd(0, 23)
    reg = [one(.2) << 7 | bcd(0, 59), bcd(0, 59), hour, rng.randint(1, 7), bcd(1, 31), bcd(1, 12), bcd(0, 99), r(2) << 7 | r(2) << 4 | r(4)] + [r(256) for _ in range(56)]
    g, n = 0, rng.choice([7, 7, 8])
    if one(.5): g = r(64) if one(.5) else r(9); n = rng.randint(1, min(8, 64 - g))
    return dict(write=one(.5), reg=g, data=reg[g:g + n])
def wire(m):
    if m["write"]: return ["S", ("C", 0xD0), ("C", m["reg"])] + [("C", b) for b in m["data"]] + ["P"]
    return ["S", ("C", 0xD0), ("C", m["reg"]), "Sr", ("C", 0xD1)] + [("D", b) for b in m["data"]] + ["P"]
WEEK = "Sunday Monday Tuesday Wednesday Thursday Friday Saturday".split()
def words(g, b, now):
    """What the decoder says about register g holding b; now collects the parts of the date."""
    def part(mask, key, name): now[key] = (b & mask) // 16 * 10 + (b & mask) % 16; return ["%s: %d" % (name, now[key])]
    R = ["Reserved bit"]
    if g == 0: return ["Seconds", "Clock halt: %d" % (b >> 7)] + part(127, "S", "Second")
    if g == 1: return ["Minutes"] + R + part(127, "M", "Minute")
    if g == 2: return ["Hours"] + R + (["12-hour mode", "PM" if b & 32 else "AM"] + part(31, "h", "Hour") if b & 64 else ["24-hour mode"] + part(63, "h", "Hour"))
    if g == 3: now["w"] = b & 7; return ["Day of week"] + R * 5 + ["Weekday: " + WEEK[now["w"] - 1]]
    if g == 4: return ["Date"] + R * 2 + part(63, "d", "Date")
    if g == 5: return ["Month"] + R * 3 + part(31, "m", "Month")
    if g == 6: out = ["Year"] + part(255, "y", "Year"); now["y"] += 2000; return out
    if g == 7: return ["Control"] + R * 4 + ["Output control: %d" % (b >> 7), "Square wave output: %sabled" % ["dis", "en"][b >> 4 & 1], "Square wave output rate: %sHz" % [1, 4096, 8192, 32768][b & 3]]
    return ["RAM", "SRAM: 0x%02X" % b]
def upper(m):
    """What the ds1307 decoder adds in front of the I2C lines of a packet."""
    reg, now, way = [None], dict.fromkeys("wdmyhMS", -1), "Written" if m["write"] else "Read"
    def f(name, b=None, *_):
        if name == "P": return ["%s date/time: %s, %02d.%02d.%4d %02d:%02d:%02d" % (way, WEEK[now["w"] - 1], *(now[k] for k in "dmyhMS"))]
        if name not in ("read", "write"): return []
        if reg[0] is None: reg[0] = b; return []
        reg[0] += 1; return words(reg[0] - 1, b, now)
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
