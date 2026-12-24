def unpack(rx):
    r = rx[1]; return [sum((a | b << 8) >> 2 * i & 1 and 1 << i for i in range(8)) for a, b in zip(r[::2], r[1::2])]
