"""The host's part for P01 to P10: count and check bytes, and which engine gets the plain bytes. No levels, times, starts or stops here.
send(n, payload) -> {engine: bytes}      receive(n, bytes) -> payload, or None if the check is wrong"""


def crc8(m):
    c = 0
    for x in m:
        c ^= x
        for _ in range(8): c = (c << 1 ^ 7) & 255 if c & 128 else c << 1
    return c


def fletcher(m):
    a = b = 0
    for x in m: a = (a + x) % 255; b = (b + a) % 255
    return a ^ b


def xor(m):
    c = 0
    for x in m: c ^= x
    return c


CHECK = {1: crc8, 2: fletcher, 3: xor, 4: crc8, 5: crc8, 6: crc8, 7: xor, 8: crc8, 9: crc8, 10: fletcher}
COUNT = (3, 7, 10)                               # the first byte is the number of data bytes


def frame(n, payload, check=None):
    d = ([len(payload)] if n in COUNT else []) + list(payload)
    return d + [CHECK[n](d) if check is None else check]


def send(n, payload, check=None):
    d = frame(n, payload, check)
    if n in (8, 9): return {0: d, 1: d[2:]}      # engine 1 runs two bytes ahead, so it runs dry when the last byte is about to begin
    if n == 6: return {0: d, 1: d}               # D1 and D0 come from two engines
    return {1: d} if n == 4 else {0: d}          # 4: engine 1 has the bits, engine 0 the state


def receive(n, d):
    d = list(d)
    if len(d) < 2 or CHECK[n](d[:-1]) != d[-1]: return None
    if n in COUNT: return bytes(d[1:-1]) if len(d) >= 3 and d[0] == len(d) - 2 else None
    return bytes(d[:-1])
