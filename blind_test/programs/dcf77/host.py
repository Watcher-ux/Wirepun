"""The host packs the 59 bits of the minute into 8 bytes, bit 0 of the minute first, and works out the three parity bits. The marks come from the program."""
def pack(m):
    v = n = 0
    def put(x, k):
        nonlocal v, n; v |= x << n; n += k
    def group(*fields):
        nonlocal v, n; a = n
        for x, k in fields: put(x // 10 << 4 | x % 10, k)
        put(bin(v >> a).count("1") & 1, 1)
    put(0, 1); put(m["weather"], 14); put(m["call"], 1); put(m["a1"], 1); put(m["cest"], 1); put(1 - m["cest"], 1); put(m["a2"], 1); put(1, 1)
    group((m["minute"], 7)); group((m["hour"], 6)); group((m["day"], 6), (m["dow"], 3), (m["month"], 5), (m["year"], 8))
    return {0: list(v.to_bytes(8, "little"))}
def unpack(rx): r = rx[0]; return r[:7] + [r[7] >> 5] if len(r) == 8 else r            # the last byte holds only 3 new bits, at its top
