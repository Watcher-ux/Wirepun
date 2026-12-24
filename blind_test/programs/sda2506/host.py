def pack(m): return {0: [1, m["data"], 128 | m["addr"]] if m["store"] else [0, m["addr"]]}
def listen_pack(m): return {} if m["store"] else {0: [m["data"]]}      # what the memory holds
def unpack(rx): return rx[0][::-1]                                     # the wire has the data before the address
