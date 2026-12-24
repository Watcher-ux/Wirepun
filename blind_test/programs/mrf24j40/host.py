"""The transactions' bytes one after the other, the 00 of a read included; where one ends the program sees in its first bit. Listening: the registers' or
buffer's content, one byte a read, loaded beforehand. When talking, engine 1 takes in what the radio answers."""
def pack(m): return {0: [b for t in m["send"] for b in t]}
def listen_pack(m): return {1: list(m["back"])} if m["back"] else {}
def unpack(rx): return rx[0]
