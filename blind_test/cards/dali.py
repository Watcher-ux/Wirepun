"""DALI: one forward frame from the controller to the lamp gear (16 bits), and the gear's answer (8 bits) if the frame asks for one, at 1200 bit/s.

Documents: Silicon Labs AN1220 (https://silabs.com/documents/public/application-notes/an1220-efr32-dali.pdf) and Microchip's DALI note
(https://onlinedocs.microchip.com/oxy/GUID-0CDBB4BA-5972-4F58-98B2-3F0408F3E10B-en-US-1/GUID-910C4B97-3A38-4F04-A78A-DF74EE1A3612.html),
which repeat IEC 62386-101/-102 (first and second edition).

The wire `dali` is one line, shared by everybody, held high by the bus supply. A sender only ever pulls it low or lets go. It rests at 1.
Manchester code. Te = half a bit = 416.67 us (375 to 458, that is +-10%). A bit is 2 Te long, 833.3 us:
    bit 1 = low for one Te, then high for one Te (a rising edge in the middle)
    bit 0 = high for one Te, then low for one Te (a falling edge in the middle)
So the line is never at one level for more than 2 Te inside a frame.

Forward frame, sent by the controller: a start bit (a 1), 8 address bits, 8 data bits, both most significant bit first; then the stop condition:
the line is left alone, at 1, for at least 4 Te. (After a last bit 0 the line rises at the end of that bit; after a last bit 1 it is high already.)
Backward frame, sent by the gear: a start bit (a 1), 8 bits, most significant first, then the same stop condition.
It starts 7 ms after the end of the forward frame's last data bit (allowed: 5.5 to 9.1 ms, which suits both editions of the standard).
A gear answers only queries, and many yes/no queries are answered by FF for yes and by silence for no.

Address byte: 0AAAAAAS = one gear with short address A, 100GGGGS = group G, 1111111S = everybody; S = 0: the data byte is a light level;
S = 1: the data byte is a command. 101CCCC1 and 110CCCC1 are special commands and the data byte is their value.
Level 0 to 255, for example FE 80: everybody to level 128. 07 A0: gear 3, "what is your level?".

Message: m = {"addr": address byte, "data": data byte, "reply": the answer 0..255, or None if there is no answer}. No checksum in this protocol.
Some configuration commands take effect only when the frame comes twice within 100 ms. Each frame is a message of its own here.

Talk: the chip is the controller and sends the forward frame; the card's partner is the gear and answers if m["reply"] is not None.
Listen: the chip is the gear. It takes in the forward frame, whatever the address is, and sends m["reply"] back as a backward frame, unless it is None:
then it leaves the line alone. Whether and what to answer is the gear's host's decision and known before.
Bytes (rx): the address byte, then the data byte. Example: gear 3, "query actual level": 07 A0. The start bit and the gear's own answer are not handed over.
The controller's clock may be up to 5% off. (The standard allows 10%; sigrok's rounding makes it unreliable for the answer beyond 5%.)

sigrok prints for each frame all its bits, the start bit twice, the bytes in hex, and their meaning."""
ID, WIRES, IDLE = "dali", ["dali"], {"dali": None}
STACK, SHOW = "dali:dali={dali}", "dali=bit:startbit:sbit:ybit:address:command:reply:raw"
TE = 1e9 / 2400
LIMITS = [("dali", 0, 375_000, 917_000), ("dali", 1, 375_000, 12_000_000)]    # high: the longest is the wait for the answer
CLOCK_ERROR = 0.05
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["dali"]
LISTENER_DRIVES = ["dali"]
SPECIAL = {0xA1: "Terminate special processes", 0xA3: "DTR = DATA", 0xA5: "INITIALISE", 0xA7: "RANDOMISE", 0xA9: "COMPARE", 0xAB: "WITHDRAW",
           0xB1: "SET SEARCH H", 0xB3: "SET SEARCH M", 0xB5: "SET SEARCH L", 0xB7: "Program Short Address", 0xB9: "Verify Short Address",
           0xBB: "Query Short Address", 0xC1: "Enable Device Type X", 0xC3: "DTR1 = DATA", 0xC5: "DTR2 = DATA"}
PLAIN = {0x00: "Immediate Off", 0x01: "Up 200ms", 0x02: "Down 200ms", 0x03: "Step Up", 0x04: "Step Down", 0x05: "Recall Maximum Level",
         0x06: "Recall Minimum Level", 0x07: "Step down and off", 0x08: "Step ON and UP", 0x20: "Reset", 0x21: "Store Dim Level in DTR",
         0x2A: "Store DTR as Max Level", 0x2B: "Store DTR as Min Level", 0x2C: "Store DTR as Fail Level", 0x2D: "Store DTR as Power On Level",
         0x2E: "Store DTR as Fade Time", 0x2F: "Store DTR as Fade Rate", 0x80: "Store DTR as Short Address", 0x81: "Enable Memory Write"}
ASK_BYTE = {0x90: "Query Status", 0x97: "Query Version", 0x98: "Query DTR", 0x99: "Query Device Type", 0x9A: "Query Physical Minimum",
            0x9C: "Query DTR1", 0x9D: "Query DTR2", 0xA0: "Query Level", 0xA1: "Query Max Level", 0xA2: "Query Min Level", 0xA3: "Query Power On",
            0xA4: "Query Fail Level", 0xA5: "Query Fade Rate", 0xC0: "Query Groups 0-7", 0xC1: "Query Groups 7-15", 0xC2: "Query BRNH",
            0xC3: "Query BRNM", 0xC4: "Query BRNL", 0xC5: "Query Memory"}
ASK_YES = {0x91: "Query Ballast", 0x92: "Query Lamp Failure", 0x93: "Query Power On", 0x94: "Query Limit Error", 0x95: "Query Reset",
           0x96: "Query Missing Short Address", 0x9B: "Query Power Fail"}
SCENE = {0x10: "Recall Scene %d", 0x40: "Store DTR as Scene %d", 0x50: "Delete Scene %d", 0x60: "Add to Group %d", 0x70: "Remove from Group %d"}
def message(rng):
    one = rng.randrange(64) << 1; to = rng.choice([one, one, 0x80 | rng.randrange(16) << 1, 0xFE]); short = rng.randrange(64) << 1 | 1
    kind = rng.random(); yes = rng.choice([255, None]); reply = None
    if kind < .25: addr, data = to, rng.randrange(256)                                   # a light level
    elif kind < .45: addr, data = to | 1, rng.choice(list(PLAIN) + [u | rng.randrange(16) for u in SCENE])
    elif kind < .85:                                                                     # a question to one gear
        addr, data = one | 1, rng.choice(list(ASK_BYTE) + list(ASK_YES) + [0xB0 | rng.randrange(16)])
        reply = yes if data in ASK_YES else rng.randrange(256)
    else:
        addr = rng.choice(list(SPECIAL)); data = rng.randrange(256)
        if addr in (0xA1, 0xA7, 0xA9, 0xAB, 0xBB): data = 0
        if addr in (0xB7, 0xB9): data = short
        if addr == 0xA5: data = rng.choice([0, 255, short])
        reply = yes if addr in (0xA9, 0xB9) else short if addr == 0xBB else None
    return dict(addr=addr, data=data, reply=reply)
def bits(m): return 16 + (0 if m["reply"] is None else 8)
def frame(*bs): return [1] + [b >> i & 1 for b in bs for i in range(7, -1, -1)]          # the bits of a frame, start bit included
def lines_alone(m):                                       # nobody answers
    a, d = m["addr"], m["data"]; out = ["%d" % b for b in frame(a, d)] + ["Startbit: 1"] * 2 + ["Raw data: %02X" % a, "Raw data: %02X" % d]
    out.append("Command" if a & 1 else "Arc Power Level")
    if a >= 254: out.append("BROADCAST")
    elif a >= 160: return out + ["Extended Command: %02X (%s)" % (a, SPECIAL[a]), "%s: %d" % ("Type" if a == 0xC1 else "Data", d)]
    else: out += ["YBit: %d" % (a >> 7), ("Group address: %d" if a >> 7 else "Short address: %d") % ((a & 127) >> 1)]
    if not a & 1: return out + ["Arc Power Level: %d" % d]
    name = {**PLAIN, **ASK_BYTE, **ASK_YES}.get(d) or {**SCENE, 0xB0: "Query Scene %d Level"}[d & 0xF0] % (d & 15)
    return out + ["Command: %d (%s)" % (d, name)]
def lines(m):
    r = m["reply"]
    return lines_alone(m) + ([] if r is None else ["%d" % b for b in frame(r)] + ["Startbit: 1"] * 2 + ["Reply: %02X" % r, "Reply: %d" % r])
def rx(m): return [m["addr"], m["data"]]
def duration(m): return 1e6 + 34 * TE + 10.5e6 + 18 * TE + 5e6
def wave(t, bs):
    """Manchester, starting at t: [(ns, {"dali": 0 or None})]; ends with the line let go."""
    half = [x for b in bs for x in ((0, 1) if b else (1, 0))] + [1]
    return [(t + i * TE, {"dali": None if x else 0}) for i, x in enumerate(half) if x != (half[i - 1] if i else 1)]
class Partner:
    """The gear. Once the line has been high for 2.5 ms after a frame it answers, 7 ms after the last rising edge."""
    def __init__(s, m): s.reply, s.line, s.rose, s.edges = m["reply"], 1, 0, 0
    def see(s, ns, w):
        if w["dali"] != s.line: s.line = w["dali"]; s.edges += 1; s.rose = ns
        elif s.reply is not None and s.line and s.edges >= 18 and ns - s.rose > 2.5e6:
            r, s.reply = s.reply, None
            return wave(s.rose + 7e6 - ns, frame(r))
# ---- the reference signal: not shown to the program writer ----
def reference(m): return wave(1e6, frame(m["addr"], m["data"]))
