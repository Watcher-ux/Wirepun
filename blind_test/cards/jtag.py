"""JTAG (IEEE 1149.1): one complete register access: an instruction scan (4 bits) and then a data scan (32 or 35 bits), data both ways, TCK at 1 MHz.
The device is ARM's JTAG debug port, as found in most Cortex chips.

Documents: IEEE 1149.1 for the state machine; ARM Debug Interface Architecture ADIv5 (IHI 0031), chapter "The JTAG Debug Port", for the instruction codes and registers; both from general
knowledge, codes checked with https://interrupt.memfault.com/blog/diving-into-jtag-part-2. Edges and times: ARM DSTREAM design reference DUI 0499, table 3-1
(https://documentation-service.arm.com/static/5ea6ec8b9931941038df05a3). 1 MHz is a usual start speed of debug probes (general knowledge).

WIRES
    tck   clock, driven by the controller (debug probe), rests 0
    tms   mode select, driven by the controller, rests 0
    tdi   data to the device, driven by the controller, rests 0
    tdo   data from the device, driven by the device only while it shifts; otherwise nobody drives it and a pull-up holds it at 1
EDGES  the device takes tms and tdi on the RISING edge of tck; the controller changes them on the falling edge. The device changes tdo on the FALLING edge of tck; the controller
    takes it on the next rising edge. Everything goes LEAST significant bit first.

THE STATES  At each rising edge the device goes to its next state, chosen by tms. Before and after a message it is in Run-Test/Idle (the reset, five clocks with tms = 1 when a
    probe is plugged in, happened long before). One message, by rising edges; n = 4 for the instruction, N = 32 or 35 for the data:
      edge            tms                 tdi                 state after the edge
      1               1                   0                   Select-DR-Scan
      2               1                   0                   Select-IR-Scan
      3               0                   0                   Capture-IR
      4               0                   0                   Shift-IR
      5 to 8          0 0 0 1             instruction bits    Shift-IR, after edge 8: Exit1-IR           (a bit is shifted at each of these edges, the last one with tms = 1)
      9               1                   0                   Update-IR
      10              1                   0                   Select-DR-Scan
      11              0                   0                   Capture-DR
      12              0                   0                   Shift-DR
      13 to 12+N      0 ... 0, last 1     data bits           Shift-DR, after edge 12+N: Exit1-DR
      13+N            1                   0                   Update-DR
      14+N            0                   0                   Run-Test/Idle
    That is 46 or 49 clocks. Then tck stops at 0, with tms 0 and tdi 0. No pauses inside.
    tdo: the falling edge after edge 4 puts the first instruction-scan bit there, taken by the controller at edge 5; and so on; the falling edge after edge 8 lets tdo go. In the same way the
    falling edge after edge 12 brings the first data bit, the one after edge 12+N lets go.
    In the instruction scan the device always sends the four bits 1 0 0 0 (the number 1, lowest bit first).

THE REGISTERS
    ir = 0xE  IDCODE  N = 32. tdo: the device's identity number, whose bit 0 is always 1. tdi: ignored by the device, any value.
    ir = 0xA  DPACC   N = 35. tdi, as a 35-bit number: bit 0 = RnW, bits 2-1 = address A3-A2, bits 34-3 = 32 data bits. tdo: bits 2-0 = acknowledge, bits 34-3 = 32 data bits, both of the
    ir = 0xB  APACC           access BEFORE this one. The acknowledge is 2 (OK/FAULT) or 1 (WAIT).
    There is no checksum.
    So for DPACC and APACC the answer doesn't depend on what comes in now. Between IDCODE and the other two the answer does depend on the instruction just received, as in a real device, which
    holds both registers; in this test the listening side is told the one answer that will be read (m["tdo"]).

TIMES  nominal tck 500 ns high, 500 ns low. Allowed: 50 ns to 500 us each. tms and tdi steady from 20 ns before to 20 ns after each rising edge of tck. tdo steady from 15 ns before to 6 ns
    after it: so at 1 MHz the device has 485 ns after the falling edge. The card's device answers after 15 ns.

MESSAGE  m = {"ir": 0xE, 0xA or 0xB, "len": N, "tdi": number sent to the device, "tdo": number the device sends in the data scan}.
TALK    the chip is the controller: it drives tck, tms, tdi. The card's partner is the device.
LISTEN  the chip is the device: it follows the clocks, drives tdo in both scans (the 1 0 0 0, then m["tdo"], N bits), lets go of it at all other times, and takes in both tdi streams.
rx = the instruction as one byte, then the tdi number of the data scan, lowest byte first: 4 bytes for N = 32, 5 for N = 35 (the last with bits 34-32 in its lowest three bits, the rest 0).
    Example: DPACC, read of address 4 (A3-A2 = 01), data 0: tdi = 1 | 1 << 1 = 3: rx = 0A 03 00 00 00 00.
    APACC, write of 0x20000000 to address 4: tdi = 0x20000000 << 3 | 1 << 1 = 0x100000002: rx = 0B 02 00 00 00 01.
Message bits are counted one way, as the controller sends them: 8 for the instruction, 32 or 40 for the data.

READER  sigrok's own. It prints each state when the next rising edge comes (so not the last Run-Test/Idle), and at Update-IR and Update-DR what was on tdi and tdo at the rising edges, as
    bits, highest first, and as a hex number with the number of bits."""
ID, WIRES, IDLE = "jtag", ["tck", "tms", "tdi", "tdo"], {"tck": 0, "tms": 0, "tdi": 0, "tdo": None}
STACK = "jtag:tdi={tdi}:tdo={tdo}:tck={tck}:tms={tms}"
SHOW = ("jtag=bitstring-tdi:bitstring-tdo:test-logic-reset:run-test/idle:select-dr-scan:capture-dr:update-dr:pause-dr:shift-dr:exit1-dr:exit2-dr"
        ":select-ir-scan:capture-ir:update-ir:pause-ir:shift-ir:exit1-ir:exit2-ir")
LIMITS = [("tck", None, 50, 500_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["tdo"]
def message(rng):
    ir = rng.choice([0xA, 0xB, 0xA, 0xB, 0xE]); r = rng.randrange
    if ir == 0xE: return dict(ir=ir, len=32, tdi=r(1 << 32), tdo=r(1 << 31) << 1 | 1)
    return dict(ir=ir, len=35, tdi=r(1 << 35), tdo=r(1 << 32) << 3 | rng.choice([2, 2, 2, 1]))
def bits(m): return 8 + (m["len"] + 7) // 8 * 8
def scan(x, tdi, tdo, n):
    """What sigrok prints from Capture to Update of one scan. x: IR or DR."""
    show = lambda way, v: "%s %s: %s (0x%x), %d bits" % (x, way, format(v, "0%db" % n), v, n)
    return ["CAPTURE-" + x] + ["SHIFT-" + x] * n + ["EXIT1-" + x, show("TDI", tdi), show("TDO", tdo)]
def printed(m, irout, drout):
    return (["SELECT-DR-SCAN", "SELECT-IR-SCAN"] + scan("IR", m["ir"], irout, 4) + ["UPDATE-IR", "SELECT-DR-SCAN"]
            + scan("DR", m["tdi"], drout, m["len"]) + ["UPDATE-DR"])
def lines(m): return printed(m, 1, m["tdo"])
def lines_alone(m): return printed(m, 15, (1 << m["len"]) - 1)                              # no device: tdo stays 1
def rx(m): return [m["ir"]] + list(m["tdi"].to_bytes((m["len"] + 7) // 8, "little"))
def duration(m): return 10_000 + (14 + m["len"]) * 1000 + 20_000
class Partner:
    """The device. It counts rising edges (the way through the states is always the same) and changes tdo 15 ns after falling edges."""
    def __init__(s, m):
        n = m["len"]; s.clk, s.n = 0, 0
        s.plan = {4 + i: 1 >> i & 1 for i in range(4)}; s.plan[8] = None
        s.plan.update({12 + i: m["tdo"] >> i & 1 for i in range(n)}); s.plan[12 + n] = None
    def see(s, ns, w):
        act = []
        if w["tck"] and not s.clk: s.n += 1
        elif s.clk and not w["tck"] and s.n in s.plan: act = [(15, {"tdo": s.plan[s.n]})]
        s.clk = w["tck"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. tdo belongs to the device and is never driven here."""
    n = m["len"]; b = lambda v, k: [(int(i == k - 1), v >> i & 1) for i in range(k)]
    q = [(1, 0), (1, 0), (0, 0), (0, 0)] + b(m["ir"], 4) + [(1, 0), (1, 0), (0, 0), (0, 0)] + b(m["tdi"], n) + [(1, 0), (0, 0)]
    t, out = 10_000, []
    for tms, tdi in q: out += [(t - 495, {"tms": tms, "tdi": tdi}), (t, {"tck": 1}), (t + 500, {"tck": 0})]; t += 1000
    return out + [(t - 495, {"tms": 0, "tdi": 0})]
