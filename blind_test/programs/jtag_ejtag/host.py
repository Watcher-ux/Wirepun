"""Talking: instruction byte, then the data number, lowest byte first (4 or 5 bytes). Listening: the answer number as bytes; it is loaded beforehand.
A byte that got fewer than 8 bits has them at the top: the 5 instruction bits, and the last one of 33 data bits."""
def number(m, x): return list(m[x].to_bytes((m["len"] + 7) // 8, "little"))
def pack(m): return {0: [m["ir"]] + number(m, "tdi")}
def listen_pack(m): return {0: number(m, "tdo")}
def unpack(rx):
    r = list(rx[0])
    if r: r[0] >>= 3
    if len(r) == 6: r[5] >>= 7
    return r
