def pack(m): return {0: list(m["duty"])}
def unpack(rx):
    """The two engines take turns: put their bytes back in order."""
    a, b = rx[0], rx[1]; return [(a, b)[i & 1][i >> 1] for i in range(min(len(a) + len(b), 2 * len(b) + 1, 2 * len(a)))]
