"""The 32-bit word as its 4 bytes, both ways, in the order on the wire."""
def pack(m): return {0: list(m.to_bytes(4, "big"))}
def unpack(rx): return rx[0]
