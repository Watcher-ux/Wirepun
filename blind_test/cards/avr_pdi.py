"""AVR PDI: the two-wire program and debug interface of Atmel's XMEGA chips. One message is the start of the clock and one whole instruction
from the programmer, with the device's answer if the instruction reads something. Clock 1 MHz.

Documents: Atmel AVR1612 "PDI programming driver" (dtsheet.com/doc/1403279), the PDI notes at dragonmux.github.io/tempest/pdi.html, the PDI part of
LUFA's AVRISP-MKII programmer (XPROGTarget.c), and sigrok's recording of a JTAG ICE III reading an ATxmega128A1 (sigrok-dumps, avr_pdi/atxmega128a1),
whose timing was measured for this card. The XMEGA manual itself could not be read; the 10 MHz upper clock limit is general knowledge.

WIRES
  reset  the clock (PDI_CLK, on the RESET pin). Always driven by the programmer. Rests at 1.
  data   both ways, one side at a time. Rests at 1. In the change of direction nobody drives it and it reads 1 (pull-up).
CLOCK  500 ns high, 500 ns low. Allowed: 50 ns to 50 us each (100 us without a clock switches the interface off, so the clock never stops inside a message).
  Whoever sends changes data at or just after a FALLING edge of the clock, and the other side takes it at the RISING edge. One clock = one bit.
FRAME  every byte is 12 bits: start bit 0, 8 data bits, least significant first, parity bit, two stop bits 1.
  Even parity: parity = XOR of the 8 data bits. Example: C2 goes out as 0  0 1 0 0 0 0 1 1  1  1 1.
  Between frames there may be any number of idle bits (data 1, clock running).

ONE MESSAGE
  1. Enabling: data is 1 and the clock starts: at least 16 idle clocks (up to 60) with data 1.
  2. The programmer's bytes, m["send"]: the opcode, then address, data or key bytes. Multi-byte numbers go lowest byte first.
  3. Only if m["reply"] is not empty: the programmer lets go of data after the second stop bit of its last frame (within 8 clocks) and keeps
     clocking. The device waits a guard time, then drives data and sends its reply bytes, back to back, in the same frames, clocked by the programmer. After its
     last second stop bit, at the next falling edge, it lets go.
     Guard time: 16 idle bits is the setting assumed here (control register = 3, as the JTAG ICE III sets it). The start bit comes after 16 to 24 idle bits.
  4. At least 8 more idle clocks. Then the clock may stop at 1 or run on; data stays 1 (driven by the programmer again or let go).

INSTRUCTIONS (a, n = number of bytes less one, 0 to 3; r = register 0 to 2; p = pointer mode 0 to 2)
  LDS  0000 aann  + address (a+1 bytes)                       reply n+1 bytes      load from an address
  LD   0010 ppnn                                              reply n+1 bytes      load through the pointer
  STS  0100 aann  + address (a+1 bytes) + data (n+1 bytes)    no reply             store to an address
  ST   0110 ppnn  + data (n+1 bytes)                          no reply             store through the pointer, or set it (p = 2)
  LDCS 1000 00rr                                              reply 1 byte         read a control register
  STCS 1100 00rr  + 1 byte                                    no reply             write a control register
  REPEAT 1010 00nn + count (n+1 bytes)                        no reply
  KEY  1110 0000  + 8 bytes, always FF 88 D8 CD 45 AB 89 12   no reply
  Each instruction is a message of its own here; REPEAT's effect on a following one does not occur.
EXAMPLES  send 0C CA 01 00 01, reply 00: LDS from 0x010001CA gives 00.   send C2 03: control register = 3.   send 82, reply 03.

m = {"send": [1 to 9 bytes], "reply": [0 to 4 bytes]}
TALK    the chip is the programmer; class Partner is the device. It answers only if all bytes of the instruction came with correct frames.
LISTEN  the chip is the device: it takes in the programmer's bytes and, if m["reply"] is not empty, sends it after the guard time. The reply is what
  the device's memory or register holds, so its host knows m["reply"] before; how long an instruction is follows from its opcode. The programmer sends its
  bytes back to back, and then clocks on long enough for the latest allowed reply.
rx = the programmer's bytes, m["send"], in order, without start, parity and stop bits. For the first example: 0C CA 01 00 01.
sigrok prints for every byte its start bit, value, parity and stop bit, then the instruction, its numbers, and the whole command once complete."""
ID, WIRES, IDLE = "avr_pdi", ["reset", "data"], {"reset": 1, "data": 1}
STACK = "avr_pdi:reset={reset}:data={data}"
SHOW = "avr_pdi=start-bit:data-bit:parity-ok:parity-err:stop-ok:stop-err:break:opcode:data-prog:data-dev:pdi-break:cmd-data"
LIMITS = [("reset", None, 50, 50_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["data"]
KEY = [0xFF, 0x88, 0xD8, 0xCD, 0x45, 0xAB, 0x89, 0x12]
def message(rng):
    some = lambda n: [rng.randrange(256) for _ in range(n)]
    op = rng.choice(["LDS", "LDS", "STS", "STS", "LD", "ST", "LDCS", "STCS", "REPEAT", "KEY"])
    a, n, r, p = rng.choice([3, 3, 3, 0, 1, 2]), rng.randrange(4), rng.randrange(3), rng.randrange(3)        # XMEGA addresses usually have 4 bytes
    if op == "LDS": return dict(send=[a << 2 | n] + some(a + 1), reply=some(n + 1))
    if op == "STS": return dict(send=[0x40 | a << 2 | n] + some(a + 1) + some(n + 1), reply=[])
    if op == "LD": return dict(send=[0x20 | p << 2 | n], reply=some(n + 1))
    if op == "ST": return dict(send=[0x60 | p << 2 | n] + some(n + 1), reply=[])
    if op == "LDCS": return dict(send=[0x80 | r], reply=some(1))
    if op == "STCS": return dict(send=[0xC0 | r] + some(1), reply=[])
    if op == "REPEAT": return dict(send=[0xA0 | n] + some(n + 1), reply=[])
    return dict(send=[0xE0] + KEY, reply=[])
def bits(m): n = len(m["send"]) + len(m["reply"]); return 8 * (n + (n + 7) // 8)                             # bytes and parity bits
def shape(op):
    """What an opcode asks for: (text, start of the command line, [sizes of the numbers that the programmer sends], bytes of the reply)."""
    k, a, n = op >> 5, (op >> 2 & 3) + 1, (op & 3) + 1; ptr = ["*(ptr)", "*(ptr++)", "ptr", ""][a - 1]; reg = ["status", "reset", "ctrl", ""][op & 3]
    return [("LDS a%d, m%d" % (a, n), "LDS", [a], n), ("LD %s m%d" % (ptr, n), "LD " + ptr, [], n), ("STS a%d, i%d" % (a, n), "STS", [a, n], 0),
            ("ST %s i%d" % (ptr, n), "ST " + ptr, [n], 0), ("LDCS %s, m1" % reg, "LDCS " + reg, [], 1), ("REPEAT i%d" % n, "REPEAT", [n], 0),
            ("STCS %s, i1" % reg, "STCS " + reg, [1], 0), ("KEY i8", "KEY", [8], 0)][k]
def lines_alone(m, reply=()):                             # nobody answers
    text, cmd, sizes, back = shape(m["send"][0]); out, todo, got = [], sizes + [back] * bool(back), []
    for i, b in enumerate(m["send"] + list(reply)):
        out += ["Start bit", "Data: %02x" % b, "Parity OK", "Stop bit"]
        if not i: out.append("Insn: " + text); continue
        got.append(b)
        if len(got) == todo[0]:
            x = "0x" + bytes(got[::-1]).hex(); out.append("Data: " + x); cmd += " " + x; got = []; todo.pop(0)
            if not todo: out.append(cmd)
    return out
def lines(m): return lines_alone(m, m["reply"])
def rx(m): return m["send"]
def frame(b): d = [b >> i & 1 for i in range(8)]; return [0] + d + [sum(d) & 1, 1, 1]
def duration(m): return 1000 * (5 + 24 + 12 * len(m["send"]) + (24 + 12 * len(m["reply"]) if m["reply"] else 0) + 12 + 90)
class Partner:
    """The device. It takes the programmer's bits at rising edges and changes data 40 ns after falling edges."""
    def __init__(s, m): s.want, s.reply, s.clk, s.f, s.got, s.wait, s.out = m["send"], m["reply"], 1, [], [], None, []
    def see(s, ns, w):
        was, s.clk = s.clk, w["reset"]
        if was == s.clk or not s.reply: return []
        if s.clk:                                         # a rising edge
            if s.wait is not None: s.wait -= 1; return []
            if s.f or not w["data"]: s.f.append(w["data"])
            if len(s.f) == 12:
                b = sum(x << i for i, x in enumerate(s.f[1:9])); s.got.append(b if s.f == frame(b) else None); s.f = []
                if s.got == s.want: s.wait = 18; s.out = [x for b in s.reply for x in frame(b)] + [None]
            return []
        if s.wait is not None and s.wait <= 0 and s.out: return [(40, {"data": s.out.pop(0)})]
        return []
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    d = [1] * 24 + [x for b in m["send"] for x in frame(b)]
    if m["reply"]: d += [None] * (26 + 12 * len(m["reply"]))
    t, out = 5000, []
    for x in d + [1] * 12: out += [(t, {"reset": 0, "data": x}), (t + 500, {"reset": 1})]; t += 1000
    return out
