"""EDID, the data block in which a monitor describes itself, read over the DDC wires of its VGA, DVI or HDMI plug (I2C, 100 kHz): one message is one read of the whole block, 128 bytes.

Documents: VESA E-EDID standard, release A (EDID 1.3) and VESA E-DDC, from general knowledge, checked against sigrok's edid decoder: address 50, the block's layout and checksum, 100 kHz. NXP UM10204 for I2C.

THE MESSAGE. 7-bit address 50, so A0 to write and A1 to read (all hex).
    START  A0  00  repeated START  A1  d0 .. d127  STOP          00 = start at byte 0. The d come from the monitor, the last one gets the NACK. This is how a graphics card reads it; nothing is ever written to a monitor.
    Bytes of the block:  0-7 always 00 FF FF FF FF FF FF 00     8-17 maker, product, serial number, week and year     18-19 version 1.3     20-24 input, size, gamma, features     25-34 colours     35-37 established timings
        38-53 eight standard timings     54-125 four descriptors of 18 bytes: first the preferred picture timing, then name, limits, serial number, text or another timing     126 number of further blocks (0 here)
        127 checksum: the sum of all 128 bytes is 0 modulo 256
    Everything but the fixed parts is random within its meaning.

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

m = {"data": [128 bytes]}, the monitor's block, checksum included.
TALK    the chip is the graphics card (controller); class Partner is the monitor. It must read exactly 128 bytes.
LISTEN  the chip is the monitor: acknowledges, and answers with m["data"]. Its host has the block before the message starts (a monitor keeps it in a small EEPROM). The controller's NACK ends the read.
rx, what the monitor's host gets: every byte the controller sent, address bytes included, in the order on the wire: always A0 00 A1. The bytes that the monitor answered are not handed back, nor are the acknowledges.

READER  sigrok prints the I2C bytes and acknowledges, so every byte is compared, and its edid part says in words what the block means and whether the checksum is right. Two slips of that decoder are in the expected lines, they
        concern its words only: it drops the lowest two bits of the green and white colour points, and shows only one of the two bits of the analog signal level."""
ID, WIRES, IDLE = "edid", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda},edid", "i2c=addr-data:warnings,edid"
LIMITS = [("scl", 0, 4700, None), ("scl", 1, 4000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["scl", "sda"]
LISTENER_DRIVES = ["sda"]
DELAY, FREE = 300, (4700, 10_000, 20_000)      # FREE: the wait between STOP and START in ns; not used here, one message has one STOP
HEADER = [0] + [255] * 6 + [0]
def message(rng):
    r = rng.randrange; i = rng.randint; low = lambda n: [r(256) for _ in range(n)]; n = [i(1, 26) for _ in range(3)]
    def timing():
        ha, hb, va, vb, ho, hs, vo, vs, w, h = i(640, 1920), i(80, 700), i(480, 1200), i(10, 90), i(8, 300), i(16, 200), i(1, 20), i(2, 12), i(200, 700), i(150, 450); c = i(2500, 16500)
        return [c & 255, c >> 8, ha & 255, hb & 255, ha >> 8 << 4 | hb >> 8, va & 255, vb & 255, va >> 8 << 4 | vb >> 8, ho & 255, hs & 255, vo << 4 & 240 | vs & 15, ho >> 8 << 6 | hs >> 8 << 4 | vo >> 4 << 2 | vs >> 4, w & 255, h & 255, w >> 8 << 4 | h >> 8, 0, 0, 0x18 | r(4) << 1]
    def text(tag):
        t = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ0123456789") for _ in range(i(4, 13))); return [0, 0, 0, tag, 0] + list((t + "\n" * (len(t) < 13)).ljust(13).encode())
    limits = [0, 0, 0, 0xFD, 0, i(40, 60), i(61, 160), i(24, 31), i(60, 130), i(8, 30), 0, 10] + [32] * 6
    more = [text(0xFC), limits, rng.choice([lambda: text(0xFF), lambda: text(0xFE), timing])()]; rng.shuffle(more)
    std = [x for k in range(8) for x in ([i(1, 255), i(2, 255)] if rng.random() < .6 else [1, 1])]
    d = HEADER + [n[0] << 2 | n[1] >> 3, n[1] << 5 & 255 | n[2]] + low(6) + [i(1, 53), i(8, 36)] + [1, 3] + [rng.choice([128, 129, r(8) << 4 | i(1, 15)]), i(20, 80), i(15, 50), i(80, 160), r(8) << 5 | r(3) << 3 | r(2) << 2 | 2 | r(2)] + low(10)
    d += low(2) + [r(2) << 7] + std + timing() + sum(more, []) + [0]; return dict(data=d + [-sum(d) & 255])
def wire(m): return ["S", ("C", 0xA0), ("C", 0), "Sr", ("C", 0xA1)] + [("D", b) for b in m["data"]] + ["P"]
MODES = "720x400@70Hz 720x400@88Hz 640x480@60Hz 640x480@67Hz 640x480@72Hz 640x480@75Hz 800x600@56Hz 800x600@60Hz 800x600@72Hz 800x600@75Hz 832x624@75Hz 1024x768@87Hz(i) 1024x768@60Hz 1024x768@70Hz 1024x768@75Hz 1280x1024@75Hz 1152x870@75Hz".split()
def words(d):
    """What the edid decoder says, by the number of bytes read so far."""
    say = {8: ["Header", "Header pattern"], 20: ["EDID Version", "Version %d" % d[18], "Revision %d" % d[19]], 127: ["Extensions present: %d" % d[126]], 128: ["Checksum: %d (%s)" % (d[127], "WRONG!" if sum(d) % 256 else "OK")]}
    v = "".join(chr(64 + ((d[8] << 8 | d[9]) >> k & 31)) for k in (10, 5, 0)); s = bytes(d[15:11:-1]).decode("latin-1")
    say[18] = [v, "Product 0x%02x%02x" % (d[11], d[10]), "Serial " + (s if all(c.isalnum() for c in s) else str(int.from_bytes(bytes(d[12:16]), "little"))), "Manufactured week %d, %d" % (d[16], 1990 + d[17]), "Vendor/product"]
    b = ["Basic display"]; x, f = d[20], d[24]
    if x & 128: b += ["Video input: VESA DFP 1."]
    else:
        b += ["Signal level standard: %02x" % (x >> 5 & 1)] + ["Blank-to-black setup expected"] * (x >> 4 & 1)
        b += ["Supported syncs: " + ", ".join(t for k, t in ((8, "separate syncs"), (4, "composite syncs"), (2, "sync on green"), (1, "Vsync serration required")) if x & k)]
    b += ["Physical size: %dx%dcm" % (d[21], d[22]), "Gamma: %.2f" % ((d[23] + 100) / 100)]; p = ", ".join(t for k, t in ((128, "standby"), (64, "suspend"), (32, "active off")) if f & k)
    say[25] = b + ["DPMS support: " + p] * bool(p) + ["Display type: " + ["Monochrome", "RGB color", "non-RGB multicolor"][f >> 3 & 3]] + ["Color space: standard sRGB"] * (f >> 2 & 1) + ["Generalized timing formula: %ssupported" % ["not ", ""][f & 1]]
    c = lambda name, a, lo, hi: "Chromacity %s: X %.3f, Y %.3f" % (name, (d[a] * 4 + lo) / 1024, (d[a + 1] * 4 + hi) / 1024)
    say[35] = ["Color characteristics", c("red", 27, d[25] >> 6, d[25] >> 4 & 3), c("green", 29, 0, 0), c("blue", 31, d[26] >> 6, d[26] >> 4 & 3), c("white", 33, 0, 0)]
    e = d[35] << 9 | d[36] << 1 | d[37] >> 7; say[38] = ["Established timings"] + ["Supported established modes: " + ", ".join(t for k, t in enumerate(MODES) if e >> 16 - k & 1)] * (e > 0); st = []
    for k in range(38, 54, 2):
        if d[k:k + 2] != [1, 1]: w = (d[k] + 31) * 8; a, z = ((16, 10), (4, 3), (5, 4), (16, 9))[d[k + 1] >> 6]; st.append("%dx%d@%dHz" % (w, w / a * z, (d[k + 1] & 63) + 60))
    say[54] = ["Standard timings"] + ["Supported standard modes: " + ", ".join(st)] * bool(st); say[126] = []
    for k in range(54, 126, 18):
        q = d[k:k + 18]; o = say[126]
        if q[0] or q[1]:
            pn = lambda bit: "positive" if q[17] & bit else "negative"
            o += [("Preferred" if k == 54 and f & 2 else "Detailed") + " timing descriptor", "Pixel clock: %.2f MHz" % ((q[1] << 8 | q[0]) / 100), "Horizontal active: %d, blanking: %d" % (q[4] >> 4 << 8 | q[2], (q[4] & 15) << 8 | q[3]),
                  "Vertical active: %d, blanking: %d" % (q[7] >> 4 << 8 | q[5], (q[7] & 15) << 8 | q[6]), "Horizontal sync offset: %d, pulse width: %d, Vertical sync offset: %d, pulse width: %d" % (
                  q[11] >> 6 << 8 | q[8], (q[11] >> 4 & 3) << 8 | q[9], (q[11] >> 2 & 3) << 4 | q[10] >> 4, (q[11] & 3) << 4 | q[10] & 15), "Physical size: %dx%dmm" % (q[14] >> 4 << 8 | q[12], (q[14] & 15) << 8 | q[13]),
                  "Horizontal border: %d pixels" % q[15], "Vertical border: %d lines" % q[16], "Flags: sync type digital separate (Vsync polarity %s, Hsync polarity %s)" % (pn(4), pn(2))]; continue
        o += ["Flag", "Flag (reserved)", "Tag: %X" % q[3], "Flag", {0xFF: "Serial number", 0xFE: "Text", 0xFC: "Monitor name", 0xFD: "Monitor range limits"}[q[3]]]
        o += [bytes(q[5:]).decode().strip()] if q[3] != 0xFD else ["Minimum vertical rate: %dHz" % q[5], "Maximum vertical rate: %dHz" % q[6], "Minimum horizontal rate: %dkHz" % q[7], "Maximum horizontal rate: %dkHz" % q[8], "Maximum pixel clock: %dMHz" % (q[9] * 10),
              "Secondary timing formula unsupported", "Padding"]
    return say
def upper(m):
    """What the edid decoder adds in front of the I2C lines of a packet. Without a monitor every byte reads FF and it finds no header."""
    say, n = words(m["data"]), [0, True]
    def f(name, b=None, way="", *_):
        if name == "address": return ["EDID"] if way == "Read" else []
        if name == "write": return ["Offset: %d" % b]
        if name != "read": return []
        n[0] += 1; n[1] &= n[0] > 1 or b == 0; return say.get(n[0], []) if n[1] else []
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
                if s.first and s.byte >> 1 != 0x50: s.on = False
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
