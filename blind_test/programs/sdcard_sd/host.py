def pack(m): return {0: list(m["cmd"])}
def listen_pack(m): return {0: list(m["resp"])} if m["resp"] else {}
def unpack(rx): return rx[0]
