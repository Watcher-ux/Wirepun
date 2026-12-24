"""Talking: LISTEN, secondary address and data bytes, in turn to engines 0 and 1. UNLISTEN is made by the program, so it isn't handed over.
Listening: the bytes as they come."""
def pack(m): b = [0x20 | m["dev"], m["sec"]] + list(m["data"]); return {0: b[0::2], 1: b[1::2]}
def unpack(rx): return list(rx[0])
