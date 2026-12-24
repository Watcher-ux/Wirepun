FIXED = [0x80]                   # the sync byte
def pack(m): return {0: FIXED + m}
def unpack(rx): return rx[1]
