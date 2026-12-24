"""I2S audio, 16-bit stereo at 48 kHz: one message is two sample pairs (left, right, left, right), bit clock 1.536 MHz.

Document: NXP UM11732 "I2S bus specification", rev. 3.0 (https://www.nxp.com/docs/en/user-manual/UM11732.pdf). 16 bits per word, 32 clocks per pair,
48 kHz and a message of two pairs are ordinary choices, not the document's.

Wires, all driven by the sending side, which is also the clock master ("controller" in the document):
    sck   bit clock, period 651 ns, half high, half low. Rests 0 before and after the message (a real one never stops).
    ws    word select: 0 = left, 1 = right. Rests 1 before the message; after it, it stays at 0.
    sd    data, two's complement, MOST significant bit first. Rests 0.
ws and sd change at the FALLING edge of sck; the receiver takes both at the RISING edge (steady from 130 ns before the edge, 0.2 T, until the edge).
ws changes one clock BEFORE the first bit of a word: the most significant bit comes one clock after the change of ws. So during the last bit
of each word, ws already shows the next word's side.

The whole message, counted in rising edges of sck:
    1 or more clocks with ws = 1 (sd doesn't matter; the card's own signal has 3)
    1 clock with ws = 0, sd doesn't matter (the last bit of a word before that nobody saw the beginning of)
    16 clocks: left  word 1, bits 15 to 0; ws = 0 for bits 15 to 1, ws = 1 for bit 0
    16 clocks: right word 1, bits 15 to 0; ws = 1 for bits 15 to 1, ws = 0 for bit 0
    16 clocks: left  word 2, like the first
    16 clocks: right word 2, like the first: ws = 0 for bit 0, and that change is what ends the word
    then sck stops at 0, ws stays 0. Up to 8 more clocks with ws = 0 do no harm.
The clock must not pause between the first change of ws and the last bit.
Allowed when talking: each level of sck 228 to 460 ns (0.35 T at 48 kHz, 0.65 T at 44.1 kHz; the receiver follows the clock).

Message: m = [left 1, right 1, left 2, right 2], each 0..65535 (the 16-bit pattern). There is no checksum.
Talk: the chip is the source and clock master. Listen: the chip is the receiver (a DAC, say) and drives nothing.
Bytes (rx): 8 bytes, the words in that order, high byte first. Only these four words: not the bits before the first change of ws.
Example: m = [1234, ABCD, 0001, 8000] -> 12 34 AB CD 00 01 80 00; the first 16 data bits on the wire are 0001 0010 0011 0100.
sigrok prints "Left channel: 00001234", "Right channel: 0000abcd" and so on, and a warning if a word has another length than the one before."""
ID, WIRES, IDLE = "i2s", ["sck", "ws", "sd"], {"sck": 0, "ws": 1, "sd": 0}
STACK, SHOW = "i2s:sck={sck}:ws={ws}:sd={sd}", "i2s=left:right:warnings"
LIMITS = [("sck", None, 228, 460), ("ws", None, 9900, 11_900), ("sd", None, 400, None)]      # ws: 16 clocks of 44.1 to 48 kHz, some room
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return [rng.randrange(65536) for _ in range(4)]
def bits(m): return 64
def lines(m): return ["%s channel: %08x" % (("Left", "Right")[i & 1], x) for i, x in enumerate(m)]
def rx(m): return [b for x in m for b in (x >> 8, x & 255)]
def duration(m): return 80_000                            # the message takes 44 us
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    P, t, out = 1e9 / 1.536e6, 5000, []
    d = [(1, 0)] * 3 + [(0, 0)] + [((i & 1) ^ (b == 0), x >> b & 1) for i, x in enumerate(m) for b in range(15, -1, -1)]
    for ws, sd in d: out += [(t, {"sck": 0, "ws": ws, "sd": sd}), (t + P / 2, {"sck": 1})]; t += P
    return out + [(t, {"sck": 0})]
