"""Two bytes a word both ways: DAC number and range (3 bits), value. Talking the 3 bits sit at the top; listening they are at the bottom, with older bits above."""
def pack(m): return {0: [x for d, r, v in m for x in ((d << 1 | r) << 5, v)]}
def unpack(rx): return [x & 7 if i % 2 == 0 else x for i, x in enumerate(rx[0])]
