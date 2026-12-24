"""Talking: the bytes the master sends; it makes the read slots itself. Listening: the device's host gives it its ROM code before the start."""
def pack(m): return {0: [0xCC, 0x4E] + list(m["data"]) if m["write"] else [0x33]}
def listen_pack(m): return {} if m["write"] else {0: list(m["data"])}
def unpack(rx): return rx[0]
