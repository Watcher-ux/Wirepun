"""Bit packing only: the 3 command bits go at the top of the first byte. Header, parity and answer bits come from the program."""
def pack(m):
    a = m["addr"]
    return {0: [(2 if m["write"] else 1) << 5, len(m["data"]), a >> 16, a >> 8 & 255, a & 255] + (m["data"] if m["write"] else [])}
def listen_pack(m): return {} if m["write"] else {0: m["data"]}
def unpack(rx): r = rx[1]; return [r[0] & 7] + r[1:] if r else []
