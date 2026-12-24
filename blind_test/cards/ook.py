"""On-off keying: a 433 MHz ASK/OOK radio packet as the RadioHead library (RH_ASK, before that VirtualWire) sends it through the cheap transmitter modules, 2000 bit/s.
One message is one whole packet with 1 to 8 data bytes.

On-off keying alone defines no message, so this card takes the best documented general packet format that is sent this way.
Documents: RadioHead's RH_ASK class description (www.airspayce.com/mikem/arduino/RadioHead/classRH__ASK.html): preamble, start symbol, 4-to-6-bit code, order, checksum
bytes, 2000 bit/s; rtl_433's radiohead_ask.c, which reads the same packets (500 us a bit, checksum rule). The table of symbols is that of RH_ASK.cpp.
rtl_433 (device 67) decodes this card's own signal with the right fields and a good checksum.

WIRE  data: what keys the transmitter, or what a receiver module gives out. 1 = carrier on, 0 = off. Rest: 0. Driven by the sender only. The carrier is not on the wire.
TALK  the chip is the transmitter's controller. LISTEN  the chip is on the receiver module's output, it only listens.

BITS  500 us each, plain levels (NRZ): 1 = high for the whole bit, 0 = low for the whole bit. No start or stop bits, no gaps. There are never more than 4 equal bits in a row.
PACKET, in the order sent
  preamble      36 bits: 0 1 0 1 ... 0 1 (the first 0 can't be told from rest)
  start symbol  12 bits: 0 0 0 1 1 1 0 0 1 1 0 1 (0xB38, least significant bit first, as the documents write it: 6-bit symbols 0x38, then 0x2C)
  then these bytes, each as two 6-bit symbols:
    count       number of bytes from count to the end of the checksum: data bytes + 7
    to, from, id, flags     four header bytes
    data        1 to 8 bytes
    checksum    2 bytes, low byte first
  then the line stays low.
BYTE  the high half (bits 7-4) first, then the low half (bits 3-0). Each half becomes one 6-bit symbol, sent LEAST significant bit first:
    half    0    1    2    3    4    5    6    7    8    9    A    B    C    D    E    F
    symbol  0x0D 0x0E 0x13 0x15 0x16 0x19 0x1A 0x1C 0x23 0x25 0x26 0x29 0x2A 0x2C 0x32 0x34
  Example: half 0 is 0x0D = 001101, on the wire 1 0 1 1 0 0. Every symbol has three ones.
CHECKSUM  over count, the four header bytes and the data: start with 0xFFFF; for each byte b, for each of its bits from the least significant: if (crc ^ bit) & 1 then
  crc = (crc >> 1) ^ 0x8408, else crc = crc >> 1. At the end invert all 16 bits. Sent low byte first.
EXAMPLE  to FF, from FF, id 00, flags 00, data 48 69 -> count 09, checksum 58 B3: the bytes 09 FF FF 00 00 48 69 58 B3.

WHEN  Talking: start whenever ready (within 5 ms). Listening: the line is low for 3 ms, then the packet comes. The count says where it ends.
Allowed when talking: every level a whole number of bits long, within 2 %.

m = {"to", "from", "id", "flags": 0..255 each, "data": [1 to 8 bytes]}
rx = all bytes of the packet from count to checksum, decoded: count, to, from, id, flags, data, checksum low, checksum high. No preamble and no start symbol.

sigrok (set to NRZ) prints every bit as 0 or 1, from the first 1 of the preamble. It knows neither symbols nor checksum, but all their bits must match.
It prints "R" when a length makes no sense. Zeros at the very end run into the rest level; it prints one 0 for them, however many there are."""
ID, WIRES, IDLE = "ook", ["data"], {"data": 0}
STACK, SHOW = "ook:data={data}:decodeas=NRZ", "ook=frame:info:nrz"
BIT = 500_000
LIMITS = [("data", None, BIT * .98, BIT * 4.08)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
SYMBOLS = [0x0D, 0x0E, 0x13, 0x15, 0x16, 0x19, 0x1A, 0x1C, 0x23, 0x25, 0x26, 0x29, 0x2A, 0x2C, 0x32, 0x34]
def message(rng): return dict(to=rng.randrange(256), **{"from": rng.randrange(256)}, id=rng.randrange(256), flags=rng.randrange(256), data=[rng.randrange(256) for _ in range(rng.randint(1, 8))])
def checksum(b):
    c = 0xFFFF
    for x in b:
        for i in range(8): c = c >> 1 ^ (0x8408 if (c ^ x >> i) & 1 else 0)
    c ^= 0xFFFF; return [c & 255, c >> 8]
def packet(m): b = [len(m["data"]) + 7, m["to"], m["from"], m["id"], m["flags"]] + m["data"]; return b + checksum(b)
def bits(m): return 8 * len(packet(m))
def wave(m): return [0, 1] * 18 + [int(x) for x in "000111001101"] + [s >> i & 1 for b in packet(m) for s in (SYMBOLS[b >> 4], SYMBOLS[b & 15]) for i in range(6)]
def lines(m): return list("".join(map(str, wave(m)))[1:].rstrip("0") + "0")
def rx(m): return packet(m)
def duration(m): return 3e6 + len(wave(m)) * BIT + 12e6
# ---- the reference signal: not shown to the program writer ----
def reference(m): return [(3e6 + i * BIT, {"data": x}) for i, x in enumerate(wave(m) + [0])]
