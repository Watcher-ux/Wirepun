"""Miller: modified Miller code as contactless card readers send it (ISO/IEC 14443 type A, 106 kbit/s, reader to card). One message is one
standard frame: 1 to 6 data bytes and the two CRC_A bytes, each with its parity bit.

Documents: ISO/IEC 14443-2 clause 8.1.3 (sequences X, Y, Z, pause timing; read at services.bis.gov.in/tmp/1734671322.pdf) and ISO/IEC
14443-3 clause 6 and annex B (standard frame, CRC_A; draft at devzone.nordicsemi.com, ISO14443_2D00_3.pdf).

WIRE  data: the envelope of the reader's 13.56 MHz field, as the reader's modulator input or a card's demodulator output has it. High =
  field on = rest. Low = a pause. Always driven by the reader; the card's answer goes another way and is not part of this. The carrier is not on
  the wire (a real reader needs an antenna driver).
TALK  the chip is the reader's transmitter.  LISTEN  the chip is the card's receiver, it only listens.

BIT TIME  128 carrier cycles = 9.4395 us (105.9375 kbit/s). A pause is 28 to 40.5 carrier cycles long, that is 2.065 to 2.987 us (aim for about 2.5 us).
  Each bit time holds one of three patterns:
  X: high for half the bit time (4.72 us), then a pause starts, then high to the end
  Y: high for the whole bit time
  Z: a pause starts at the beginning of the bit time, then high to the end
CODE
  a 1 is always X.
  a 0 is Y if the bit before it was a 1, and Z if the bit before it was a 0 (or the start bit below).
FRAME
  start of communication: Z. It counts as a 0 for the code of the first data bit.
  then the bytes in order; each byte least significant bit first, then its parity bit, odd (the nine bits have an odd number of ones).
  end of communication: a 0 (coded by the rule above, so Y or Z), then a Y. Then the line stays high.
  The bytes are the data bytes and then the CRC_A, low byte first.
CRC_A  over the data bytes: start with 0x6363; for each byte b, for each of its bits from the least significant: if (crc ^ bit) & 1 then
  crc = (crc >> 1) ^ 0x8408, else crc = crc >> 1 (bit = that bit of b). Not inverted. Example from annex B: data 12 34 gives 0xCF26, sent as 26 then CF.
  Data 00 00 gives 0x1EA0, sent as A0 then 1E.
EXAMPLE  the first bits of a frame whose first byte is 0x26: start Z; bits 0 1 1 0 0 1 0 0 and parity 0 (three ones already) are Z X X Y Z X Y Z Z.
  From falling edge to falling edge that is 1, 1.5, 1, 1.5 (X, then Y and Z), 1.5, ... bit times: between two falling edges there are always 1, 1.5 or 2 bit times.

WHEN  Talking: start whenever ready (within about 50 us). Listening: the line is high for 40 us, then the frame comes. A receiver knows the end when no
  pause comes for more than 2 bit times. The frame's length is not in the frame.

m = the data bytes, 1 to 6, without CRC
rx = the data bytes and then the two CRC bytes as they came (low byte first), without parity, start and end bits.
The reader prints the bits it read: the start 0, all data and parity bits, the end 0, in groups of four. It checks neither parity nor CRC, but
all their bits are in the line that must match. It prints ERROR for a wrong spacing.
"""
ID, WIRES, IDLE = "miller", ["data"], {"data": 1}
STACK, SHOW = "miller:data={data}:baudrate=105938:edge=falling", "miller=bitstring"
FC = 13.56e6
BIT = 128 / FC * 1e9
LIMITS = [("data", 0, 28 / FC * 1e9, 40.5 / FC * 1e9), ("data", 1, BIT * .97 - 40.5 / FC * 1e9, BIT * 2.03 - 28 / FC * 1e9)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return [rng.randrange(256) for _ in range(rng.randint(1, 6))]
def crc_a(data):
    c = 0x6363
    for b in data:
        for i in range(8): c = c >> 1 ^ (0x8408 if (c ^ b >> i) & 1 else 0)
    return [c & 255, c >> 8]
def bits(m): n = len(m) + 2; return 8 * (n + (n + 7) // 8)          # data, CRC and the parity bits
def lines(m):
    s = "0" + "".join("".join(str(b >> i & 1) for i in range(8)) + str(1 - bin(b).count("1") % 2) for b in m + crc_a(m)) + "0"
    return ["".join(s[i:i + 4] + (" " if len(s[i:i + 4]) == 4 else "") for i in range(0, len(s), 4))]
def rx(m): return m + crc_a(m)
def duration(m): return 100_000 + BIT * (9 * (len(m) + 2) + 10)
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    pause = 34 / FC * 1e9; t, out, before = 40_000, [], 0
    raw = [0] + [x for b in m + crc_a(m) for x in [b >> i & 1 for i in range(8)] + [1 - bin(b).count("1") % 2]] + [0]
    for x in raw:
        if x or not before: s = t + x * BIT / 2; out += [(s, {"data": 0}), (s + pause, {"data": 1})]
        before = x; t += BIT
    return out
