"""24xx I2C EEPROM, a 256-byte one (ST M24C02, the same as the common 24C02), I2C at 100 kHz: one message is one whole access: byte write, page write, current address read, random read or sequential read.

Documents: ST M24C02 datasheet (https://www.farnell.com/datasheets/2308217.pdf): device select code, page of 16 bytes, the reads, times at 100 kHz (up to 400 kHz allowed). NXP UM10204 for I2C.

THE MESSAGE. 7-bit address 50 (1010 and the three address pins at 0), so A0 to write and A1 to read (all hex).
    byte write, page write    START  A0  address  d0 .. dn  STOP                          1 to 8 bytes from the controller, all inside one page of 16 (a page write may have up to 16)
    current address read      START  A1  d0  STOP                                         the byte where the memory's own address counter stands
    random, sequential read   START  A0  address  repeated START  A1  d0 .. dn  STOP      1 to 8 bytes from the memory, the last one gets the NACK. Never past FF here
    The first d belongs to that address, each next one to the next. There is no checksum. After a write the memory is busy for some ms; asking it when it is done is not part of the message.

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

m = {"kind": "write", "current" or "read", "addr": 00..FF (of no use in a "current"; 0 there), "data": [1 to 8 bytes, 1 in a "current"]}. For the reads, data is what the memory answers.
TALK    the chip is the controller; class Partner is the memory.
LISTEN  the chip is the memory: acknowledges, and answers a read with m["data"], its contents from the address in question on, which its host gives it before the message starts. How many are read is the controller's choice: its NACK
        ends them.
rx, what the memory's host gets: every byte the controller sent, device select bytes included, in the order on the wire. The bytes that the memory answered are not handed back, nor are the acknowledges.
        Examples: write 45 30 to address 20 -> A0 20 45 30. Read from address 20 -> A0 20 A1. Current address read -> A1.

READER  sigrok prints the I2C bytes and acknowledges, so every byte is compared, and its eeprom24xx part (set to st_m24c02) the device select code, address and data of each access, its kind, and warnings (no reply, page crossed). In a
        current address read it can't know the address and counts from 00."""
ID, WIRES, IDLE = "eeprom24xx", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},eeprom24xx:chip=st_m24c02", "i2c=addr-data:warnings,eeprom24xx"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x50, 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
def message(rng):
    r = rng.randrange; k = rng.random(); a = r(256); some = lambda n: [r(256) for _ in range(n)]; n = rng.randint(1, 8)
    if k < .15: return dict(kind="current", addr=0, data=some(1))
    if rng.random() < .3: n = 1
    if k < .55: return dict(kind="write", addr=a, data=some(min(n, 16 - a % 16)))
    return dict(kind="read", addr=a, data=some(min(n, 256 - a)))
def wire(m):
    if m["kind"] == "current": return ["S", ("C", 0xA1)] + [("D", b) for b in m["data"]] + ["P"]
    if m["kind"] == "write": return ["S", ("C", 0xA0), ("C", m["addr"])] + [("C", b) for b in m["data"]] + ["P"]
    return ["S", ("C", 0xA0), ("C", m["addr"]), "Sr", ("C", 0xA1)] + [("D", b) for b in m["data"]] + ["P"]
def upper(m):
    """What the eeprom24xx decoder adds in front of the I2C lines of a packet."""
    st = dict(first=False, lost=False, again=False); a, d, n = m["addr"], m["data"], len(m["data"])
    word = lambda x: ["Control code bits: " + format(x >> 4, "04b")] + ["Address bit %d: %d" % (i, x >> i + 1 & 1) for i in (2, 1, 0)] + ["R/W bit: " + ("read" if x & 1 else "write"), "Control word"]
    def f(name, b=None, *_):
        first, st["first"] = st["first"], name == "address"
        if name == "address": again, st["again"] = st["again"] and not st["lost"], True; return [] if again else word(b)      # the second one of a read comes with the STOP
        if name == "NACK" and first: st["lost"] = True; return ["Warning: No reply from slave!"]
        if name != "P" or st["lost"]: return []
        out = [] if m["kind"] != "read" else word(0xA1)
        if m["kind"] != "current": out += ["Word address byte: %02X" % a, "Word address"]
        out += ["Data byte %02X: %02X" % (a + i, x) for i, x in enumerate(d)] + ["Data"]
        if m["kind"] == "current": return out + ["Current address read: %02X" % d[0]]
        what = ["Byte write", "Page write"] if m["kind"] == "write" else ["Random access read", "Sequential random read"]
        return out + ["%s (addr=%02X, %d byte%s): %s" % (what[n > 1], a, n, "s" * (n > 1), " ".join("%02X" % x for x in d))]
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
