"""NXP PCA9571, 8 output pins on I2C, 100 kHz: one message is one write of 1 to 4 bytes to the outputs, or one read of 1 or 2 bytes from them.

Document: PCA9571 datasheet (https://datasheet.chipsmall.com/PCA9571GUX/580493.pdf): address, write, read, several bytes in one transaction, outputs FF after power-on, 100 kHz, 400 kHz and 1 MHz. NXP UM10204 for I2C.
The datasheet writes the address as 4A, with the read/write bit; sigrok as 25, without it: the same.

THE MESSAGE. 7-bit address 25, so 4A to write and 4B to read (all hex). The device has no registers to choose from.
    write   START  4A  d0 .. dn  STOP      the d come from the controller; each one is put on the outputs P7 .. P0 after its acknowledge (bit 7 = P7), 1 = high
    read    START  4B  d0 .. dn  STOP      the d come from the device: the state of its outputs, so every byte of one read is the same. The last one gets the NACK
    There is no checksum.

THE WIRES (the same as in the other I2C cards)
    scl    clock, from the controller only. Open drain: pull low or let go, a pull-up makes the 1. Rests let go.
    sda    data, both ways. Open drain too, rests let go.
Bytes go most significant bit first, 9 clocks each: 8 bits, then the acknowledge (ACK = 0, NACK = 1), given by the side that RECEIVED the byte.
    START            sda falls while scl is 1; scl falls after that
    bits             sda changes only while scl is 0 and is taken while scl is 1 (sigrok: at the rising edge)
    STOP             sda pulled low while scl is 0, scl goes to 1, then sda is let go with scl at 1
    address byte     the first one after each START: 7-bit address, then 0 = the controller will write, 1 = it will read
    written bytes    from the controller; the device pulls sda low for the 9th clock of each (address bytes included) and lets go after it
    read bytes       from the device; the controller lets go of sda for the 8 bits, then acknowledges each byte except the last, which gets a NACK (let go).
                     After the NACK the device keeps off sda, so that the controller can make the STOP
TIMING, 100 kHz standard mode (UM10204)
    scl period 10 to 12 us when talking (12 us, because the run has room for no slower clock), low at least 4.7 us, high at least 4.0 us
    START: sda low 4.0 us or more before scl falls. STOP: scl high 4.0 us or more before sda rises
    controller's sda: steady 250 ns or more before scl rises; changes 300 ns or more after scl falls
    device's sda (acknowledge and read bits): changes 0.3 to 3.45 us after scl falls
    The card's own signal: low 5.3 us, high 4.9 us, sda 0.6 us after the fall; START and STOP wait 4.9 us each.
Nobody stretches the clock: the card's device doesn't, and a listening chip must not touch scl.

m = {"write": True/False, "data": [bytes]}. For a read, data is what the device answers.
TALK    the chip is the controller; class Partner is the PCA9571.
LISTEN  the chip is the PCA9571: acknowledges, and answers a read with m["data"], the state of its outputs, which its host gives it before the message starts. How many are read is the controller's choice: its NACK ends them.
rx, what the device's host gets: every byte the controller sent, address byte included, in the order on the wire. The bytes that the device answered are not handed back, nor are the acknowledges.
        Examples: write 0F, then F0 -> 4A 0F F0. A read -> 4B.

READER  sigrok prints the I2C bytes and acknowledges, so every byte is compared, and its pca9571 part the outputs set or read. As it knows nothing of earlier messages, it believes that the outputs are still FF and warns in a read when they
        aren't; that warning is expected and is no error."""
ID, WIRES, IDLE = "pca9571", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},pca9571", "i2c=addr-data:warnings,pca9571=value:warning"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x25, 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
def message(rng):
    if rng.random() < .5: return dict(write=True, data=[rng.randrange(256) for _ in range(rng.randint(1, 4))])
    return dict(write=False, data=[255 if rng.random() < .1 else rng.randrange(256)] * rng.randint(1, 2))
def wire(m): return ["S", ("C", 0x4A if m["write"] else 0x4B)] + [("C" if m["write"] else "D", b) for b in m["data"]] + ["P"]
def upper(m):
    """What the pca9571 decoder adds in front of the I2C lines of a packet. After a NACK it takes nothing more."""
    on = [True]
    def f(name, b=None, *_):
        if name == "NACK": on[0] = False
        if not on[0] or name not in ("read", "write"): return []
        if name == "write": return ["Outputs set: %02X" % b]
        return (["Warning: read value and last write value (FF) are different"] if b != 255 else []) + ["Outputs read: %02X" % b]
    return f
# ---- I2C, word for word the same as in the cards mxc6225xu, nunchuk, hdcp, xfp and mlx90614 ----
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
