# ATSHA204A over I2C, i2c_long.pasm. The three write engines get the bytes in turn, 16 each; the read engine how many bytes to read, and the read address.
W1, READ, W3, W2 = 0, 1, 2, 3
def pack(m):
    w = [0xC8, 0x03] + m["cmd"]; out = {W1: w[:16], READ: [2 * (len(m["back"]) - 1), 0xC9]}
    if w[16:]: out[W2] = w[16:32]
    if w[32:]: out[W3] = w[32:]
    return out
def listen_pack(m): return {0: list(m["back"])}                 # the device's answer: loaded before the message starts
def unpack(rx): return rx[0]
