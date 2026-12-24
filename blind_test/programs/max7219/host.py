"""The bytes of all writes in a row, both ways; the program makes a cs pulse for every two."""
def pack(m): return {0: [x for w in m["writes"] for x in w]}
def unpack(rx): return rx[0]
