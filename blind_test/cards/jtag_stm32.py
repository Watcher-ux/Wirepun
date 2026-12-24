"""STM32 debug port on JTAG: one complete register access through the STM32's chain of two JTAG ports: an instruction scan (9 bits) and then a data scan (33 or 36 bits), data both ways, TCK at 1 MHz.

Documents: STM32F1 reference manual RM0008, "STM32F10xxx JTAG TAP connection" (two ports in a row, the boundary scan port put on BYPASS), from general knowledge; lengths and identity numbers checked with OpenOCD's stm32f1x.cfg
(https://www.olimex.com/Products/ARM/ST/STM32-P107/resources/stm32f1x.cfg). ARM Debug Interface ADIv5 (IHI 0031) for the registers and IEEE 1149.1 for the state machine: general knowledge. Edges and times: ARM DSTREAM design
reference DUI 0499, table 3-1 (https://documentation-service.arm.com/static/5ea6ec8b9931941038df05a3). 1 MHz is a usual start speed of debug probes (general knowledge).

WIRES
    tck   clock, driven by the controller (debug probe), rests 0
    tms   mode select, driven by the controller, rests 0
    tdi   data to the STM32, driven by the controller, rests 0
    tdo   data from the STM32, driven by the STM32 only while it shifts; otherwise nobody drives it and a pull-up holds it at 1
EDGES  the STM32 takes tms and tdi on the RISING edge of tck; the controller changes them on the falling edge. The STM32 changes tdo on the FALLING edge of tck; the controller takes it on the next rising edge.
    Everything goes LEAST significant bit first.

THE CHAIN  Inside the STM32, tdi goes to the boundary scan port (5-bit instructions), from there to the Cortex-M debug port (4-bit instructions), and from there to tdo. So the first bits of a scan are the debug port's:
    instruction scan, 9 bits:  tdi = 4 bits for the debug port, then 5 ones = BYPASS for the boundary scan port: as a number 1F0 + the 4-bit instruction (hex).
                               tdo = always the number 011: each port sends a 1 and then zeros, so 1 0 0 0  1 0 0 0 0 in the order on the wire.
    data scan, N = 33 or 36:   the debug port's register (32 or 35 bits) first, then 1 bit of the boundary scan port's BYPASS register, which is always 0 on tdo, and here 0 on tdi.

THE STATES  At each rising edge both ports go to their next state, chosen by tms. Before and after a message they are in Run-Test/Idle (the reset, five clocks with tms = 1 when a probe is plugged in, happened long before).
    One message, by rising edges:
      edge            tms                 tdi                 state after the edge
      1               1                   0                   Select-DR-Scan
      2               1                   0                   Select-IR-Scan
      3               0                   0                   Capture-IR
      4               0                   0                   Shift-IR
      5 to 13         0 ... 0, last 1     instruction bits    Shift-IR, after edge 13: Exit1-IR           (a bit is shifted at each of these edges, the last one with tms = 1)
      14              1                   0                   Update-IR
      15              1                   0                   Select-DR-Scan
      16              0                   0                   Capture-DR
      17              0                   0                   Shift-DR
      18 to 17+N      0 ... 0, last 1     data bits           Shift-DR, after edge 17+N: Exit1-DR
      18+N            1                   0                   Update-DR
      19+N            0                   0                   Run-Test/Idle
    That is 52 or 55 clocks. Then tck stops at 0, with tms 0 and tdi 0. No pauses inside.
    tdo: the falling edge after edge 4 puts the first instruction-scan bit there, taken by the controller at edge 5; and so on; the falling edge after edge 13 lets tdo go. In the same way the falling edge after edge 17 brings the first
    data bit, the one after edge 17+N lets go.

THE REGISTERS (debug port instruction, hex)
    E  IDCODE  N = 33. tdo: the identity number, 3BA00477 (Cortex-M3) or 4BA00477 (Cortex-M4). tdi: ignored, here 0
    A  DPACC   N = 36. tdi, as a number: bit 0 = RnW (1 = read), bits 2-1 = register address A3-A2, bits 34-3 = 32 data bits (0 for a read), bit 35 = 0. tdo: bits 2-0 = acknowledge, bits 34-3 = 32 data bits, both of the
    B  APACC            access BEFORE this one, bit 35 = 0. The acknowledge is 2 (OK/FAULT) or 1 (WAIT, the data is then 0 here).
    DPACC addresses here: 1 CTRL/STAT, 2 SELECT, 3 RDBUFF (only read). APACC addresses: 0 CSW, 1 TAR, 3 DRW. There is no checksum. The other two instructions, ABORT and BYPASS, are not in this card.
    So for DPACC and APACC the answer doesn't depend on what comes in now. Between IDCODE and the other two it does depend on the instruction just received, as in the real STM32, which holds them all; in this test the listening side
    is told the one answer that will be read (m["tdo"]).

TIMES  nominal tck 500 ns high, 500 ns low. Allowed: 50 ns to 500 us each. tms and tdi steady from 20 ns before to 20 ns after each rising edge of tck. tdo steady from 15 ns before to 6 ns after it: so at 1 MHz the STM32 has 485 ns
    after the falling edge. The card's STM32 answers after 15 ns.

MESSAGE  m = {"ir": the whole 9-bit instruction, 1FE, 1FA or 1FB, "len": N, "tdi": number sent to the STM32, "tdo": number the STM32 sends in the data scan}, both N bits with the bypass bit on top.
TALK    the chip is the controller: it drives tck, tms, tdi. The card's partner is the STM32.
LISTEN  the chip is the STM32's two ports together: it follows the clocks, drives tdo in both scans (011 in 9 bits, then m["tdo"] in N bits), lets go of it at all other times, and takes in both tdi streams.
rx = the instruction as two bytes, low byte first, then the tdi number of the data scan, lowest byte first, 5 bytes for both N (unused top bits 0).
    Example: DPACC, read of CTRL/STAT: tdi = 1 | 1 << 1 = 3: rx = FA 01 03 00 00 00 00.   APACC, write of 20000000 to TAR: tdi = 20000000 << 3 | 1 << 1 = 100000002: rx = FB 01 02 00 00 00 01.
Message bits are counted one way, as the controller sends them: 16 for the instruction, 40 for the data.

READER  sigrok's jtag decoder prints each state when the next rising edge comes (so not the last Run-Test/Idle), and at Update-IR and Update-DR what was on tdi and tdo, as bits, highest first, and as a hex number with the number of
    bits: so every bit is compared. Its jtag_stm32 decoder adds the names of the instructions, the parts of the identity number (its version name is UNKNOWN for 4BA00477, and it leaves the top bit out of the 7-bit identity code) and what a DPACC or APACC scan asks and answers."""
ID, WIRES, IDLE = "jtag_stm32", ["tck", "tms", "tdi", "tdo"], {"tck": 0, "tms": 0, "tdi": 0, "tdo": None}
STACK = "jtag:tdi={tdi}:tdo={tdo}:tck={tck}:tms={tms},jtag_stm32"
SHOW = ("jtag=bitstring-tdi:bitstring-tdo:test-logic-reset:run-test/idle:select-dr-scan:capture-dr:update-dr:pause-dr:shift-dr:exit1-dr:exit2-dr"
        ":select-ir-scan:capture-ir:update-ir:pause-ir:shift-ir:exit1-ir:exit2-ir,jtag_stm32")
LIMITS = [("tck", None, 50, 500_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["tdo"]
NAMES = {0x1FE: "IDCODE", 0x1FA: "DPACC", 0x1FB: "APACC"}
def message(rng):
    ir = rng.choice([0x1FE, 0x1FA, 0x1FA, 0x1FB, 0x1FB])
    if ir == 0x1FE: return dict(ir=ir, len=33, tdi=0, tdo=rng.choice([0x3BA00477, 0x3BA00477, 0x4BA00477]))
    a = rng.choice([1, 2, 3] if ir == 0x1FA else [0, 1, 3]); read = 1 if ir == 0x1FA and a == 3 else rng.randrange(2); wait = rng.random() < .2
    return dict(ir=ir, len=36, tdi=(0 if read else rng.randrange(1 << 32)) << 3 | a << 1 | read, tdo=1 if wait else rng.randrange(1 << 32) << 3 | 2)
def bits(m): return 16 + 40
def scan(x, tdi, tdo, n, name):
    """What sigrok prints from Capture to Update of one scan. x: IR or DR. name: what jtag_stm32 adds after each of the two numbers."""
    show = lambda way, v: "%s %s: %s (0x%x), %d bits" % (x, way, format(v, "0%db" % n), v, n)
    return ["CAPTURE-" + x] + ["SHIFT-" + x] * n + ["EXIT1-" + x, show("TDI", tdi)] + name[0] + [show("TDO", tdo)] + name[1]
def printed(m, irout, drout):
    name = NAMES[m["ir"]]; v = drout & 0xFFFFFFFF
    if name == "IDCODE":
        who = "ARM Ltd." if v >> 8 & 15 == 4 and v >> 1 & 63 == 0x3B else "UNKNOWN"; ver = {3: "JTAG-DP", 2: "SW-DP"}.get(v >> 28, "UNKNOWN"); part = {0xBA00: "JTAG-DP", 0xBA10: "SW-DP"}.get(v >> 12 & 0xFFFF, "UNKNOWN")
        up = [], ["Reserved", "Continuation code: 0x%x" % (v >> 8 & 15), "Identity code: 0x%x" % (v >> 1 & 63), "Manufacturer: " + who, "Part: " + part, "Version: " + ver, "BYPASS (BS TAP)", "IDCODE: 0x%x (%s: %s/%s)" % (v, who, ver, part)]
    else:
        a = m["tdi"] >> 1 & 3; a = ["Reserved", "DP CTRL/STAT", "DP SELECT", "DP RDBUFF"][a] if name == "DPACC" else format(a, "02b")
        up = (["New transaction: DATA: 0x%x, A: %s, RnW: %s request" % (m["tdi"] >> 3 & 0xFFFFFFFF, a, ["Write", "Read"][m["tdi"] & 1])],
              ["Previous transaction result: DATA: 0x%x, ACK: %s" % (drout >> 3 & 0xFFFFFFFF, {1: "WAIT", 2: "OK/FAULT"}.get(drout & 7, "Reserved"))])
    return (["SELECT-DR-SCAN", "SELECT-IR-SCAN"] + scan("IR", m["ir"], irout, 9, (["IR (BS TAP): BYPASS", "IR (M3 TAP): " + name, "IR: " + name], [])) + ["UPDATE-IR", "SELECT-DR-SCAN"]
            + scan("DR", m["tdi"], drout, m["len"], up) + ["UPDATE-DR"])
def lines(m): return printed(m, 0x11, m["tdo"])
def lines_alone(m): return printed(m, 0x1FF, (1 << m["len"]) - 1)                              # no STM32: tdo stays 1
def rx(m): return list(m["ir"].to_bytes(2, "little") + m["tdi"].to_bytes(5, "little"))
def duration(m): return 10_000 + (19 + m["len"]) * 1000 + 20_000
class Partner:
    """The STM32. It counts rising edges (the way through the states is always the same) and changes tdo 15 ns after falling edges."""
    def __init__(s, m):
        n = m["len"]; s.clk, s.n = 0, 0
        s.plan = {4 + i: 0x11 >> i & 1 for i in range(9)}; s.plan[13] = None
        s.plan.update({17 + i: m["tdo"] >> i & 1 for i in range(n)}); s.plan[17 + n] = None
    def see(s, ns, w):
        act = []
        if w["tck"] and not s.clk: s.n += 1
        elif s.clk and not w["tck"] and s.n in s.plan: act = [(15, {"tdo": s.plan[s.n]})]
        s.clk = w["tck"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. tdo belongs to the STM32 and is never driven here."""
    n = m["len"]; b = lambda v, k: [(int(i == k - 1), v >> i & 1) for i in range(k)]
    q = [(1, 0), (1, 0), (0, 0), (0, 0)] + b(m["ir"], 9) + [(1, 0), (1, 0), (0, 0), (0, 0)] + b(m["tdi"], n) + [(1, 0), (0, 0)]
    t, out = 10_000, []
    for tms, tdi in q: out += [(t - 495, {"tms": tms, "tdi": tdi}), (t, {"tck": 1}), (t + 500, {"tck": 0})]; t += 1000
    return out + [(t - 495, {"tms": 0, "tdi": 0})]
