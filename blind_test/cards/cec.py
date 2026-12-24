"""HDMI-CEC: one complete CEC message of 1 to 6 blocks (header, opcode, operands), each acknowledged, at CEC's fixed speed.

Documents: the CEC timing as given in ST's reference manual RM0313, chapter "HDMI-CEC controller"
(https://docs.dirba.io/rm0313-stm32f37/30-hdmi-cec-controller-cec/), which repeats HDMI's CEC Supplement, and
https://en.wikipedia.org/wiki/Consumer_Electronics_Control. Opcodes: the CEC message table.

The wire `cec` is one line with a pull-up, shared by all devices. Everybody only ever pulls it low or lets go. It rests at 1.
Every bit starts with a falling edge; how long the line stays low says what it is:
                     low, nominal (allowed)      falling edge to next falling edge, nominal (allowed)
    start bit        3.7 ms (3.5 to 3.9)         4.5 ms (4.3 to 4.7)
    data bit 1       0.6 ms (0.4 to 0.8)         2.4 ms (2.05 to 2.75)
    data bit 0       1.5 ms (1.3 to 1.7)         2.4 ms (2.05 to 2.75)
A receiver looks at a data bit 1.05 ms after its falling edge.

One message = a start bit, then 1 to 6 blocks (CEC allows up to 16) with no gap. A block is 10 data bits:
    8 bits   the byte, most significant bit first
    EOM      1 in the last block of the message, 0 in all others
    ACK      the sender (initiator) sends a 1 here: low for 0.6 ms, then it lets go. In a message to ONE device, that device (the follower)
             says "received" by making it a 0: it pulls the line low too, starting at most 0.35 ms after the falling edge of this bit, and lets go
             1.5 ms (1.3 to 1.7) after that falling edge. It does so in every block, the header's too. In a message to all (destination 15)
             nobody pulls: there a 0 would mean "refused".
After the last block's ACK bit the line is left alone. Before a message the line must have been at 1 for some bit times; here it has always been,
so the sender may start at once.

Blocks: byte 0 = header: initiator's address (0..14) in the upper four bits, destination in the lower four (0..14, or 15 = everybody).
Byte 1 = opcode, bytes 2... = operands. A header alone is a "polling message" (is anybody there?). There is no checksum.

Message: m = the list of bytes, 1 to 6 of them: common CEC messages with random addresses and operands, for example
[0x04, 0x90, 0x01] = TV to Playback 1, <Report Power Status> [standby]; [0x4F, 0x82, 0x10, 0x00] = Playback 1 to all, <Active Source> 1.0.0.0.
The last byte has EOM = 1, the ones before EOM = 0.

Talk: the chip is the initiator and sends the message; the card's partner acknowledges it, unless it goes to all.
Listen: the chip is the follower. It takes in the message, and acknowledges every block if the destination is 0..14, whichever it is (it answers to
all of them), and never pulls the line if the destination is 15.
Bytes (rx): all bytes of the message in order, header first. EOM and ACK bits are not handed over.
The other side's clock may be up to 1% off.

sigrok prints: ST; then for each block the byte as 0x.., EOM=N or EOM=Y, and ACK (it knows the inverted sense for destination 15); after the last block
the whole frame as hex pairs with colons."""
ID, WIRES, IDLE = "cec", ["cec"], {"cec": None}
STACK, SHOW = "cec:cec={cec}", "cec=st:eom-0:eom-1:nack:ack:bytes:frames:warnings"
LIMITS = [("cec", 0, 400_000, 3_900_000), ("cec", 1, 350_000, 2_350_000)]     # high: 2.05 - 1.7 to 2.75 - 0.4 ms
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["cec"]
LISTENER_DRIVES = ["cec"]
def message(rng):
    me = rng.randrange(15); you = rng.choice([x for x in range(15) if x != me]); b = lambda n=256: rng.randrange(n)
    one = [lambda: [], lambda: [0x04], lambda: [0x90, b(4)], lambda: [0x44, b(0x77)], lambda: [0x46], lambda: [0x9E, b(7)], lambda: [0x7A, b()],
           lambda: [0x47] + [rng.randrange(32, 127) for _ in range(rng.randint(1, 4))],          # <Set OSD Name>
           lambda: [0x89] + [b() for _ in range(rng.randint(1, 4))]]                             # <Vendor Command>
    every = [lambda: [0x36], lambda: [0x82, b(), b()], lambda: [0x86, b(), b()], lambda: [0x84, b(), b(), b(8)], lambda: [0x87, b(), b(), b()],
             lambda: [0x80, b(), b(), b(), b()]]                                                 # <Routing Change>
    if rng.random() < .35: return [me << 4 | 15] + rng.choice(every)()
    return [me << 4 | you] + rng.choice(one)()
def bits(m): return 8 * len(m)
def lines(m):
    out = ["ST"]
    for i, b in enumerate(m): out += ["0x%02x" % b, "EOM=Y" if i == len(m) - 1 else "EOM=N", "ACK"]
    return out + [":".join("%02x" % b for b in m)]
def lines_alone(m):
    """Nobody acknowledges: sigrok gives a directed message up after its first block and then complains about each further bit."""
    if m[0] & 15 == 15: return lines(m)
    return ["ST", "0x%02x" % m[0], "EOM=Y" if len(m) == 1 else "EOM=N", "NACK", "%02x" % m[0]] + ["Expected START: BIT found"] * max(0, 10 * (len(m) - 1) - 1)
def rx(m): return list(m)
def duration(m): return 3e6 + 4.5e6 + 24e6 * len(m) + 5e6
class Partner:
    """The follower: pulls the line low 0.2 ms after the falling edge of each ACK bit and lets go 1.5 ms after that edge, unless the message goes to all."""
    def __init__(s, m): s.to, s.line, s.fell, s.n = m[0] & 15, 1, 0, None
    def see(s, ns, w):
        act = []
        if s.line and not w["cec"]:
            s.fell = ns
            if s.n is not None:
                s.n += 1
                if s.n % 10 == 0 and s.to != 15: act = [(200_000, {"cec": 0}), (1_500_000, {"cec": None})]
        elif not s.line and w["cec"] and ns - s.fell > 3e6: s.n = 0                               # that was a start bit
        s.line = w["cec"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The initiator. It lets go in the ACK bits as after any 1; pulling longer is the chip's part."""
    t, out = 3e6, []
    def bit(low, total):
        nonlocal t
        out.append((t, {"cec": 0})); out.append((t + low, {"cec": None})); t += total
    bit(3.7e6, 4.5e6)
    for i, b in enumerate(m):
        for x in [b >> k & 1 for k in range(7, -1, -1)] + [int(i == len(m) - 1), 1]: bit(.6e6 if x else 1.5e6, 2.4e6)
    return out
