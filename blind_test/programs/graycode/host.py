def pack(m): return {0: [abs(n) << 1 | (n < 0) for n in m["moves"]]}       # direction and number of steps, one byte a stretch
def unpack(rx): return rx[1]                                         # the positions as the chip made them
