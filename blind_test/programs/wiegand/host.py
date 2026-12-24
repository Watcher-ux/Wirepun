def parity(x): return bin(x).count("1") & 1
def pack(m):
    v = m["facility"] << 16 | m["card"]; v = parity(v >> 12) << 25 | v << 1 | 1 - parity(v & 0xFFF)      # the message with its checksum, 26 bits
    return {0: [v >> 24 << 6, v >> 16 & 255, v >> 8 & 255, v & 255]}
def unpack(rx): r = rx[0]; return [r[0] & 3] + r[1:] if r else r           # the first byte holds 2 bits
