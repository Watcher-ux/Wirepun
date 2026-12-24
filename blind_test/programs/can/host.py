"""Packs the fields into bytes and back, and does the CRC. Talking: identifier, control bits, DLC, data, CRC as one row of bits, filled up in front
with 0..01 to whole bytes (start bit, stuffing and all that follows the CRC are the program's). Listening: the same fields come back, some bits twice,
with the CRC, which is checked here."""
def num(v, n): return [v >> i & 1 for i in range(n - 1, -1, -1)]
def crc15(b):
    c = 0
    for x in b: c = c << 1 & 0x7FFF ^ (0x4599 if x ^ c >> 14 & 1 else 0)
    return c
def head(ext, i, dlc): return (num(i >> 18, 11) + [1, 1] + num(i, 18) + [0, 0, 0] if ext else num(i, 11) + [0, 0, 0]) + num(dlc, 4)
def pack(m):
    b = head(m["ext"], m["id"], len(m["data"])) + [x for d in m["data"] for x in num(d, 8)]; b += num(crc15([0] + b), 15)
    v, n = 1, len(b)
    for x in b: v = v << 1 | x
    return {0: list(v.to_bytes(n // 8 + 1, "big"))}
def unpack(rx):
    r, out = list(rx[1]), []
    while len(r) > 5:
        ext, i, k = r[1] & 1, r[0] << 3 | r[1] >> 2 & 7, 2
        if ext:
            if len(r) < 8: break
            i, k = i << 18 | r[2] << 10 | r[3] << 2 | r[4] >> 2 & 3, 5
        n = r[k] & 15; data = r[k + 1:k + 1 + n]; crc = r[k + 1 + n:k + 3 + n]; r = r[k + 3 + n:]
        if len(crc) == 2 and crc[0] << 7 | crc[1] & 127 == crc15([0] + head(ext, i, n) + [x for d in data for x in num(d, 8)]):
            out += [ext << 7 | n] + list(i.to_bytes(4 if ext else 2, "big")) + data
    return out
