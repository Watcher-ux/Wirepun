"""MIPS EJTAG (debug port of MIPS processors, such as PIC32 and router chips) on JTAG: one complete register access: an instruction scan (5 bits) and then a data scan (32 or 33 bits), data both ways, TCK at 1 MHz.

Documents: OpenOCD's list of EJTAG instruction codes and control register bits (https://openocd.org/doc-release/doxygen/mips__ejtag_8h_source.html); patent US7065675 on the Fastdata register (5-bit instructions, SPrAcc shifted before
the data). IEEE 1149.1 for the state machine. General knowledge, from MIPS' EJTAG specification MD00047: the instruction scan's answer 00001, registers of 32 bits. Edges and times: ARM DSTREAM design reference DUI 0499, table 3-1
(https://documentation-service.arm.com/static/5ea6ec8b9931941038df05a3); 1 MHz is a usual start speed of debug probes (general knowledge).

WIRES
    tck   clock, driven by the controller (debug probe), rests 0
    tms   mode select, driven by the controller, rests 0
    tdi   data to the processor, driven by the controller, rests 0
    tdo   data from the processor, driven by the processor only while it shifts; otherwise nobody drives it and a pull-up holds it at 1
EDGES  the processor takes tms and tdi on the RISING edge of tck; the controller changes them on the falling edge. The processor changes tdo on the FALLING edge of tck; the controller takes it on the next rising edge.
    Everything goes LEAST significant bit first.

THE STATES  At each rising edge the processor's port goes to its next state, chosen by tms. Before and after a message it is in Run-Test/Idle (the reset, five clocks with tms = 1 when a probe is plugged in, happened long before).
    One message, by rising edges; N = 32 or 33 for the data:
      edge            tms                 tdi                 state after the edge
      1               1                   0                   Select-DR-Scan
      2               1                   0                   Select-IR-Scan
      3               0                   0                   Capture-IR
      4               0                   0                   Shift-IR
      5 to 9          0 0 0 0 1           instruction bits    Shift-IR, after edge 9: Exit1-IR           (a bit is shifted at each of these edges, the last one with tms = 1)
      10              1                   0                   Update-IR
      11              1                   0                   Select-DR-Scan
      12              0                   0                   Capture-DR
      13              0                   0                   Shift-DR
      14 to 13+N      0 ... 0, last 1     data bits           Shift-DR, after edge 13+N: Exit1-DR
      14+N            1                   0                   Update-DR
      15+N            0                   0                   Run-Test/Idle
    That is 47 or 48 clocks. Then tck stops at 0, with tms 0 and tdi 0. No pauses inside.
    tdo: the falling edge after edge 4 puts the first instruction-scan bit there, taken by the controller at edge 5; and so on; the falling edge after edge 9 lets tdo go. In the same way the falling edge after edge 13 brings the first
    data bit, the one after edge 13+N lets go. In the instruction scan the processor always sends the five bits 1 0 0 0 0 (the number 1, lowest bit first).

THE REGISTERS (instruction codes in hex)
    01 IDCODE     N = 32. tdo: the processor's identity number, whose bit 0 is always 1. tdi: ignored, any value
    03 IMPCODE    N = 32. tdo: what the debug port can do, any value. tdi: ignored, any value
    08 ADDRESS    N = 32. tdo: address of the processor's pending access. tdi: a new address, any value
    09 DATA       N = 32. tdo: data the processor wrote. tdi: data for it
    0A CONTROL    N = 32. EJTAG control register. The bits 31..29, 23..18, 16..12 and 3 are used here (Rocc, Psz, VPED, Doze, Halt, PerRst, PRnW, PrAcc, PrRst, ProbEn, ProbTrap, IsaOnDebug, EjtagBrk, DM), each any value; the others are 0
    0E FASTDATA   N = 33. bit 0 (first on the wire) = SPrAcc, bits 32..1 = 32 data bits, on both wires
    There is no checksum.
    Which register answers depends on the instruction just received, as in a real processor, which holds them all; in this test the listening side is told the one answer that will be read (m["tdo"]).

TIMES  nominal tck 500 ns high, 500 ns low. Allowed: 50 ns to 500 us each. tms and tdi steady from 20 ns before to 20 ns after each rising edge of tck. tdo steady from 15 ns before to 6 ns after it: so at 1 MHz the processor has 485 ns
    after the falling edge. The card's processor answers after 15 ns.

MESSAGE  m = {"ir": instruction code, "len": N, "tdi": number sent to the processor, "tdo": number the processor sends in the data scan}.
TALK    the chip is the controller: it drives tck, tms, tdi. The card's partner is the processor.
LISTEN  the chip is the processor's debug port: it follows the clocks, drives tdo in both scans (the 1 0 0 0 0, then m["tdo"], N bits), lets go of it at all other times, and takes in both tdi streams.
rx = the instruction as one byte, then the tdi number of the data scan, lowest byte first: 4 bytes for N = 32, 5 for N = 33 (the last with bit 32 in its lowest bit, the rest 0).
    Example: DATA, 12345678 to the processor: rx = 09 78 56 34 12.   FASTDATA, SPrAcc 0, data 80000001: tdi = 80000001 << 1 = 100000002: rx = 0E 02 00 00 00 01.
Message bits are counted one way, as the controller sends them: 8 for the instruction, 32 or 40 for the data.

READER  sigrok's jtag decoder prints each state when the next rising edge comes (so not the last Run-Test/Idle), and at Update-IR and Update-DR what was on tdi and tdo, as bits, highest first, and as a hex number with the number of
    bits: so every bit is compared. Its jtag_ejtag decoder adds the instruction's name, and for FASTDATA the SPrAcc bit and the data. Register names and the control register's fields it prints one data scan too late, with the next message: not
    in a recording of one message."""
ID, WIRES, IDLE = "jtag_ejtag", ["tck", "tms", "tdi", "tdo"], {"tck": 0, "tms": 0, "tdi": 0, "tdo": None}
STACK = "jtag:tdi={tdi}:tdo={tdo}:tck={tck}:tms={tms},jtag_ejtag"
SHOW = ("jtag=bitstring-tdi:bitstring-tdo:test-logic-reset:run-test/idle:select-dr-scan:capture-dr:update-dr:pause-dr:shift-dr:exit1-dr:exit2-dr"
        ":select-ir-scan:capture-ir:update-ir:pause-ir:shift-ir:exit1-ir:exit2-ir,jtag_ejtag")
LIMITS = [("tck", None, 50, 500_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["tdo"]
NAMES = {0x01: "IDCODE: Select Device Identification (ID) register", 0x03: "IMPCODE: Select Implementation register", 0x08: "ADDRESS: Select Address register", 0x09: "DATA: Select Data register",
         0x0A: "CONTROL: Select EJTAG Control register", 0x0E: "FASTDATA: Select the Data and Fastdata registers"}
CONTROL_BITS = 0xE0FDF008
def message(rng):
    ir = rng.choice([1, 3, 8, 8, 9, 9, 0xA, 0xA, 0xE, 0xE]); n = 33 if ir == 0xE else 32; a, b = rng.randrange(1 << n), rng.randrange(1 << n)
    if ir == 0xA: a, b = a & CONTROL_BITS, b & CONTROL_BITS
    return dict(ir=ir, len=n, tdi=a, tdo=b | (ir == 1))
def bits(m): return 8 + (m["len"] + 7) // 8 * 8
def scan(x, tdi, tdo, n, name=()):
    """What sigrok prints from Capture to Update of one scan. x: IR or DR. name: what jtag_ejtag adds after each of the two numbers."""
    show = lambda way, v: "%s %s: %s (0x%x), %d bits" % (x, way, format(v, "0%db" % n), v, n)
    a, b = name or ([], []); return ["CAPTURE-" + x] + ["SHIFT-" + x] * n + ["EXIT1-" + x, show("TDI", tdi)] + a + [show("TDO", tdo)] + b
def printed(m, irout, drout):
    fast = lambda v, words: [words[v & 1], "0x%08X" % (v >> 1)]
    up = [fast(m["tdi"], "01"), fast(drout, "01")] if m["ir"] == 0xE else ()
    return (["SELECT-DR-SCAN", "SELECT-IR-SCAN"] + scan("IR", m["ir"], irout, 5, (["%s (0x%02X)" % (NAMES[m["ir"]], m["ir"])], [])) + ["UPDATE-IR", "SELECT-DR-SCAN"]
            + scan("DR", m["tdi"], drout, m["len"], up) + ["UPDATE-DR"])
def lines(m): return printed(m, 1, m["tdo"])
def lines_alone(m): return printed(m, 31, (1 << m["len"]) - 1)                              # no processor: tdo stays 1
def rx(m): return [m["ir"]] + list(m["tdi"].to_bytes((m["len"] + 7) // 8, "little"))
def duration(m): return 10_000 + (15 + m["len"]) * 1000 + 20_000
class Partner:
    """The processor. It counts rising edges (the way through the states is always the same) and changes tdo 15 ns after falling edges."""
    def __init__(s, m):
        n = m["len"]; s.clk, s.n = 0, 0
        s.plan = {4 + i: 1 >> i & 1 for i in range(5)}; s.plan[9] = None
        s.plan.update({13 + i: m["tdo"] >> i & 1 for i in range(n)}); s.plan[13 + n] = None
    def see(s, ns, w):
        act = []
        if w["tck"] and not s.clk: s.n += 1
        elif s.clk and not w["tck"] and s.n in s.plan: act = [(15, {"tdo": s.plan[s.n]})]
        s.clk = w["tck"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. tdo belongs to the processor and is never driven here."""
    n = m["len"]; b = lambda v, k: [(int(i == k - 1), v >> i & 1) for i in range(k)]
    q = [(1, 0), (1, 0), (0, 0), (0, 0)] + b(m["ir"], 5) + [(1, 0), (1, 0), (0, 0), (0, 0)] + b(m["tdi"], n) + [(1, 0), (0, 0)]
    t, out = 10_000, []
    for tms, tdi in q: out += [(t - 495, {"tms": tms, "tdi": tdi}), (t, {"tck": 1}), (t + 500, {"tck": 0})]; t += 1000
    return out + [(t - 495, {"tms": 0, "tdi": 0})]
