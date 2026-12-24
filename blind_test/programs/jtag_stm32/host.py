"""Talking: the 9-bit instruction in 2 bytes, then the data number in 5, lowest byte first. Listening: the answer number as 5 bytes, loaded beforehand.
A byte that got fewer than 8 bits has them at the top: bit 9 of the instruction, and the last 1 (IDCODE) or 4 bits of the data."""
def pack(m): return {0: list(m["ir"].to_bytes(2, "little") + m["tdi"].to_bytes(5, "little"))}
def listen_pack(m): return {0: list(m["tdo"].to_bytes(5, "little"))}
def unpack(rx):
    r = list(rx[0])
    if len(r) == 7: r[1] >>= 7; r[6] >>= 7 if r[0] & 4 else 4
    return r
