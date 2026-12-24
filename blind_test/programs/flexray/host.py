"""The frame's bytes, with both CRCs worked out here; the start and end sequences are the program's. The two sending engines take the bytes in turn."""
def crc(data, n, poly, c, skip=0, stop=None):
    for i in range(skip, len(data) * 8 if stop is None else stop):
        f = data[i >> 3] >> (7 - (i & 7)) & 1 ^ c >> n - 1 & 1; c = c << 1 & (1 << n) - 1 ^ (poly if f else 0)
    return c
def pack(m):
    n = len(m["data"]) // 2
    v = (m["ppi"] << 6 | m["nfi"] << 5 | m["sync"] << 4 | m["startup"] << 3) << 32 | m["id"] << 24 | n << 17 | m["cycle"]
    v |= crc(list(v.to_bytes(5, "big")), 11, 0x385, 0x01A, 3, 23) << 6
    b = list(v.to_bytes(5, "big")) + list(m["data"]); b += crc(b, 24, 0x5D6DCB, 0xFEDCBA).to_bytes(3, "big")
    return {0: b[::2], 1: b[1::2]}
def unpack(rx):
    """A frame is header, payload (as long as the header says) and 3 CRC bytes. A frame with a wrong CRC is thrown away."""
    r, out = list(rx[0]), []
    while len(r) >= 8:
        n = 5 + 2 * (r[2] >> 1); f, c, r = r[:n], r[n:n + 3], r[n + 3:]
        if len(c) == 3 and crc(f, 24, 0x5D6DCB, 0xFEDCBA) == int.from_bytes(bytes(c), "big"): out += f
    return out
