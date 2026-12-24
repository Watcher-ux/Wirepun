"""ARM ITM trace of a Cortex-M processor (printf text, values, exceptions, data watch) sent over a UART at 2 Mbaud 8N1, the usual SWO pin: one message is a short piece of trace, 3 to 8 packets, about 4 to 45 bytes.

Documents: ARMv7-M Architecture Reference Manual (DDI 0403), appendix D4 "Debug ITM and DWT packet protocol", from general knowledge; packet headers checked with the itm-decode sources
(https://docs.rs/crate/itm-decode/0.6.1/source/src/lib.rs) and sigrok's decoder. 2 Mbaud is a usual SWO rate (general knowledge). The bytes go on the wire without the frames that a TPIU can put around several streams.

WIRE   tx    processor to trace probe, rests 1; nobody answers
BYTES  start bit 0, 8 data bits least significant first, stop bit 1; 500 ns a bit. Allowed: each level at least 0.97 bits; the two ends' clocks may differ by 2 %. Bytes may follow each
  other at once. Pauses between bytes are allowed up to 10 byte times (sigrok drops a half packet after about 13).

ONE MESSAGE = packets one after the other. Each is a header byte and its payload, numbers lowest byte first. (hex; ss = payload size: 1 = 1 byte, 2 = 2 bytes, 3 = 4 bytes)
    sync        00 00 00 00 00 80: only as the first packet, in half of the messages
    software    header = port << 3 | ss (port 0..31), then what the program wrote to that port. A message has either text (port 0, 1 byte each, printable or 0A) or values (any port; the 1-byte ones 80 to FF), not both
    events      05, then one byte: bits 5..0 = counter Cyc, Fold, LSU, Sleep, Exc, CPI wrapped (at least one)
    exception   0E, exception number, then f0 (+ 01 if the number is above FF), f = 1 entered, 2 left, 3 returned to
    PC sample   17, program counter, 4 bytes, even
    data watch  comparator c = 0..3:   84 + 10 c + ss, data that was read, 1, 2 or 4 bytes       8C + 10 c + ss, data that was written       47 + 10 c, address of the instruction, 4 bytes, even
                                       4E + 10 c, the low 2 bytes of the data's address
    time        short: t0, t = 1..6, one byte.     long: C0 + 10 r, r = 0..3 (0 exact, 1 to 3 delayed), then the time in 1 to 4 bytes of 7 bits, lowest first, bit 7 = 1 when another byte follows; no more bytes than needed
    overflow    70
There is no checksum. Left out: the 1-byte PC sample "sleeping" (15 00), on which sigrok's decoder stops with an error, and global timestamps and extension packets, which it doesn't know.
m = [packet, ...], each packet the list of its bytes.
TALK    the chip is the processor's trace port.   LISTEN  the chip is the trace probe.
rx = every byte as it came, the sync packet included (it is a packet like the others, carried in ordinary UART bytes; so it counts among the message's bits too).
    Example: "Hi" on port 0, SysTick (15 = 0F) entered, 300 = 2 * 128 + 44 clocks later -> m = [[01, 48], [01, 69], [0E, 0F, 10], [C0, AC, 02]] -> 01 48 01 69 0E 0F 10 C0 AC 02.
READER  sigrok's uart decoder prints each byte in hex and framing errors, so every byte is compared; its arm_itm decoder prints each packet in words, times added up. It holds text back until a value or a long pause comes, so
  text is only compared through the bytes; that is why text and values don't mix here. It prints each 00 of the sync packet, and then the whole packet, as "Unhandled sync"."""
ID, WIRES, IDLE = "arm_itm", ["tx"], {"tx": 1}
STACK = "uart:rx={tx}:baudrate=2000000,arm_itm"
SHOW = "uart=rx-data:rx-warnings,arm_itm"
BIT = 500
LIMITS = [("tx", None, BIT * .97, None)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
EXCEPTIONS = {2: "NMI", 3: "HardFault", 4: "MemManage", 5: "BusFault", 6: "UsageFault", 11: "SVCall", 12: "Debug Monitor", 14: "PendSV", 15: "SysTick"}
def message(rng):
    r = rng.randrange; num = lambda n: [r(256) for _ in range(n)]; text = rng.random() < .5; out = [[0] * 5 + [0x80]] if rng.random() < .5 else []
    for _ in range(rng.randint(3, 8)):
        k = rng.random(); s = rng.randint(1, 3); c = r(4) << 4; pc = [r(128) * 2] + num(2) + [rng.choice([8, 8, 0x20])]
        if k < .4 and text: out.append([1, rng.choice(list(range(32, 127)) + [10] * 5)])
        elif k < .4: out.append([rng.choice([0, 0, r(32)]) << 3 | s] + (num([0, 1, 2, 4][s]) if s > 1 else [r(128) | 128]))
        elif k < .45: out.append([5, rng.randint(1, 63)])
        elif k < .6: e = rng.choice(list(EXCEPTIONS) + [16 + r(68), 16 + r(68), 16 + r(400)]); out.append([0x0E, e & 255, rng.randint(1, 3) << 4 | e >> 8])
        elif k < .68: out.append([0x17] + pc)
        elif k < .78: out.append([0x84 | r(2) << 3 | c | s] + num([0, 1, 2, 4][s]))
        elif k < .82: out.append([0x47 | c] + pc if r(2) else [0x4E | c] + num(2))
        elif k < .88: out.append([rng.randint(1, 6) << 4])
        elif k < .97:
            t = r(1 << rng.choice([7, 14, 14, 21, 27])); p = [t & 127]
            while t > 127: t >>= 7; p[-1] |= 128; p.append(t & 127)
            out.append([0xC0 | rng.choice([0, 0, 0, 1, 2, 3]) << 4] + p)
        else: out.append([0x70])
    return out
def rx(m): return [b for p in m for b in p]
def bits(m): return 8 * len(rx(m))
def words(m):
    """What arm_itm says for each packet: a list of lines."""
    time, mode, out = 0, None, []; num = lambda p: "0x" + bytes(p[:0:-1]).hex()
    for p in m:
        h = p[0]; c = h >> 4 & 3
        if h == 0: out.append(["Unhandled sync: 00 00 00 00 00 80"])
        elif h == 0x70: out.append(["Overflow"])
        elif h & 15 == 0:
            time += h >> 4 if h < 0x80 else sum((b & 127) << 7 * i for i, b in enumerate(p[1:]))
            out.append(["Timestamp: %d (%s)" % (time, "exact" if h < 0x80 else ["exact", "timestamp delayed", "event delayed", "event and timestamp delayed"][c])])
        elif h & 4 == 0: out.append([] if h & 3 == 1 and p[1] < 128 else ["%d: %s" % (h >> 3, num(p))])
        elif h == 5: out.append(["DWT events:" + "".join(" " + n for i, n in enumerate("Cyc Fold LSU Sleep Exc CPI".split()) if p[1] >> 5 - i & 1)])
        elif h == 0x0E:
            e = p[1] | (p[2] & 1) << 8; e = EXCEPTIONS.get(e, "IRQ %d" % (e - 16)); f = p[2] >> 4
            out.append(([mode] if mode else []) + [["", "Enter: ", "Exit: ", "Resume: "][f] + e]); mode = None if f == 2 else e           # the mode that ends, then the event
        elif h == 0x17: out.append(["PC: " + num(p)])
        elif h & 0x80: out.append(["Watchpoint %d: %s data %s" % (c, "Write" if h & 8 else "Read", num(p))])
        else: out.append(["Watchpoint %d: %s" % (c, "PC " + num(p) if h & 15 == 7 else "address 0x????" + num(p)[2:])])
    return out
def lines(m):
    out = []
    for p, say in zip(m, words(m)):                                 # a packet's words come just before its last byte
        for b in p[:-1]: out += ["Unhandled sync: 00"] * (p[0] == 0) + ["%02X" % b]
        out += say + ["%02X" % p[-1]]
    return out
def duration(m): return BIT * (10 * len(rx(m)) + 20) + 30_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 10 * BIT, []
    for b in rx(m):
        for x in [0] + [b >> i & 1 for i in range(8)] + [1]: out.append((t, {"tx": x})); t += BIT
    return out
