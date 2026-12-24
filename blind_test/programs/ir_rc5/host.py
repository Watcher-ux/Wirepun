"""Packs toggle, address, command (12 bits) into 8 + 4 bits. The start bits are the program's."""
def pack(m): v = m["toggle"] << 11 | m["address"] << 6 | m["command"]; return {0: [v >> 4, v << 4 & 0xF0]}
def unpack(rx):
    r, out = rx[0], []
    for a, b in zip(r[::2], r[1::2]): v = a << 4 | b & 15; out += [v >> 11, v >> 6 & 31, v & 63]
    return out
