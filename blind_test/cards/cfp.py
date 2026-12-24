"""CFP, the 100 Gbit/s optical module, on its management wires (MDIO, Clause 45): one message is one register access: an ADDRESS frame, then a READ or a WRITE frame, 2 x 64 clocks, MDC near 2.5 MHz.

Documents: CFP MSA Management Interface Specification 1.4 (https://cdn.shopify.com/s/files/1/0790/5963/files/CFP_MSA_Rev_1.4.pdf): frames, codes, device address 1, register map, up to 4 MHz; CFP MSA Hardware Specification
(https://cdn11.bigcommerce.com/s-ade35/content/Tech-Docs/CFP%20MSA.html): period at least 250 ns, set-up and hold 10 ns, module delay 0 to 175 ns, 5 port address pins. IEEE 802.3 clause 45 for the turnaround. General knowledge:
the shortest mdc high and low of 100 ns, that the module lets go within 175 ns after the last rising edge, and which registers can be written.

WIRES
    mdc    clock, always driven by the controller (the host board). Rests 0. It runs only during the frames.
    mdio   data, both ways, with a pull-up: let go = 1. Rests let go. The controller drives it, except where a READ gives it to the module.
Everything goes most significant bit first. One bit per clock; a bit is taken at the RISING edge of mdc.

FRAME, 64 clocks; a message is two of them
    clocks 1-32    preamble: 32 ones, exactly 32 here (the reader prints the number)
    clocks 33-34   start: 0 0
    clocks 35-36   opcode: ADDRESS 0 0, WRITE 0 1, READ 1 1
    clocks 37-41   port address, 5 bits: which module, set by its pins
    clocks 42-46   device address, 5 bits: always 1 for a CFP
    clocks 47-48   turnaround. ADDRESS and WRITE: the controller drives 1 0. READ: nobody drives in clock 47 (so 1 by the pull-up), the module drives 0 in clock 48
    clocks 49-64   16 bits, D15 ... D0. ADDRESS: the register's address, from the controller. WRITE: the data, from the controller. READ: the data, from the module
The second frame has the same port and device address and follows at once, or after a pause of up to 10 us with mdc at 0. After it mdc stays 0 and mdio is let go. The opcode 1 0 (read, then next address) is not in this card.

EDGES
  Controller: its mdio bit is steady from at least 10 ns before to at least 10 ns after the rising edge. Changing it with mdc's falling edge is usual.
      In a READ it lets go of mdio after the rising edge of clock 46 (at least 10 ns after) and before the rising edge of clock 47.
  Module: its mdio changes 0 to 175 ns after a RISING edge, and the controller takes it at the next rising edge. So in a READ:
      after the rising edge of clock 47 it starts to drive 0; after that of clock 48 it puts out D15, after 49 D14, ..., after 63 D0; after that of clock 64 it lets go.
TIMING  period 250 to 800 ns when talking (slower is allowed, but the run has no room for it), high and low at least 100 ns each. The card's own signal: 202 ns high, 202 ns low, no pause between the frames.

REGISTERS (hex)  Read: 8000 to 81FF (module's fixed data; 8000 = module identifier: 0E CFP, 11 CFP2, 12 CFP4), 8400 to 84FF (vendor), 8800 to 88FF (user): 8 bits of data, the upper 8 are 0; A000 to A07F (control and status): 16 bits.
    Written: 8800 to 88FF, 8 bits of data; A010 to A015 (module and lane control), 16 bits. There is no checksum.
m = {"write": True/False, "port": 0..31, "reg": register address, "data": 0..65535}. For a READ, data is what the module answers.
TALK    the chip is the controller; class Partner is the module and answers a READ.
LISTEN  the chip is the module. All frames are meant for it, whatever the port address (it can't know its pins here). For a READ it answers with m["data"], the content of the register, which its host gives it before the message starts.
rx, what the module's host gets: for each frame opcode (0 = ADDRESS, 1 = WRITE, 3 = READ), port address, device address, one byte each, and the 16 bits high byte first if they came from the controller (ADDRESS and WRITE, not READ).
        Example: WRITE of BEEF to register A010 of port 5 -> 00 05 01 A0 10 01 05 01 BE EF. READ of the same register -> 00 05 01 A0 10 03 05 01.

READER  sigrok's mdio decoder prints each field and, at the end of the second frame, one line with everything; a turnaround that is wrong gives an error line. Its cfp decoder names the group of registers that was read, and the module identifier; it
  says nothing of writes."""
ID, WIRES, IDLE = "cfp", ["mdc", "mdio"], {"mdc": 0, "mdio": None}
STACK, SHOW = "mdio:mdc={mdc}:mdio={mdio},cfp", "mdio=frame:frame-idle:frame-error:decode,cfp"
LIMITS = [("mdc", 1, 100, None), ("mdc", 0, 100, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["mdio"]
GROUPS = {0x8000: "CFP NVR 1: Basic ID register", 0x8080: "CFP NVR 2: Extended ID register", 0x8100: "CFP NVR 3: Network lane specific register", 0x8180: "CFP NVR 4", 0x8400: "Vendor NVR 1: Vendor data register",
          0x8480: "Vendor NVR 2: Vendor data register", 0x8800: "User NVR 1: User data register", 0x8880: "User NVR 2: User data register", 0xA000: "CFP Module VR 1: CFP Module level control and DDM register"}
KIND = {0x0E: "CFP", 0x11: "CFP2", 0x12: "CFP4"}
def message(rng):
    w = rng.random() < .4; p = rng.randrange(32)
    g = rng.choice([0x8800 + rng.randrange(256), rng.randrange(0xA010, 0xA016)]) if w else 0x8000 if rng.random() < .15 else rng.choice(list(GROUPS) + [0xA000] * 3) + rng.randrange(128)
    return dict(write=w, port=p, reg=g, data=rng.choice(list(KIND)) if g == 0x8000 else rng.randrange(65536 if g >= 0xA000 else 256))
def bits(m): return 80                                    # two frames: opcode 8, port 8, device 8, 16 bits
def printed(m, data, bad):
    head = lambda op: ["PRE #32", "ST (Clause 45)", "OP: " + op, "PRTAD: %02d" % m["port"], "DEVAD: 01", "TA"]; w = m["write"]
    return head("ADDR") + ["DATA: %04X" % m["reg"]] + head("WRITE" if w else "READ") + ["TA invalid (bit2)"] * bad + \
        ["DATA: %04X" % data, "ADDR: %04X %s %04X PRTAD: %02d DEVAD: 01%s" % (m["reg"], "WRITE:" if w else "READ: ", data, m["port"], " ERROR" * bad)] + \
        ([] if w else [GROUPS[m["reg"] & 0xFF80]] + ["Module identifier: " + KIND.get(data, "Reserved")] * (m["reg"] == 0x8000))
def lines(m): return printed(m, m["data"], 0)
def lines_alone(m): return lines(m) if m["write"] else printed(m, 0xFFFF, 1)      # no module on the wires
def rx(m): return [0, m["port"], 1, m["reg"] >> 8, m["reg"] & 255, 1 if m["write"] else 3, m["port"], 1] + ([m["data"] >> 8, m["data"] & 255] if m["write"] else [])
def duration(m): return 130_000
class Partner:
    """The module. After at least 32 ones it takes in a frame; in a READ, if port, device and the address before it are right, it changes mdio 150 ns after the rising edges of clocks 47 to 64."""
    def __init__(s, m): s.m = m; s.c = 0; s.ones = 0; s.got = s.reg = None; s.id = [m["port"] >> i & 1 for i in range(4, -1, -1)] + [0, 0, 0, 0, 1]
    def see(s, ns, w):
        up = w["mdc"] and not s.c; s.c = w["mdc"]
        if not up: return []
        if s.got is None:
            if w["mdio"]: s.ones += 1
            else: s.got, s.ones = ([0] if s.ones >= 32 else None), 0
            return []
        s.got.append(w["mdio"]); n = len(s.got); act = []         # n = 1 at clock 33, 14 at clock 46
        if n >= 15 and s.got[:4] == [0, 0, 1, 1] and s.got[4:14] == s.id and s.reg == s.m["reg"]:
            v = 0 if n == 15 else s.m["data"] >> (31 - n) & 1 if n < 32 else None
            act = [(150, {"mdio": v})]
        if n == 32:
            if s.got[:4] == [0, 0, 0, 0] and s.got[4:14] == s.id: s.reg = sum(b << 15 - i for i, b in enumerate(s.got[16:]))
            s.got = None
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. In a READ it lets go after clock 46; what the module drives is never drawn here."""
    H, t = 202, 5000
    def f(v, n): return [v >> i & 1 for i in range(n - 1, -1, -1)]
    head = lambda op: [1] * 32 + [0, 0] + op + f(m["port"], 5) + f(1, 5)
    b = head([0, 0]) + [1, 0] + f(m["reg"], 16) + (head([0, 1]) + [1, 0] + f(m["data"], 16) if m["write"] else head([1, 1]) + [None] * 18)
    out = []
    for x in b: out += [(t, {"mdc": 0, "mdio": x}), (t + H, {"mdc": 1})]; t += 2 * H
    return out + [(t, {"mdc": 0, "mdio": None})]
