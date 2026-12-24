"""ARM ETMv3 instruction trace of a Cortex-M processor, sent over a UART at 2 Mbaud 8N1: one message is a short piece of trace from "tracing switched on" on, 14 to about 35 bytes.

Document: ARM IHI 0014Q "Embedded Trace Macrocell architecture specification", chapter 7 "ETMv3 signal protocol" (alternative branch encoding, no cycle counts, no context ID, no data trace,
the way a Cortex-M3 does it); written from general knowledge of it and checked against sigrok's decoder, which names the same tables. 2 Mbaud is a usual rate for a one-wire trace
output (general knowledge). The bytes go on the wire as sigrok's decoder takes them, the ETM stream alone, without the frames that a TPIU can put around several streams.

WIRE   tx    processor to trace probe, rests 1; nobody answers
BYTES  start bit 0, 8 data bits least significant first, stop bit 1; 500 ns a bit. Allowed: each level at least 0.97 bits; the two ends' clocks may differ by 2 %. Bytes may follow each
  other at once. Pauses between bytes are allowed up to 10 byte times (sigrok drops a half packet after 16).

ONE MESSAGE = packets one after the other: A-sync, I-sync, then 2 to 6 of the others.  Bits are written highest first.
    A-sync     00 00 00 00 00 80
    I-sync     08, information byte, then the 32-bit start address, lowest byte first, with bit 0 = 1 for Thumb state.
               Information byte: 0 rr 0 0 0 0 1, rr = reason: 1 tracing enabled, 2 after overflow, 3 exit from debug
    P-header   how many instructions ran.  1NEEEE00: E (0..15) executed, then N (0 or 1) not executed because of its condition; never both 0
               or 1000FG10: two instructions, F = 1: the first was not executed, G = 1: the second was not executed
    branch     to address A (even), 1 to 5 bytes; c = 1 means that another address byte follows:
               byte 1  c A6..A1 1     bytes 2 to 4, when not the last:  1 and the next 7 bits (A13..A7, A20..A14, A27..A21)     when the last:  0 x and the next 6 bits
               byte 5  0 x 0 1 A31..A28
               Only as many bytes as needed: 1, 2, 3, 4 bytes reach up to A6, A12, A19, A26; the bits above are those of the last branch or I-sync address.
               x = 1: an exception byte follows: 0 0 C E3..E0 0, E = exception number, C = 1: the last instruction was cancelled. Such a branch has at least 2 address bytes.
    return from exception   76          trigger   0C
There is no checksum.
m = {"reason": 1..3, "pc": start address, "trace": [item, ...]}; an item is ["run", E, N], ["two", F, G], ["branch", address, None or [E, C]], ["return"] or ["trigger"].
packets(m) below makes the bytes, one list a packet. Addresses lie in 08000000..0803FFFE or 20000000..20004FFE; exception numbers are 1..15 (see READER).
TALK    the chip is the processor's trace port.   LISTEN  the chip is the trace probe.
rx = every byte as it came, the A-sync included (it is a packet like the others, carried in ordinary UART bytes; so it counts among the message's bits too).
    Example: m = {"reason": 1, "pc": 0x08000100, "trace": [["run", 3, 1], ["branch", 0x08000124, None], ["branch", 0x08000200, [15, 0]]]}
    -> 00 00 00 00 00 80 08 21 01 01 00 08 CC 25 81 44 1E. (124 differs from 100 only in A6..A1: one byte. 200 needs A9: two bytes, x = 1, then SysTick = 15.)
READER  sigrok's uart decoder prints each byte in hex and framing errors, its arm_etmv3 decoder each packet in words. Two things that it reads wrongly don't come: exception numbers above 15
  (their second byte), and one-byte branches where A6 goes from 1 to 0 (it keeps the old 1). Its own guess of the program counter needs the program's file and is not shown."""
ID, WIRES, IDLE = "arm_etmv3", ["tx"], {"tx": 1}
STACK = "uart:rx={tx}:baudrate=2000000,arm_etmv3:branch_enc=alternative"
SHOW = "uart=rx-data:rx-warnings,arm_etmv3=trace:branch:exception:execution:data"
BIT = 500
LIMITS = [("tx", None, BIT * .97, None)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    def far(): return rng.choice([0x08000000 + 2 * rng.randrange(1 << 17)] * 4 + [0x20000000 + 2 * rng.randrange(0x2800)])
    pc = last = far(); out = []
    for _ in range(rng.randint(2, 6)):
        k = rng.random()
        if k < .35: e = rng.randrange(16); out.append(["run", e, rng.randrange(2) if e else 1])
        elif k < .45: out.append(["two", rng.randrange(2), rng.randrange(2)])
        elif k < .9:
            exc = [rng.randint(1, 15), rng.randrange(2)] if rng.random() < .25 else None
            while True:
                a = far() if rng.random() < .3 else last & ~((1 << (w := rng.choice([7, 10, 13]))) - 1) | 2 * rng.randrange(1 << w - 1)
                if exc or a >> 7 != last >> 7 or not last & ~a & 64: break
            if a >> 28 == 2: a &= ~0x8000; a = a if a < 0x20005000 else a & ~0x7000
            if not exc and a >> 7 == last >> 7 and last & ~a & 64: a |= 64
            last = a; out.append(["branch", a, exc])
        else: out.append(["return"] if k < .96 else ["trigger"])
    return dict(reason=rng.randint(1, 3), pc=pc, trace=out)
def packets(m):
    out = [[0, 0, 0, 0, 0, 0x80], [8, m["reason"] << 5 | 1] + list((m["pc"] | 1).to_bytes(4, "little"))]; last = m["pc"]
    for kind, *x in m["trace"]:
        if kind == "run": out.append([0x80 | x[1] << 6 | x[0] << 2])
        elif kind == "two": out.append([0x82 | x[0] << 3 | x[1] << 2])
        elif kind == "return": out.append([0x76])
        elif kind == "trigger": out.append([0x0C])
        else:
            a, exc = x; n = next(n for n, top in ((1, 7), (2, 13), (3, 20), (4, 27), (5, 32)) if a >> top == last >> top and not (exc and n == 1)); last = a
            p = [(a & 0x7E | 1)] + [a >> 7 * i & 127 for i in range(1, n)]
            if n > 1: p[-1] = (p[-1] & 63 if n < 5 else p[-1] | 16) | (64 if exc else 0)
            out.append([b | 128 for b in p[:-1]] + p[-1:] + ([exc[1] << 5 | exc[0] << 1] if exc else []))
    return out
def rx(m): return [b for p in packets(m) for b in p]
def bits(m): return 8 * len(rx(m))
NAMES = "IRQ1 IRQ2 IRQ3 IRQ4 IRQ5 IRQ6 IRQ7 IRQ0 UsageFault NMI SVC DebugMon MemManage PendSV SysTick".split()
def lines(m):
    say = ["Synchronization", "I-Sync: %s, PC 0x%08x, thumb state" % (["", "Tracing enabled", "After overflow", "Exit from debug"][m["reason"]], m["pc"])]
    for kind, *x in m["trace"]:
        if kind == "run": say.append("%d instructions executed" % x[0] + ", 1 skipped due to condition codes" * x[1])
        elif kind == "two": say.append("Instruction 1 %s, instruction 2 %s" % tuple(["executed", "skipped"][i] for i in x))
        elif kind == "return": say.append("Exception exit")
        elif kind == "trigger": say.append("Trigger event")
        else: say.append("Branch to 0x%08x" % x[0] + (", exception " + NAMES[x[1][0] - 1] + ", instr cancelled" * x[1][1] if x[1] else ""))
    return [y for p, s in zip(packets(m), say) for y in ["%02X" % b for b in p[:-1]] + [s, "%02X" % p[-1]]]        # a packet's words come just before its last byte
def duration(m): return BIT * (10 * len(rx(m)) + 20) + 30_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 10 * BIT, []
    for b in rx(m):
        for x in [0] + [b >> i & 1 for i in range(8)] + [1]: out.append((t, {"tx": x})); t += BIT
    return out
