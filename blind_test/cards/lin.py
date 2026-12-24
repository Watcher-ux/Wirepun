"""LIN 2.x bus at 19200 baud: one message is one whole frame: break, sync byte, protected identifier, then 1 to 8 data bytes and the checksum, from the master itself or from a slave.

Document: LIN Specification Package 2.2A (https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/16-bit/18786/3/LIN_Specification_Package_2.2A.pdf): break, header, parity, checksum, lengths of a frame. General knowledge: 19200 baud
as the usual speed, the clock tolerance (2 % between master and slave).

WIRE  rx (sigrok's name): the LIN bus as a logic level. Open drain with a pull-up: every node only pulls low (0, "dominant") or lets go (1, "recessive"). Rests let go.
A BIT is 52.08 us. Allowed: each level at least 0.97 bits, never low for more than 26 bits; the other side's clock may differ by 2 %.
A BYTE is a start bit 0, 8 data bits least significant first, a stop bit 1.

FRAME
    break       at least 13 bits low (nominal 13), then at least 1 bit high (nominal 1). The reader is content with 10 bits; the card's slave isn't. Only the master sends it
    sync        the byte 55, from the master
    PID         protected identifier, from the master: bits 5..0 the ID, bit 6 = P0 = ID0 ^ ID1 ^ ID2 ^ ID4, bit 7 = P1 = NOT (ID1 ^ ID3 ^ ID4 ^ ID5)
    data        1 to 8 bytes, from the frame's publisher
    checksum    1 byte, from the publisher: add up the bytes, 255 is taken off each time the sum passes 255 (carry added back), and the result is inverted.
                "Enhanced": over the PID and the data. IDs 3C and 3D: "classic", over the data alone.
                Example (classic): 4A 55 93 E5 -> sum 19 -> checksum E6. With ID 10, whose PID is 50 -> sum 69 -> 96.
  Bytes may follow each other at once. Pauses between bytes, the one before the data included, are allowed, but the frame as a whole may take 1.2 times its shortest time at most here (1.4 in the standard), and a pause of 10 bits upsets the reader: keep each under
  8 bits. After the frame the bus rests; the reader needs 20 bits of rest to see the end.
  The publisher is fixed for each ID: here the master or a slave at random; ID 3C (master request) always the master, 3D (slave response) always a slave, both with 8 bytes. 3E and 3F are not used.

m = {"by": "master" or "slave" (the publisher), "pid": the PID with its parity, "data": [1 to 8 bytes], "sum": the checksum byte}.
TALK    the chip is the master: always break, sync, PID; then data and checksum too if by = "master". If by = "slave" it lets go, and the card's Partner, a slave, answers 2 bits after the end of the PID's stop bit, provided the
        break was 13 bits or more, its delimiter 1 bit or more, and sync and PID right.
LISTEN  the chip is a slave. by = "master": it takes in the frame. by = "slave": it publishes this one: when the header has come, it sends m["data"] and m["sum"], beginning 0 to 8 bits after the PID's stop bit. As in a real slave, its host
        knows beforehand which frame it publishes and with what; that is given to it before the start, and nothing is given for the master's frames.
rx = the bytes the MASTER sent, without break and sync: PID, data, checksum; only the PID if by = "slave". What the slave itself sent is not handed back.
    Example: the frame above, ID 10, from the master: rx = 50 4A 55 93 E5 96; from a slave: rx = 50.
READER  sigrok's uart decoder prints every byte in hex, the break (first as a byte 00 with a "Frame error", which is right for a break) and framing warnings; its lin decoder the break, and at the end sync, ID and parity, data, checksum, and errors in
  sync, parity and checksum."""
ID, WIRES, IDLE = "lin", ["rx"], {"rx": None}
STACK, SHOW = "uart:rx={rx}:baudrate=19200,lin", "uart=rx-data:rx-warnings:rx-break,lin"
BIT = 1e9 / 19200
LIMITS = [("rx", 1, BIT * .97, None), ("rx", 0, BIT * .97, BIT * 26)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["rx"]
LISTENER_DRIVES = ["rx"]
def message(rng):
    i = rng.choice([0x3C, 0x3D] + [rng.randrange(60) for _ in range(10)]); b = lambda k: i >> k & 1; pid = i | (b(0) ^ b(1) ^ b(2) ^ b(4)) << 6 | (1 ^ b(1) ^ b(3) ^ b(4) ^ b(5)) << 7
    data = [rng.randrange(256) for _ in range(8 if i > 59 else rng.randint(1, 8))]; s = 0
    for x in data + ([] if i > 59 else [pid]): s += x; s -= 255 * (s > 255)
    return dict(by={0x3C: "master", 0x3D: "slave"}.get(i) or rng.choice(["master", "master", "slave"]), pid=pid, data=data, sum=255 - s)
def bits(m): return 8 * (len(m["data"]) + 2)
def rx(m): return [m["pid"]] + (m["data"] + [m["sum"]] if m["by"] == "master" else [])
def lines(m, alone=False):
    d = [] if alone and m["by"] == "slave" else m["data"]; p = m["pid"]
    return ["00", "Frame error"] + ["Break condition"] * 2 + ["%02X" % x for x in [0x55, p] + (d + [m["sum"]] if d else [])] + ["Sync", "ID: %02X Parity: %d (ok)" % (p & 63, p >> 6)] + (["Data: 0x%02X" % x for x in d] + ["Checksum: 0x%02X" % m["sum"]] if d else [])
def lines_alone(m): return lines(m, True)                 # no slave: only the header of a slave's frame
def duration(m): return BIT * (6 + 1.2 * (34 + 10 * (len(m["data"]) + 1)) + 26)
class Partner:
    """The slave that publishes the frame if by = "slave": reads the header off the wire and answers a good one."""
    def __init__(s, m): s.m, s.old, s.fall, s.rise, s.t0, s.now, s.got, s.on = m, 1, 0, 0, None, [], [], False
    def see(s, ns, w):
        x, act = w["rx"], []
        if s.m["by"] == "master": return act
        while s.t0 is not None and len(s.now) < 10 and ns >= s.t0 + (len(s.now) + .5) * BIT: s.now.append(s.old)       # the level just before this moment
        if len(s.now) == 10:
            s.got.append(sum(b << i for i, b in enumerate(s.now[1:9]))); good = s.now[0] == 0 and s.now[9] == 1; end = s.t0 + 10 * BIT; s.t0, s.now = None, []
            if not good or s.got != [0x55, s.m["pid"]][:len(s.got)]: s.on = False
            elif len(s.got) == 2:
                s.on = False; v = [y for b in s.m["data"] + [s.m["sum"]] for y in [0] + [b >> i & 1 for i in range(8)] + [1]]
                act = [(end - ns + (2 + i) * BIT, {"rx": None if y else 0}) for i, y in enumerate(v)]
        if s.old and not x:
            if s.on and not s.got and s.t0 is None and ns - s.rise < .98 * BIT: s.on = False                           # delimiter too short
            if s.on and s.t0 is None: s.t0 = ns
            s.fall = ns
        if x and not s.old:
            if ns - s.fall >= 12.9 * BIT: s.on, s.got, s.t0, s.now = True, [], None, []
            s.rise = ns
        s.old = x; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t = 5 * BIT; out = [(t, {"rx": 0}), (t + 13 * BIT, {"rx": None})]; t += 14 * BIT
    for b in [0x55] + rx(m):
        for x in [0] + [b >> i & 1 for i in range(8)] + [1]: out.append((t, {"rx": None if x else 0})); t += BIT
    return out
