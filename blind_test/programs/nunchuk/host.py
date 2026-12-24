# I2C with i2c.pasm. parts(m): the message as [("W", [address, bytes...])], [("R", address, count, after)], after = 1 repeated START, 0 STOP + START
def parts(m):
    if m["init"]: return [("W", [0xA4] + m["init"])]
    return [("W", [0xA4, 0]), ("R", 0xA5, 6, 0)]                       # the 1 ms between STOP and START is p2 of the read engine in setup.json
def answer(m): return list(m["report"])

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
