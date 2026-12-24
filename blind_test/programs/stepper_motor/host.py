def pack(m):
    """32 bits: direction, steps, and the period's 13 bits cut into two bytes. No arithmetic, the program does the rest."""
    return {0: [m["steps"], m["dir"]], 1: [m["period_us"] >> 5], 2: [m["period_us"] & 31]}
def unpack(rx): return rx[0]
