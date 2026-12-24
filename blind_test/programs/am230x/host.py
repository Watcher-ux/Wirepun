def pack(m):
    t = abs(m["t"]) | (m["t"] < 0) << 15; b = [m["rh"] >> 8, m["rh"] & 255, t >> 8, t & 255]
    return {0: b + [sum(b) & 255]}
def unpack(rx): return rx[0]
