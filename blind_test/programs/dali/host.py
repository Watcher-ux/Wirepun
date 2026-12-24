def pack(m): return {0: [m["addr"], m["data"]]}
def listen_pack(m): return {} if m["reply"] is None else {0: [m["reply"]]}
def unpack(rx): return rx[0]
