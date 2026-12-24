def pack(m):
    v = 0
    for x in m: v = v << 2 | {"0": 0, "1": 3, "f": 1}[x]     # one bit per pulse: 3 bytes, sent to the chip once
    return {i: [b] for i, b in enumerate(v.to_bytes(3, "big"))}
def unpack(rx): return rx[1]
