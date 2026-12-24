def pack(m): return {0: list(m.encode())}                                   # the text, nothing else
def unpack(rx): return rx[0]
