"""Wiegand: a card reader reports one card in the standard 26-bit format, 50 us pulses, one bit every 2 ms.

Documents: SIA AC-01-1996.10, the 26-bit reader interface standard, as quoted by Farpointe's reader manual ("wiegand protocol format pr25",
https://forums.parallax.com/discussion/download/96736/wiegand-protocol-format-pr25.pdf): format, parity, pulse at least 20 us, interval 200 us to 20 ms, rest high.
From general knowledge: the longest pulse of 100 us, the usual 50 us and 2 ms (readers are sold with 40 to 100 us and 1 to 2 ms), the open-collector outputs.

WIRES  d0 and d1, both driven only by the reader, only ever pulled low, with pull-ups. Rest: both let go = high.
BIT    a 0 is one low pulse on d0, a 1 is one low pulse on d1. The other wire stays high. Never both low at once.
       pulse       50 us low (allowed 20 to 100 us)
       interval    2 ms from the start of one pulse to the start of the next, whichever wires they are on (allowed 1 to 3 ms here; the standard has 200 us to 20 ms, but the reader
                   program calls the card finished 4 ms after a pulse began)
MESSAGE  26 bits, in the order sent, numbers most significant bit first:
       bit 1        parity over bits 2-13: makes the number of ones in bits 1-13 EVEN
       bits 2-9     facility code, 8 bits
       bits 10-25   card number, 16 bits
       bit 26       parity over bits 14-25: makes the number of ones in bits 14-26 ODD
     There is nothing before or after: the message is over after 26 bits, or when no pulse has come for longer than the longest interval.
     Example: facility 1, card 2 -> 1 00000001 0000 | 000000000010 0: bits 2-13 hold one 1, so bit 1 = 1; bits 14-25 hold one 1, so bit 26 = 0.

m = {"facility": 0..255, "card": 0..65535}
TALK    the chip is the reader. It must have begun within 1 ms, and the whole message must be over 80 ms after the start.
LISTEN  the chip is the access panel's input; it only listens. After the last pulse the wires stay high for 30 ms.
rx = all 26 bits as sent, parity included, as one number in 4 bytes, high byte first: bit 26 is the lowest bit, the top 6 bits are 0. The host checks the parity, as
     panels do with the raw bits. Example: facility 1, card 2 -> 10 0000 0010 0000 0000 0000 0100 -> 02 02 00 04.

sigrok prints every bit and then one line with the count and all bits; "invalid" if both wires are low. It doesn't know the parity rule, but the parity bits must match."""
ID, WIRES, IDLE = "wiegand", ["d0", "d1"], {"d0": None, "d1": None}
STACK, SHOW = "wiegand:d0={d0}:d1={d1}:active=low:bitwidth_ms=4", "wiegand=bits:state"
LIMITS = [("d0", 0, 20_000, 100_000), ("d1", 0, 20_000, 100_000), ("d0", 1, 900_000, None), ("d1", 1, 900_000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["d0", "d1"]
def message(rng): return dict(facility=rng.randrange(256), card=rng.randrange(65536))
def bits(m): return 40                                    # parity 8, facility 8, card 16, parity 8
def wave(m):
    v = m["facility"] << 16 | m["card"]; b = [v >> i & 1 for i in range(23, -1, -1)]
    return [sum(b[:12]) & 1] + b + [1 - (sum(b[12:]) & 1)]
def lines(m): b = "".join(map(str, wave(m))); return list(b) + ["26 bits " + b]
def rx(m): return list(int("".join(map(str, wave(m))), 2).to_bytes(4, "big"))
def duration(m): return 85_000_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 3_000_000, []
    for b in wave(m): w = "d1" if b else "d0"; out += [(t, {w: 0}), (t + 50_000, {w: None})]; t += 2_000_000
    return out
