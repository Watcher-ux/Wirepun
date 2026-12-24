"""The host adds the row and column parity bits (tag) or checks and removes them (reader), and packs the 54 bits into 7 bytes.
Header, stop bit, Manchester code and the repeat come from the program."""
def parities(m):
    n = [x for b in m for x in (b >> 4, b & 15)]; col = 0; v = 0
    for x in n: col ^= x; v = v << 5 | x << 1 | bin(x).count("1") & 1
    return v << 4 | col                                   # 54 bits
def pack(m): return {0: list((parities(m) << 2).to_bytes(7, "big")) * 2}
def unpack(rx):
    r, out = next(iter(rx.values())), []
    for i in range(0, len(r) - 6, 7):
        v = int.from_bytes(bytes(r[i:i + 6]), "big") << 6 | r[i + 6] & 63
        n = [v >> (54 - 5 * k - 4) & 15 for k in range(10)]; m = [a << 4 | b for a, b in zip(n[::2], n[1::2])]
        if parities(m) == v: out += m                     # a copy with a wrong parity is dropped
    return out
