"""ARM TPIU: trace streams of a Cortex-M processor packed into the trace port's 16-byte frames and sent over a UART at 2 Mbaud 8N1: one message is a synchronization packet and 1 to 3 frames, 20 to 52 bytes.

Documents: ARM CoreSight Architecture Specification (IHI 0029), "Trace formatter", and the STM32 reference manuals' chapter "TPIU formatter" (https://www.manualslib.com/manual/1317428/St-Stm32l4x6.html?page=1673); what the two pages
don't say is from general knowledge, checked with https://sigrok.org/wiki/Protocol_decoder:Arm_tpiu and its decoder. 2 Mbaud is a usual rate for the one-wire trace output (general knowledge).

WIRE   tx    processor to trace probe, rests 1; nobody answers
BYTES  start bit 0, 8 data bits least significant first, stop bit 1; 500 ns a bit. Allowed: each level at least 0.97 bits; the two ends' clocks may differ by 2 %. Bytes follow each other at once, as from a real trace port;
  a pause between bytes is allowed up to 4 bits (sigrok drops the frame after more than 6).

ONE MESSAGE = FF FF FF 7F (the synchronization packet, 7FFFFFFF lowest byte first), then whole frames of 16 bytes b0 .. b15 (codes in hex).
    b0 b2 ... b14   either data: bits 7..1 are the data byte's bits 7..1, bit 0 is 0;   or a change of stream: bits 7..1 are the new stream's number, bit 0 is 1
    b1 b3 ... b13   always data, all 8 bits
    b15             one bit for each of b0 b2 ... b14 (bit 0 for b0, bit 7 for b14). For data: the bit 0 that was left out. For a change of stream: 0 = the new stream begins with the next data byte, 1 = the next byte still belongs
                    to the old stream, the new one begins after it. For a change in b14 it is 0: the new stream begins with the next frame
    Stream numbers: 1 to 6F are trace sources (here 1 = ITM, 2 = ETM, or any other), 0 = nothing: the rest of the last frame is filled with a change to stream 0 and zeros. The first b0 always names a stream.
There is no checksum. FF FF FF 7F can't occur inside frames.
m = {"runs": [[stream, [data bytes]], ...]}: 2 to 4 runs of 1 to 8 bytes, neighbours of different streams, at least one of stream 1. frames(m) below packs them the way a trace port does it: at an even place where only one byte of the
  old stream is left, the change goes first and b15 says "after the next byte".
TALK    the chip is the processor's trace port.   LISTEN  the chip is the trace probe.
rx = every byte as it came, the synchronization packet and the b15 included, still packed; they count among the message's bits too. (Unpacking is the probe's software.)
    Example: m = {"runs": [[1, [41, 42, 43]], [2, [99, 98]]]}: b0 = 03 (stream 1), b1 = 41, b2 = 42 (bit 0 = 0), b3 = 43, b4 = 05 (stream 2), b5 = 99, b6 = 01 (stream 0, after the next byte), b7 = 98, then zeros, b15 = 08
    -> FF FF FF 7F 03 41 42 43 05 99 01 98 00 00 00 00 00 00 00 08.
READER  sigrok's uart decoder prints each byte in hex and framing errors, so every byte is compared. Its arm_tpiu decoder prints, at the end of each frame, each data byte of stream 1 unpacked, and each stream's number when that stream ends."""
ID, WIRES, IDLE = "arm_tpiu", ["tx"], {"tx": 1}
STACK = "uart:rx={tx}:baudrate=2000000,arm_tpiu:stream=1"
SHOW = "uart=rx-data:rx-warnings,arm_tpiu=stream:data"
BIT = 500
LIMITS = [("tx", None, BIT * .97, None)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    runs, at = [], rng.randrange(2)
    for i in range(rng.randint(2, 4)):
        s = rng.choice([x for x in (1, 1, 2, rng.randrange(3, 0x70)) if not runs or x != runs[-1][0]]) if i != at else 1
        if i + 1 == at and s == 1: s = 2
        if runs and runs[-1][0] == s: s = 2
        runs.append([s, [rng.randrange(256) for _ in range(rng.randint(1, 8))]])
    return dict(runs=runs)
def pack(m):
    """The frames, and for each frame what happens in it: ("end", stream) or ("data", stream, byte)."""
    q = [(s, b) for s, d in m["runs"] for b in d]; now, out = 0, []
    while q:
        f, low, ev = [], 0, []
        for i in range(0, 15, 2):
            a, b = (q + [(0, 0)] * 2)[:2]; late = 0
            if a[0] != now or i < 14 and b[0] != now:                                    # a change of stream here
                new = a[0] if a[0] != now else b[0]; late = int(a[0] == now)
                f.append(new << 1 | 1); low |= late << i // 2
                if not late: ev.append(("end", now)); now = new
            else: f.append(a[1] & 254); low |= (a[1] & 1) << i // 2; ev.append(("data",) + a); q = q[1:]
            if i < 14:
                a = (q + [(0, 0)])[0]; f.append(a[1]); ev.append(("data",) + a); q = q[1:]
                if late: ev.append(("end", now)); now = new
        out.append((f + [low], ev))
    return out
def frames(m): return [f for f, ev in pack(m)]
def rx(m): return [0xFF, 0xFF, 0xFF, 0x7F] + [b for f in frames(m) for b in f]
def bits(m): return 8 * len(rx(m))
def lines(m):
    out = ["FF", "FF", "FF", "7F"]
    for f, ev in pack(m):
        out += ["%02X" % b for b in f[:15]] + ["Stream %d" % e[1] if e[0] == "end" else "0x%02x" % e[2] for e in ev if (e[1] if e[0] == "end" else e[1] == 1)] + ["%02X" % f[15]]
    return out
def duration(m): return BIT * (10 * len(rx(m)) + 20) + 30_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 10 * BIT, []
    for b in rx(m):
        for x in [0] + [b >> i & 1 for i in range(8)] + [1]: out.append((t, {"tx": x})); t += BIT
    return out
