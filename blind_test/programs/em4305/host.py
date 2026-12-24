"""Sending: command (its three bits, first one lowest), address, data and the column byte (their XOR). Receiving: the same bytes come back; the first
two are left-aligned in their byte. The host compares the column byte and leaves it out."""
def cols(d): return d[0] ^ d[1] ^ d[2] ^ d[3]
def pack(m):
    a, v = m; d = list(v.to_bytes(4, "little"))
    return {0: ([4] if a is None else [2, a]) + d + [cols(d)]}
def unpack(rx):
    r = rx[1]
    if len(r) not in (6, 7) or cols(r[-5:-1]) != r[-1]: return []
    c = {4: 1, 2: 2}.get(r[0] >> 5, 0)
    return [c] + ([r[1] >> 2] if len(r) == 7 else []) + r[-5:-1]
