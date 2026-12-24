def pack(m):
    b = [x for s in m for x in (s >> 8, s & 255)]
    return {0: b[:16], 1: b[16:]}                         # frame 1 to one engine, frame 2 to the other
def unpack(rx): return rx[0] + rx[1]
