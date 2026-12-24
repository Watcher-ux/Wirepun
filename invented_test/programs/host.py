"""The host's part for all ten: checksums, and which engine gets the plain bytes. No levels, times, starts or stops here.
send(n, payload)     -> {engine: bytes}   what to hand to the sending chip
expect(n, count)     -> {engine: bytes}   what to hand to the receiving chip first (2, 4, 7: the number of bytes to expect)
receive(n, {engine: bytes}) -> payload, or None if the checksum is wrong"""
from functools import reduce


def crc7(m):
    c = 0xFF
    for x in m:
        c ^= x
        for _ in range(8): c = (c >> 1) ^ 0x8C if c & 1 else c >> 1
    return c


def c3(m):
    c = 0x3C
    for x in m: c = ((c << 1 | c >> 7) & 0xFF) ^ x
    return c


def c4(m):
    a = 0x11
    for b in m: a = ((a + b) & 0xFF) + ((a + b) >> 8)
    return a


def c9(m):
    a, b = 0x0F, 0xF0
    for x in m: a = (a + x) % 255; b = (b + a) % 255
    return (a ^ b) & 0xFF


CHECK = {1: lambda m: (0x5A + sum(m)) & 0xFF, 2: lambda m: 0xA5 ^ reduce(lambda a, b: a ^ b, m, 0), 3: c3, 4: c4,
         5: lambda m: ~sum(m) & 0xFF, 6: lambda m: (0x7E ^ (len(m) * 17 & 0xFF) ^ (sum(m) & 0xFF)) & 0xFF, 7: crc7,
         8: lambda m: (0xC3 + sum(i * b for i, b in enumerate(m, 1))) & 0xFF, 9: c9,
         10: lambda m: (0x55 ^ (sum(b ^ i for i, b in enumerate(m)) & 0xFF)) & 0xFF}
COPIES = {8: (0, 1, 2, 3), 10: (0, 3)}          # engines that need the same bytes
READ = {8: (0, 1)}


def send(n, payload, check=None):
    d = list(payload) + [CHECK[n](payload) if check is None else check]
    return {e: list(d) for e in COPIES.get(n, (0,))}


def expect(n, count):
    code = count + 1 - 2                        # payload + checksum, 2 to 17 bytes
    return {0: [code if n == 7 else code << 4]} if n in (2, 4, 7) else {}


def receive(n, rx):
    d = list(rx[0])
    if n == 8:                                  # engine 0: L0, L1; engine 1: L2, L3; 8 beats a byte each, first beat first
        bits = lambda bs: [b >> i & 1 for b in bs for i in range(7, -1, -1)]
        l = [bits(rx[e][k::2]) for e in (0, 1) for k in (0, 1)]; beats = list(zip(*l))
        while beats and beats[-1] == (0, 0, 0, 0): beats.pop()
        if not beats or beats.pop() != (1, 0, 1, 0) or len(beats) % 2: return None
        nib = [a << 3 | b << 2 | c << 1 | e for a, b, c, e in beats]; d = [h << 4 | l for h, l in zip(nib[::2], nib[1::2])]
    return bytes(d[:-1]) if len(d) >= 2 and CHECK[n](d[:-1]) == d[-1] else None
