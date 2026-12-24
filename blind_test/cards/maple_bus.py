"""SEGA Maple bus (Dreamcast): one complete request frame from the console to a peripheral, with 0 to 2 data words, at the console's speed of about 2 Mbit/s.

Documents: https://dreamcast.wiki/Maple_bus (levels, phases, times, frame, commands); Sega's patent US 6,324,603 (start and end pattern).

Two wires, `sdcka` and `sdckb`, both with a pull-up, both at 1 at rest. Whoever sends drives both, high and low, and lets go of both after the frame.
Only one wire changes at a time. The time from one step to the next ("phase") is nominally 160 ns (the console's; allowed here 115 to 250 ns).
Two edges on the same wire are never closer than 225 ns. No level inside a frame lasts longer than 5 us.

Start pattern:  A (sdcka) falls while B (sdckb) is 1. Then B falls and rises four times. Then A rises, while B is 1.
    (Six, eight or fourteen falls of B mean other things: frame with CRC, occupancy, reset. Not used here.)
Bytes: 8 bits each, most significant bit first, no pause and no extra bits between them. The wires take turns as clock and data:
    1st, 3rd, 5th, 7th bit of a byte:  the bit is on B, and is taken when A falls
    2nd, 4th, 6th, 8th bit:            the bit is on A, and is taken when B falls
So each bit takes three phases (3 x 160 ns = 480 ns, 2.08 Mbit/s): 1. the wire that will be the clock goes to 1 (or already is);
2. the wire that is the data, which was the clock before and is at 0, goes to 1 if the bit is 1; 3. the clock wire falls.
Only in the first bit after the start pattern both wires are at 1 before: there B falls in phase 2 if the bit is 0.
Every byte starts and ends the same way: after its 8th bit B is 0, and the next byte's 1st bit begins with A going to 1.
End pattern, after the last byte: A goes to 1, B goes to 1, B falls; A falls, rises, falls, rises while B is 0; B rises. Then both wires are let go (they stay at 1).

Frame, in the order on the wire:
    size         1 byte    number of 32-bit data words that follow the first four bytes (here 0, 1 or 2)
    source       1 byte    the sender's address: console = 0x00, 0x40, 0x80 or 0xC0 (port A to D)
    destination  1 byte    port in the upper two bits as in the source, plus 0x20 for the main peripheral or 0x01, 0x02, 0x04, 0x08, 0x10 for one plugged into it
    command      1 byte
    data         4 bytes per word
    checksum     1 byte    all bytes before it, XORed together (start value 0)
Commands used: 0x01 device info request, 0x02 extended info request, 0x03 reset, 0x04 shutdown (0 words); 0x09 get condition (1 word: function code);
0x0A get memory information, 0x0B block read, 0x0E set condition (2 words). The words are random here.
The console's software sees a word's bytes in the opposite order (little-endian); this card always speaks of the order on the wire.

Message: m = list of all bytes without the checksum. Example: [0x01, 0x00, 0x20, 0x09, 0x01, 0x00, 0x00, 0x00], checksum 01^00^20^09^01^00^00^00 = 0x29.

Talk: the chip is the console and sends the frame. The peripheral's answer is a frame of its own, sent later (50 us and more after this one). It is not part
of this card; on this bus nobody acknowledges anything inside a frame.
Listen: the chip is the peripheral, takes the frame in, and drives nothing.
Bytes (rx): all bytes of the frame in the order on the wire, without the checksum: for the example 01 00 20 09 01 00 00 00.
The other side's clock may be up to 1% off.

sigrok prints: Start pattern; Size, SrcAP, DstAP, Cmd, Data..., Cksum with the byte in hex; End pattern; and errors of frame, checksum or size, of which there must be none."""
ID, WIRES, IDLE = "maple_bus", ["sdcka", "sdckb"], {"sdcka": None, "sdckb": None}
STACK = "maple_bus:sdcka={sdcka}:sdckb={sdckb}"
SHOW = "maple_bus=start:end:start-with-crc:occupancy:reset:size:source:dest:command:data:checksum:frame-error:checksum-error:size-error"
LIMITS = [("sdcka", None, 225, 5000), ("sdckb", None, 225, 5000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    n = rng.randrange(3); port = rng.randrange(4) << 6
    cmd = rng.choice([[0x01, 0x02, 0x03, 0x04], [0x09], [0x0A, 0x0B, 0x0E]][n])
    return [n, port, port | rng.choice([0x20, 0x20, 0x01, 0x02, 0x04, 0x08, 0x10]), cmd] + [rng.randrange(256) for _ in range(4 * n)]
def checksum(m):
    c = 0
    for b in m: c ^= b
    return c
def bits(m): return 8 * (len(m) + 1)
def lines(m):
    return ["Start pattern"] + ["%s: %02X" % (n, b) for n, b in zip(["Size", "SrcAP", "DstAP", "Cmd"] + ["Data"] * 8, m)] + ["Cksum: %02X" % checksum(m), "End pattern"]
def rx(m): return list(m)
def duration(m): return 5000 + 250 * (24 * (len(m) + 1) + 20) + 25_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    P, t, out, now = 160, 5000, [], {"sdcka": 1, "sdckb": 1}
    def step(w, x):
        """One phase: the wire takes this level (or has it already)."""
        nonlocal t
        if now[w] != x: out.append((t, {w: x})); now[w] = x
        t += P
    A, B = "sdcka", "sdckb"
    step(A, 0); t += P
    for _ in range(4): step(B, 0); t += P; step(B, 1); t += P
    for b in m + [checksum(m)]:
        for i in range(8):
            clk, dat = (B, A) if i & 1 else (A, B)
            step(clk, 1); step(dat, b >> 7 - i & 1); step(clk, 0)
    step(A, 1); step(B, 1); t += P; step(B, 0)
    for x in (0, 1, 0, 1): step(A, x); t += P
    step(B, 1)
    return out + [(t, {A: None, B: None})]
