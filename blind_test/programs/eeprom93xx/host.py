"""Talking: opcode and address as 10 bits (6 unused), then the word to be written, or 00 for every byte to be read (si is 0 there). The start bit, cs, the
clock and the end are the program's. Listening: the words that the memory holds, loaded before the message; the second one goes to its own engine."""
def two(x): return [x >> 8, x & 255]
def pack(m):
    v = m["op"] << 8 | m["addr"]
    return {0: [v >> 2, (v & 3) << 6] + [b for x in m["data"] for b in (two(x) if m["op"] != 2 else (0, 0))]}
def listen_pack(m): return {e: two(x) for e, x in enumerate(m["data"])} if m["op"] == 2 else {}
def unpack(rx):
    r = list(rx[0])                                    # opcode and A7 to A2, then the whole address, then the data
    return [r[0] >> 6] + r[1:] if r else r
