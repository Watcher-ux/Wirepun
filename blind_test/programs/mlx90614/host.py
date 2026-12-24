# I2C with i2c.pasm. parts(m): the message as [("W", [address, bytes...])], [("R", address, count, after)], after = 1 repeated START, 0 STOP + START
def crc8(bs):                                                            # PEC, over all bytes of the message, addresses included
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8): c = (c << 1 ^ (7 if c & 128 else 0)) & 255
    return c
def word(m): return [] if m["word"] is None else [m["word"] & 255, m["word"] >> 8]
def parts(m):
    a = [0xB4, m["command"]] + (word(m) if m["write"] else [])
    return [("W", a + [crc8(a)])] if m["write"] else [("W", a), ("R", 0xB5, 3, 1)]
def answer(m): return [] if m["write"] else word(m) + [crc8([0xB4, m["command"], 0xB5] + word(m))]

# ---- the same in every I2C entry
W1, READ, TAIL, W2 = 0, 1, 2, 3
def pack(m):
    out, w = {}, [p[1] for p in parts(m) if p[0] == "W"]
    if w: out[W1] = list(w[0][:16])
    more = w[0][16:] if len(w) == 1 else w[1] if w else []
    if more: out[W2] = list(more)
    for p in parts(m):
        if p[0] == "R": out[READ] = [2 * (p[2] - 1) + p[3], p[1]]       # how many bytes to read, and the read address
    return out
def listen_pack(m): return {0: answer(m)} if answer(m) else {}          # what the device holds: loaded before the message starts
def unpack(rx): return rx[0]
