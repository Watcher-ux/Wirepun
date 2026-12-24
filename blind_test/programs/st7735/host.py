"""Talking: the message's bytes, nothing else. Listening: two bytes for each, dc's level at the 8 clocks (the 8th counts) and the byte."""
def pack(m): return {0: [m["cmd"]] + list(m["data"])}
def unpack(rx): return [x & 1 if i % 2 == 0 else x for i, x in enumerate(rx[0])]
