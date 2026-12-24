"""Packs the fields' 38 or 70 bits into 5 or 9 bytes (the first holds 6 bits) and back. Nothing else."""
def pack(m):
    op, pw, lock, data, addr = m; v, n = op, 2
    if pw is not None: v, n = v << 32 | pw, 34
    v = ((v << 1 | lock) << 32 | data) << 3 | addr; n += 36
    k = (n - 6) // 8
    return {0: [v >> n - 6 << 2] + list((v & (1 << 8 * k) - 1).to_bytes(k, "big"))}
def unpack(rx):
    r = rx[0]
    if len(r) not in (5, 9): return r
    v = r[0] & 63
    for b in r[1:]: v = v << 8 | b
    out = [v & 7]; v >>= 3
    out = list((v & 0xFFFFFFFF).to_bytes(4, "big")) + out; v >>= 32
    out = [v & 1] + out; v >>= 1
    if len(r) == 9: out = list((v & 0xFFFFFFFF).to_bytes(4, "big")) + out; v >>= 32
    return [v] + out
