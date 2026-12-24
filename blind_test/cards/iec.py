"""Commodore serial bus (IEC bus of the C64, VIC-20, 1541 ...): one complete transfer from the computer to a drive or printer: LISTEN, secondary address, 1 to 8 data bytes,
UNLISTEN, with all handshakes, at the bus's normal speed (about 0.7 ms a byte plus handshakes).

Documents: the serial bus timing table of the C64 Programmer's Reference Guide as repeated in Commodore's Plus/4 service text
(https://www.commodore.ca/wp-content/uploads/2018/11/Commodore-IEC-Serial-Bus-Manual-C64-Plus4.txt) and J. Derogee, "IEC-bus documentation as used for the 1541-III"
(https://retro-bobbel.de/zimmers/cbm/programming/serial-bus.pdf). That the C64 keeps CLK low between bytes, and waits a whole 1 ms after ATN, is general knowledge.

WIRES  all with pull-ups; everybody only pulls low or lets go. All rest at 1. "Low" and "let go" below are wire levels 0 and 1.
    atn   attention, only the controller (computer) pulls it: low = the bytes now are commands for all devices
    clk   clock; here only the controller pulls it (it is the talker)
    data  pulled by the controller for its data bits, and by the listener for its handshakes
A 1 bit is data let go (level 1), a 0 bit is data low. Least significant bit first.

ONE MESSAGE, in bytes
    under atn low    0x20 | device    LISTEN; device 4 to 30 (drives 8 and up)
                     0x60 | channel   "data for channel 0 to 15", or 0xF0 | channel  "open that channel", the data are then a file name
    atn let go       1 to 8 data bytes; the last one is marked by the EOI handshake
    under atn low    0x3F             UNLISTEN; then atn is let go: end
There is no checksum.

STEP BY STEP  (us; nominal, in brackets what the documents allow)
 1  ATTENTION. The controller pulls atn low, and clk low 20 us later (soon after atn), data let go. The listener sees atn and clk low and pulls data low (at most 1000 after atn).
    The controller waits 1000 after atn, then sends the first command byte. The same before UNLISTEN; there clk and data are low already from the byte before.
 2  A BYTE. Before it, clk is low (controller) and data is low (listener).
    a  Ready to send: the controller lets go of clk.
    b  Ready for data: the listener lets go of data. It may take as long as it likes.
    c  The controller pulls clk low 40 after (b) [0 to 200, under 200!]. In the last data byte it does NOT: see 3.
    d  Eight bits. Each: with clk low the controller sets data (at once after clk fell); 70 [at least 20] after clk fell it lets go of clk. The listener takes the bit at this RISING edge.
       20 [at least 20] later the controller pulls clk low again, and only then changes data. For the external device as a talker the documents want 60 here; the computer does with 20.
    e  After the 8th bit's clk high time clk goes low and stays low; the controller lets go of data at once.
    f  Accepted: the listener pulls data low, 20 [0 to 1000] after that falling edge of clk, and keeps it low until (b) of the next byte.
    g  The next byte's (a) comes at least 100 after (f).
 3  EOI, only in the last data byte, between (b) and (c). The controller leaves clk high. When the listener has seen clk high for 200 [200 or more, 250 typical] after it let go of data, it knows that
    this is the last byte: it pulls data low for 80 [at least 60; 80 for an external device] and lets go again. 30 [0 to 60] after that the controller pulls clk low and goes on with (d).
 4  After the second command byte has been accepted (f), the controller lets go of atn, at least 20 after (f); clk stays low, data stays low (listener). Then come the data bytes.
 5  After the last data byte has been accepted: at least 100 later attention again (1), with clk still low, and the byte 0x3F. After its (f) the controller lets go of atn at least 20 later,
    and of clk 20 after that. The listener, no longer addressed, lets go of data within 100 after atn went high, and must then leave the bus alone (clk high is no "ready to send" any more).

MESSAGE  m = {"dev": 4..30, "sec": 0x60..0x6F or 0xF0..0xFF, "data": [1 to 8 bytes]}. After 0x6x any bytes; after 0xFx printable characters.
TALK    the chip is the controller (atn, clk, data); the card's partner is the listener. It keeps to the nominal times: data low 50 after atn and clk are both low; ready for data 40 after clk is let go; accepted 20
    after the last falling edge of clk; EOI answer 200 to 260 after ready, 80 long. The controller must follow the handshakes, not count on these times only.
LISTEN  the chip is the listener. It answers every device number. It does not know beforehand how many data bytes come. It finds the EOI itself, by the time.
    The controller here is a recording that can't wait for the chip. It gives this much time: data low within 900 after atn fell; (b) within 60 after clk was let go; (f) within 100;
    EOI answer 200 to 280 after (b), 80 to 120 long. It pulls clk low 100 after (a) in an ordinary byte and 480 after (a) in the last data byte (so after a quick EOI answer it may take
    longer than the documents' 60), lets go of clk for the next byte 250 after the last falling edge, of atn 170 after it.
rx = all bytes in the order they come, commands too: LISTEN, secondary address, data, UNLISTEN. Neither atn nor EOI is handed over: the first two bytes and the last are always the commands.
    Example: m = {"dev": 8, "sec": 0x60, "data": [0x48, 0x49]}: atn low, 28, 60, atn high, 48, 49 with EOI, atn low, 3F, atn high; rx = 28 60 48 49 3F.

READER  sigrok's own. For each byte it prints three lines: the byte in hex; its meaning: a command name when atn was low (L8 = listen device 8, R0 = channel 0, O0 = open channel 0, UNL), otherwise the
    character, or a blank; and "EOI" or a blank. It only sees bytes whose handshakes (data low, clk let go, data let go) are there. It does not show whether data is let go for good after the end."""
ID, WIRES, IDLE = "iec", ["data", "clk", "atn"], {"data": None, "clk": None, "atn": None}
STACK, SHOW = "iec:data={data}:clk={clk}:atn={atn}", "iec=items:gpib:eoi"
LIMITS = [("clk", None, 20_000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["data", "clk", "atn"]
LISTENER_DRIVES = ["data"]
def message(rng):
    n, ch, dev = rng.randint(1, 8), rng.randrange(16), rng.randrange(4, 31)
    if rng.random() < .7: return dict(dev=dev, sec=0x60 | ch, data=[rng.randrange(256) for _ in range(n)])
    return dict(dev=dev, sec=0xF0 | ch, data=[rng.choice(b"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789$*:,") for _ in range(n)])
def sent(m): return [0x20 | m["dev"], m["sec"]] + m["data"] + [0x3F]
def bits(m): return 8 * len(sent(m))
def lines(m):
    out = ["%02X" % (0x20 | m["dev"]), "L" + chr(0x30 + m["dev"]), " ", "%02X" % m["sec"], ("R" if m["sec"] < 0x70 else "O") + chr(0x30 + (m["sec"] & 15)), " "]
    for i, b in enumerate(m["data"]):
        out += ["%02X" % b, chr(b) if 0x1F < b < 0x7F else {10: "LF", 13: "CR"}.get(b, " "), "EOI" if i == len(m["data"]) - 1 else " "]
    return out + ["3F", "UNL", " "]
def lines_alone(m): return []                             # nobody handshakes: sigrok sees no byte
def rx(m): return sent(m)
def duration(m): return 6_000_000 + 1_300_000 * len(sent(m))
class Partner:
    """The listener, any device number. state: idle, attn (atn seen), hold (data low, waits for clk to be let go), ready, bits."""
    def __init__(s, m): s.st, s.atn, s.clk, s.t, s.eoi, s.got = "idle", 1, 1, 0, False, []
    def see(s, ns, w):
        act, up, down = [], w["clk"] and not s.clk, s.clk and not w["clk"]
        if s.atn and not w["atn"]: s.st = "attn"
        if not s.atn and w["atn"] and s.last() == 0x3F: s.st, act = "idle", [(20_000, {"data": None})]
        elif s.st == "attn":
            if not w["clk"]: s.st, act = "hold", [(50_000, {"data": 0})]
        elif s.st == "hold":
            if up: s.st, s.t, s.eoi, s.got, act = "ready", ns + 40_000, False, [], [(40_000, {"data": None})]
        elif s.st == "ready":
            if down: s.st = "bits"
            elif not s.eoi and ns >= s.t + 200_000: s.eoi, act = True, [(0, {"data": 0}), (80_000, {"data": None})]
        elif s.st == "bits":
            if up: s.got.append(w["data"])
            elif down and len(s.got) == 8: s.st, act = "hold", [(20_000, {"data": 0})]
        s.atn, s.clk = w["atn"], w["clk"]
        return act
    def last(s): return sum(b << i for i, b in enumerate(s.got)) if len(s.got) == 8 else None
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller, by the clock alone. On data it only pulls for its 0 bits; the handshakes are the chip's part."""
    U = 1000; t, out = 200 * U, []
    def attention():
        nonlocal t
        out.extend([(t, {"atn": 0}), (t + 20 * U, {"clk": 0})]); t += 1000 * U
    def byte(b, eoi=False):
        nonlocal t
        out.append((t, {"clk": None})); t += (480 if eoi else 100) * U
        out.append((t, {"clk": 0}))
        for i in range(8):
            out.extend([(t + 2 * U, {"data": None if b >> i & 1 else 0}), (t + 70 * U, {"clk": None}), (t + 90 * U, {"clk": 0})]); t += 90 * U
        out.append((t + 2 * U, {"data": None})); t += 250 * U
    attention(); byte(0x20 | m["dev"]); byte(m["sec"]); out.append((t - 80 * U, {"atn": None}))
    for i, b in enumerate(m["data"]): byte(b, i == len(m["data"]) - 1)
    attention(); byte(0x3F)
    return out + [(t - 80 * U, {"atn": None}), (t - 60 * U, {"clk": None})]
