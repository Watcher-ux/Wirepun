"""Talking: the instruction, then the word to be written, or 00 00 where a word is read (what mosi carries there).
Listening: the word that a READ will get, loaded before the start; the program finds out from the wire that it is a READ."""
def pack(m): return {0: [m["op"]] + ([0, 0] if m["op"] & 7 > 5 else list(m["data"]))}
def listen_pack(m): return {1: list(m["data"])} if m["op"] & 7 > 5 else {}
def unpack(rx): return rx[0]
