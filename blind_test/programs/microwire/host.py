def pack(m): return {0: [(1 if m["write"] else 2) << 6 | m["addr"]] + ([m["data"] >> 8, m["data"] & 255] if m["write"] else [])}
def listen_pack(m): return {} if m["write"] else {1: [m["data"] >> 8, m["data"] & 255]}      # what the memory answers
def unpack(rx): return rx[1]
