"""The host adds the checksum when sending and drops it when receiving. Start and end patterns come from the program."""
def pack(m):
    c = 0
    for b in m: c ^= b
    return {0: list(m) + [c]}
def unpack(rx): return rx[0][:-1]
