"""The eight bytes as they are, both ways."""
def pack(m): return {0: [b for x in m for b in (x >> 8, x & 255)]}
def unpack(rx): return list(rx[0])
