def pack(m): return {0: m[0::2], 1: m[1::2]}       # the two talking engines take turns; EOM comes from the program
def unpack(rx): return rx[0]
