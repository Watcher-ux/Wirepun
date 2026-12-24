"""USB at low speed, 1.5 Mbit/s: one message is one whole request between a host and a device (a mouse, a keyboard), with all its packets and handshakes: an interrupt transfer or a control transfer.

Documents: Universal Serial Bus Specification 2.0, chapters 7.1 (signals, times), 8 (packets) and 9 (requests), and the HID class, from general knowledge; sigrok's three usb decoders agree with it on every packet.

WIRES  dp (D+) and dm (D-), one pair, both ways; only one side drives at a time.
    J = dp 0, dm 1         K = dp 1, dm 0         SE0 = both 0         at rest: J at the start; between packets nobody drives
    On a real cable resistors pull the undriven pair to J (dm up, dp down). THIS BENCH HAS PULL-UPS ONLY: when nobody drives, both wires read 1. That state between packets means "idle", just like J, and sigrok takes it so.
    Whoever sends drives both wires from the first K on (or first J, at least one bit long) to the end of the J after the packet, then lets go of both.
PACKET  SYNC, packet identifier (PID), fields, end.
    One bit is 666.7 ns. Code NRZI: 0 = change between J and K, 1 = no change. After six 1s in a row, counted from the SYNC on, an extra 0 is put in (also after the last bit of the packet); the receiver drops it.
    SYNC      the bits 0 0 0 0 0 0 0 1, so K J K J K J K K; starts from idle
    then all bytes least significant bit first:
        SETUP 2D, IN 69, OUT E1       2 bytes: device address in bits 0-6, endpoint in bits 7-10, CRC5 in bits 11-15 (low byte first)
        DATA0 C3, DATA1 4B            0 to 8 bytes, then CRC16, low byte first
        ACK D2                        nothing
    end       SE0 for 2 bits, then J for 1 bit, then let go
    CRC5   over the 11 bits of address and endpoint, bit 0 first: start 1F; per bit: if (crc ^ bit) & 1, crc = (crc >> 1) ^ 14, else crc >> 1; invert the 5 bits at the end.
    CRC16  over the data bytes: start FFFF; per bit, least significant first: if (crc ^ bit) & 1, crc = (crc >> 1) ^ A001, else crc >> 1; invert at the end. No data gives 0000.
    Example: IN to address 5, endpoint 1: 69 85 60 (CRC5 = 0C). DATA1 with 01 02: 4B 01 02 7E 1E.
MESSAGE, one of four kinds; > from the host, < from the device
    interrupt   > IN     < DATA0 or DATA1, 1 to 8 bytes     > ACK                                                             (endpoint 1 or 2: a mouse's or keyboard's report)
    read        > SETUP  > DATA0, 8 setup bytes     < ACK          > IN   < DATA1, 1 to 8 bytes  > ACK          > OUT  > DATA1, empty  < ACK        (endpoint 0)
    write       > SETUP  > DATA0, 8 setup bytes     < ACK          > OUT  > DATA1, 1 to 8 bytes  < ACK          > IN   < DATA1, empty  > ACK        (endpoint 0)
    no data     > SETUP  > DATA0, 8 setup bytes     < ACK          > IN   < DATA1, empty         > ACK                                              (endpoint 0)
    Setup bytes: type, request, value (2), index (2), length (2), low bytes first: ordinary requests of the standard and of HID devices, like get descriptor, set address, set configuration, set report.
    The device always answers at once: "not yet" (NAK), errors and requests with more than one data packet are left out.
TIMES, counted from the end of the SE0 of the packet before to the first K
    the device's answer                                                     2 to 6.5 bit times (1.33 to 4.33 us); the card's device takes 4
    host: DATA after its SETUP or OUT, and ACK after the device's DATA      2 to 7.5 bit times (1.33 to 5 us); the card's device gives up after 16 and answers no more
    host: from one of the three groups above to the next                    at least 2 bit times, at most 20 us here
    bit length 1.5 % either way, every level at least 0.95 bits, SE0 1.25 to 1.5 us
    In listening the host's signal is fixed: DATA 3 bit times after its token, ACK 9 bit times after the end of its own IN plus the length of the device's packet, so it keeps the times above whenever the device keeps its own.

m = {"kind": "interrupt" / "read" / "write" / "none", "addr": 1..127, "ep": endpoint, "toggle": 0 or 1 (the interrupt's DATA0 or DATA1), "setup": [8 bytes] or [], "data": [bytes]}. data comes from the device in interrupt and read, from the host
    in write; it is [] in none.
TALK    the chip is the host; class Partner is the device.
LISTEN  the chip is the device: it takes in the host's packets, gives its ACKs, and sends m["data"] where it is asked for them, or the empty DATA1. Every packet is for its address. Its host gives it beforehand what the device knows: kind of
    request to be answered, data and toggle; in a real device, the software gets ready the answer to a read only after it has seen the setup bytes and says "not yet" until then.
rx, what the device's host gets: from every packet of the host in order, the PID and what follows it, without the CRC16 of the DATA packets, which the device checks. Tokens are 3 bytes, with address, endpoint and CRC5 as they are on the wire. No
    SYNC, no stuffed bits, nothing of the device's own packets.
    Example: the interrupt transfer above gives 69 85 60 D2.
READER  sigrok's usb_signalling decoder complains of stuffing and end errors, usb_packet prints every field of every packet and whether each CRC is right, usb_request sums up the request: setup bytes, data, handshake; it calls an interrupt
    transfer "BULK". It prints an error if a packet is missing or out of order."""
ID, WIRES, IDLE = "usb_request", ["dp", "dm"], {"dp": 0, "dm": 1}
STACK = "usb_signalling:dp={dp}:dm={dm}:signalling=low-speed,usb_packet:signalling=low-speed,usb_request"
SHOW = "usb_signalling=error:reset,usb_packet=fields:packet-invalid,usb_request"
BIT = 1e9 / 1.5e6
LIMITS = [("dp", None, BIT * .95, None), ("dm", None, BIT * .95, None)]
CLOCK_ERROR = 0.005                                       # hosts are more exact than devices
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["dp", "dm"]
OUT, IN, SETUP, DATA0, DATA1, ACK = 0xE1, 0x69, 0x2D, 0xC3, 0x4B, 0xD2
NAMES = {OUT: "OUT", IN: "IN", SETUP: "SETUP", DATA0: "DATA0", DATA1: "DATA1", ACK: "ACK"}
def message(rng):
    r = rng.randrange; k = rng.random(); n = rng.randint(1, 8); some = lambda n: [rng.choice([r(256), r(256), r(256), 0, 255]) for _ in range(n)]
    m = dict(kind="interrupt", addr=rng.randint(1, 127), ep=rng.choice([1, 1, 2]), toggle=r(2), setup=[], data=some(n))
    if k < .35: return m
    m.update(ep=0, toggle=1, kind="read" if k < .6 else "write" if k < .8 else "none")
    if m["kind"] == "read": s = rng.choice([[0x80, 6, 0, 1, 0, 0, 8], [0x80, 6, r(4), 3, 9, 4, n], [0x80, 0, 0, 0, 0, 0, 2], [0x80, 8, 0, 0, 0, 0, 1], [0xA1, 1, r(256), rng.randint(1, 3), r(2), 0, n], [0xA1, 3, 0, 0, r(2), 0, 1]])
    elif m["kind"] == "write": s = [0x21, 9, r(256), rng.randint(2, 3), r(2), 0, n]
    else: s = rng.choice([[0, 5, rng.randint(1, 127), 0, 0, 0, 0], [0, 9, r(3), 0, 0, 0, 0], [0x21, 10, r(4), r(256), r(2), 0, 0], [0x21, 11, r(2), 0, r(2), 0, 0], [2, 1, 0, 0, 0x81, 0, 0]])
    m.update(setup=s + [0], data=some(s[6])); return m
def crc5(v):
    c = 31
    for i in range(11): c = c >> 1 ^ (0x14 if (c ^ v >> i) & 1 else 0)
    return c ^ 31
def crc16(data):
    c = 0xFFFF
    for b in data:
        for i in range(8): c = c >> 1 ^ (0xA001 if (c ^ b >> i) & 1 else 0)
    return c ^ 0xFFFF
def packets(m):
    """[(">" from the host or "<" from the device, [PID and what follows, CRCs included])], in order"""
    def token(pid): v = m["addr"] | m["ep"] << 7; v |= crc5(v) << 11; return (">", [pid, v & 255, v >> 8])
    def data(who, pid, d): c = crc16(d); return (who, [pid] + d + [c & 255, c >> 8])
    if m["kind"] == "interrupt": return [token(IN), data("<", DATA1 if m["toggle"] else DATA0, m["data"]), (">", [ACK])]
    p = [token(SETUP), data(">", DATA0, m["setup"]), ("<", [ACK])]
    if m["kind"] == "read": p += [token(IN), data("<", DATA1, m["data"]), (">", [ACK]), token(OUT), data(">", DATA1, []), ("<", [ACK])]
    if m["kind"] == "write": p += [token(OUT), data(">", DATA1, m["data"]), ("<", [ACK])]
    if m["kind"] != "read": p += [token(IN), data("<", DATA1, []), (">", [ACK])]
    return p
def bits(m): return 8 * sum(len(b) for _, b in packets(m))
def rx(m): return [x for who, b in packets(m) if who == ">" for x in (b[:-2] if b[0] in (DATA0, DATA1) else b)]
def fields(b):
    out = ["SYNC: 00000001", "PID: " + NAMES[b[0]]]
    if b[0] in (OUT, IN, SETUP): out += ["Address: %d" % (b[1] & 127), "Endpoint: %d" % (b[1] >> 7 | (b[2] & 7) << 1), "CRC5: 0x%02X" % (b[2] >> 3)]
    if b[0] in (DATA0, DATA1): out += ["Databyte: %02X" % x for x in b[1:-2]] + ["CRC16: 0x%04X" % (b[-1] << 8 | b[-2])]
    return out
def lines(m):
    hx = lambda b: "[" + "".join(" %02X" % x for x in b) + " ]"
    return [x for _, b in packets(m) for x in fields(b)] + [("BULK in: " if m["kind"] == "interrupt" else "SETUP in: " if m["kind"] == "read" else "SETUP out: ") + (hx(m["setup"]) if m["setup"] else "") + hx(m["data"]) + " : ACK"]
def lines_alone(m):
    """Without a device: the packets of the host only. sigrok misses the first ACK and complains of each packet until the next one comes."""
    if m["kind"] == "interrupt": return [x for who, b in packets(m) if who == ">" for x in fields(b)] + ["BULK in: [ ] : ACK"]
    out, state = [], "IDLE"
    for who, b in packets(m):
        if who == "<": continue
        out += fields(b); token = b[0] in (OUT, IN, SETUP)
        if b[0] == ACK: state = "IDLE"
        elif state == ("IDLE" if token else "TOKEN RECEIVED"): state = "TOKEN RECEIVED" if token else "DATA RECEIVED"
        else: out.append("ERR: received %s token in state %s" % (NAMES[b[0]], state))
    return out
J, K, SE0 = {"dp": 0, "dm": 1}, {"dp": 1, "dm": 0}, {"dp": 0, "dm": 0}
def wave(b):
    """[(bit times after the packet's start, levels)] of one packet up to the letting go, and the time of the end of its SE0"""
    raw, ones, now, out = [], 0, 0, []
    for x in [0x80] + b:
        for i in range(8):
            v = x >> i & 1; raw.append(v); ones = ones + 1 if v else 0
            if ones == 6: raw.append(0); ones = 0
    for i, v in enumerate(raw):
        if not v: now ^= 1; out.append((i, K if now else J))
    n = len(raw); return out + [(n, SE0), (n + 2, J), (n + 3, {"dp": None, "dm": None})], n + 2
def duration(m): p = packets(m); return BIT * sum(wave(b)[1] + 9 for _, b in p) + 20_000 * sum(b[0] in (OUT, IN, SETUP) for _, b in p) + 40_000
class Partner:
    """The device. It reads every packet on the pair; as long as they come as they should, it sends its own 4 bit times after the end of the SE0. What came wrong or too late gets no answer, and nothing after it."""
    def __init__(s, m): s.todo, s.log, s.end = packets(m), [], None
    def see(s, ns, w):
        x = (w["dp"], w["dm"]); s.log = s.log or [(ns, (0, 1))]
        if x == s.log[-1][1]: return []
        s.log.append((ns, x)); old = s.log[-2]
        if old[1] != (0, 0) or ns - old[0] < BIT: return []
        ev = [e for e, f in zip(s.log, s.log[1:]) if f[0] - e[0] > BIT / 4 and e[1] in ((0, 1), (1, 0))]; s.log = s.log[-1:]        # the Js and Ks of the packet, passing states left out
        while ev and ev[0][1] == (0, 1): ev.pop(0)
        if not ev or not s.todo: return []
        raw, start = [], ev[0][0]
        for (t, _), u in zip(ev, [e[0] for e in ev[1:]] + [old[0]]): raw += [0] + [1] * (round((u - t) / BIT) - 1)
        got, ones = [], 0
        for v in raw:
            if ones < 6: got.append(v)
            ones = ones + 1 if v and ones < 6 else 0
        b = [sum(v << i for i, v in enumerate(got[k:k + 8])) for k in range(0, len(got), 8)]; who, want = s.todo.pop(0)
        late = s.end is not None and want[0] in (DATA0, DATA1, ACK) and not 1.5 < (start - s.end) / BIT < 16; s.end = ns
        if b != [0x80] + want or late or not 1.5 < (ns - old[0]) / BIT < 3: s.todo = []
        if not s.todo or s.todo[0][0] == ">": return []
        return [((4 + i) * BIT, lv) for i, lv in wave(s.todo[0][1])[0]]
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The host's packets. Where the device sends, nobody drives here."""
    t, out, p = 8., [], packets(m)
    for i, (who, b) in enumerate(p):
        w, n = wave(b)
        if who == ">": out += [((t + k) * BIT, lv) for k, lv in w]
        t += n; after = p[i + 1] if i + 1 < len(p) else None
        if after: t += 5 if after[0] == "<" else 4 if who == "<" and after[1][0] == ACK else 3 if after[1][0] in (DATA0, DATA1) else 10
    return out
