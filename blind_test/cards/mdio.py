"""MDIO, the management bus of Ethernet PHYs: one message is one whole Clause 22 frame, a READ or a WRITE of one 16-bit register, 64 clocks, MDC near 2.5 MHz.

Documents: IEEE 802.3 clause 22 (22.2.4.5 frame, 22.3.4 timing) as summed up in https://en.wikipedia.org/wiki/Management_Data_Input/Output (frame, 400 ns shortest
period, 10 ns set-up and hold, 0 to 300 ns PHY delay) and in Microchip's LAN8670 SMI timing table. The 160 ns shortest high and low, and that the PHY lets
go within 300 ns after the last rising edge, are from general knowledge of the standard.

WIRES
    mdc    clock, always driven by the controller (STA, in the MAC). Rests 0. It runs only during the frame.
    mdio   data, both ways, with a pull-up: let go = 1. Rests let go. The controller drives it, except where a READ gives it to the PHY.
Everything goes most significant bit first. One bit per clock; a bit is taken at the RISING edge of mdc.

FRAME, 64 clocks
    clocks 1-32    preamble: 32 ones, exactly 32 here (the reader prints the number)
    clocks 33-34   start: 0 1
    clocks 35-36   opcode: READ 1 0, WRITE 0 1
    clocks 37-41   PHY address, 5 bits
    clocks 42-46   register address, 5 bits
    clocks 47-48   turnaround. WRITE: the controller drives 1 0. READ: nobody drives in clock 47 (so 1 by the pull-up), the PHY drives 0 in clock 48
    clocks 49-64   data D15 ... D0. WRITE: from the controller. READ: from the PHY
Then mdc stays 0 and mdio is let go.

EDGES
  Controller: its mdio bit is steady from at least 10 ns before to at least 10 ns after the rising edge. Changing it with mdc's falling edge is usual.
      In a READ it lets go of mdio after the rising edge of clock 46 (at least 10 ns after) and before the rising edge of clock 47.
  PHY: its mdio changes 0 to 300 ns after a RISING edge, and the controller takes it at the next rising edge. So in a READ:
      after the rising edge of clock 47 it starts to drive 0; after that of clock 48 it puts out D15, after 49 D14, ..., after 63 D0; after that of clock 64
      it lets go.
TIMING  period 400 to 500 ns when talking (at 500 ns the frame still fits the run), high and low at least 160 ns each. The card's own signal: 202 ns high, 202 ns low, so
      that it stays above 400 ns when the clock is 1 % off.

m = {"write": True/False, "phy": 0..31, "reg": 0..31, "data": 0..65535}. For a READ, data is what the PHY answers. There is no checksum.
TALK    the chip is the controller; class Partner is the PHY and answers a READ.
LISTEN  the chip is the PHY. All frames are meant for it, whatever the PHY address (many PHYs answer on more than one). For a READ it answers with m["data"], a
        register value that its host gives it before the frame starts.
rx, what the PHY's host gets: opcode (2 = READ, 1 = WRITE), PHY address, register address, one byte each; then only for a WRITE the data, high byte first.
        Example: WRITE of BEEF to PHY 5, register 18 -> 01 05 12 BE EF. READ of the same register -> 02 05 12.

sigrok prints each field and, at the end, one line with everything. A turnaround whose second bit isn't 0 gives an error line."""
ID, WIRES, IDLE = "mdio", ["mdc", "mdio"], {"mdc": 0, "mdio": None}
STACK, SHOW = "mdio:mdc={mdc}:mdio={mdio}", "mdio=frame:frame-idle:frame-error:decode"
LIMITS = [("mdc", 1, 160, None), ("mdc", 0, 160, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["mdio"]
def message(rng): return dict(write=rng.random() < .5, phy=rng.randrange(32), reg=rng.randrange(32), data=rng.randrange(65536))
def bits(m): return 40                                    # opcode 8, PHY address 8, register address 8, data 16
def printed(m, data, bad):
    w = m["write"]
    return ["PRE #32", "ST (Clause 22)", "OP: WRITE" if w else "OP: READ", "PHYAD: %02d" % m["phy"], "REGAD: %02d" % m["reg"], "TA"] + ["TA invalid (bit2)"] * bad + \
        ["DATA: %04X" % data, "%s %04X PHYAD: %02d REGAD: %02d%s" % ("WRITE:" if w else "READ: ", data, m["phy"], m["reg"], " ERROR" * bad)]
def lines(m): return printed(m, m["data"], 0)
def lines_alone(m): return lines(m) if m["write"] else printed(m, 0xFFFF, 1)      # no PHY on the wires
def rx(m): return [1 if m["write"] else 2, m["phy"], m["reg"]] + ([m["data"] >> 8, m["data"] & 255] if m["write"] else [])
def duration(m): return 70_000
class Partner:
    """The PHY. After at least 32 ones it takes in a frame; in a READ it changes mdio 150 ns after the rising edges of clocks 47 to 64."""
    def __init__(s, m): s.data = m["data"]; s.c = 0; s.ones = 0; s.got = None
    def see(s, ns, w):
        up = w["mdc"] and not s.c; s.c = w["mdc"]
        if not up: return []
        if s.got is None:
            if w["mdio"]: s.ones += 1
            else: s.got, s.ones = ([0] if s.ones >= 32 else None), 0
            return []
        s.got.append(w["mdio"]); n = len(s.got); act = []         # n = 1 at clock 33, 14 at clock 46
        if n >= 15 and s.got[:4] == [0, 1, 1, 0]:
            v = 0 if n == 15 else s.data >> (31 - n) & 1 if n < 32 else None
            act = [(150, {"mdio": v})]
        if n == 32: s.got = None
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. In a READ it lets go after clock 46; what the PHY drives is never drawn here."""
    H, t = 202, 5000
    def f(v, n): return [v >> i & 1 for i in range(n - 1, -1, -1)]
    b = [1] * 32 + [0, 1] + ([0, 1] if m["write"] else [1, 0]) + f(m["phy"], 5) + f(m["reg"], 5) + ([1, 0] + f(m["data"], 16) if m["write"] else [None] * 18)
    out = []
    for x in b: out += [(t, {"mdc": 0, "mdio": x}), (t + H, {"mdc": 1})]; t += 2 * H
    return out + [(t, {"mdc": 0, "mdio": None})]
