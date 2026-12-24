"""HDCP over HDMI's DDC wires (I2C), 100 kHz: one message is one whole access to the HDCP port of a TV: a read of one item, or a write of one, HDCP 1.4 and 2.2.

Documents: "HDCP Specification 1.4", 2.6 "HDCP Port" (address, offsets, sizes, the combined-format read, 100 kHz), "HDCP 2.2 on HDMI" (offsets 50 to 80, message
sizes); from general knowledge of them, the offsets agree with sigrok's decoder. That a message is written at 60, polled in RxStatus and read at 80:
https://lore.kernel.org/1544673701-6353-18-git-send-email-ramalingam.c@intel.com/. NXP UM10204 for I2C.

THE MESSAGE. 7-bit address 3A, so 74 to write and 75 to read (all hex).
    read    START  74 offset  repeated START  75  d0 ... dn  STOP          the d come from the TV, dn gets the NACK
    write   START  74 offset  d0 ... dn  STOP                             the d come from the source (the player)
    Reads, offset and bytes:   00 Bksv 5        08 Ri' 2        0A Pj' 1        20 24 28 2C 30 V'H0..V'H4 4 each        40 Bcaps 1        41 Bstatus 2
                               43 KSV FIFO 5 (one device)      50 HDCP2Version 1 (04 or 00)      70 RxStatus 2 (12 bits, low byte first)
                               80 Read_Message 17: AKE_Send_Pairing_Info, 08 and 16 random bytes
    Writes:                    10 Aksv 5        15 Ainfo 1 (00 or 02)        18 An 8
                               60 Write_Message: AKE_Init 12 = 02, 8 random bytes, 02 00 00; or LC_Init 9 = 09 and 8 random bytes
    So 1 to 17 data bytes. A key selection vector (KSV) has 20 ones and 20 zeros. Everything else is random. There is no checksum. (The long messages, like the
    certificate with 534 bytes, and the short Ri' read without an offset, which sigrok doesn't show, are left out.)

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

m = {"write": True/False, "offset": 0..255, "data": [bytes]}. For a read, data is what the TV answers.
TALK    the chip is the source, the controller; class Partner is the TV.
LISTEN  the chip is the TV: acknowledges, and answers a read with m["data"], the contents of that register or its waiting message, which its host gives it before
        the message starts. It answers any offset with those bytes. How many are read is the controller's choice: its NACK ends them.
rx, what the device's host gets: every byte the controller sent, address bytes included, in the order on the wire. The bytes that the device answered are not
        handed back, nor are the acknowledges.
        Examples: read of Ri' -> 74 08 75. Write of Ainfo 02 -> 74 15 02.

sigrok prints the I2C bytes and acknowledges and, at the end, one line that names the item (for RxStatus and Bstatus with their fields)."""
ID, WIRES, IDLE = "hdcp", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},hdcp", "i2c=addr-data:warnings,hdcp=messages:summary:warnings"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
ADDRESS, DELAY, FREE = 0x3A, 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
NAMES = {0x00: "1.4 Bksv - Receiver KSV", 0x08: "1.4 Ri' - Link Verification", 0x0A: "1.4 Pj' - Enhanced Link Verification", 0x10: "1.4 Aksv - Transmitter KSV",
         0x15: "1.4 Ainfo - Transmitter KSV", 0x18: "1.4 An - Session random number", 0x20: "1.4 V'H0", 0x24: "1.4 V'H1", 0x28: "1.4 V'H2", 0x2C: "1.4 V'H3",
         0x30: "1.4 V'H4", 0x40: "1.4 Bcaps", 0x41: "1.4 Bstatus", 0x43: "1.4 KSV FIFO", 0x50: "HDCP2Version", 0x60: "Write_Message", 0x70: "RxStatus", 0x80: "Read_Message"}
def message(rng):
    def r(n): return [rng.randrange(256) for _ in range(n)]
    def ksv(): return list(sum(1 << i for i in rng.sample(range(40), 20)).to_bytes(5, "little"))
    o = rng.choice([0x00, 0x08, 0x0A, 0x10, 0x15, 0x18, 0x20, 0x40, 0x41, 0x43, 0x50, 0x60, 0x60, 0x70, 0x70, 0x80])
    if o == 0x20: o += 4 * rng.randrange(5)
    d = (ksv() if o in (0x00, 0x10, 0x43) else r(8) if o == 0x18 else [rng.choice([0, 2])] if o == 0x15 else [rng.choice([0, 4])] if o == 0x50 else
         rng.choice([[2] + r(8) + [2, 0, 0], [9] + r(8)]) if o == 0x60 else [8] + r(16) if o == 0x80 else [rng.randrange(256), rng.randrange(16)] if o == 0x70 else
         r({0x08: 2, 0x0A: 1, 0x40: 1, 0x41: 2}.get(o, 4)))
    return dict(write=o in (0x10, 0x15, 0x18, 0x60), offset=o, data=d)
def wire(m):
    if m["write"]: return ["S", ("C", 0x74), ("C", m["offset"])] + [("C", b) for b in m["data"]] + ["P"]
    return ["S", ("C", 0x74), ("C", m["offset"]), "Sr", ("C", 0x75)] + [("D", b) for b in m["data"]] + ["P"]
def upper(m):
    """What the hdcp decoder adds in front of the I2C lines of a packet: one line at the first NACK or STOP after the offset (write) or the read address."""
    st = dict(on=False, first=True); d = []; o = m["offset"]
    def f(name, b=None, *_):
        if name == "write" and st["first"]: st.update(first=False, on=m["write"])
        elif name in ("read", "write") and st["on"]: d.append(b)
        elif name == "address" and b & 1: st["on"] = True
        elif name in ("NACK", "P") and st["on"]:
            st["on"] = False; t = NAMES[o]; v = d[0] | d[1] << 8 if len(d) == 2 else 0
            if not d: return [t]
            if o == 0x70: return ["%s, reauth %s, ready %s, length %s" % (t, bool(v & 0x800), bool(v & 0x400), v & 0x3FF)]
            if o == 0x41: return ["%s, %s devices, depth %s, hdmi mode %s" % (t, v & 127, v >> 8 & 7, bool(v & 0x1000))]
            if o in (0x60, 0x80): return ["%s, %s" % (t, {2: "AKE_Init", 8: "AKE_Send_Pairing_Info", 9: "LC_Init"}[d[0]])]
            return ["HDCP2" if d[0] & 4 else "NOT HDCP2"] if o == 0x50 else [t]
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
