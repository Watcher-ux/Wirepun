def data(m): return [m["data"] >> 8, m["data"] & 255]
def pack(m):
    v = (1 if m["write"] else 2) << 10 | m["phy"] << 5 | m["reg"]          # 12 bits, the last 4 of the two bytes are unused
    return {0: [v >> 4, (v & 15) << 4] + (data(m) if m["write"] else [])}
def listen_pack(m): return {} if m["write"] else {0: data(m)}               # the register's content, which the PHY knows
def unpack(rx):
    """First byte: second opcode bit (1 = WRITE), PHY address, 2 bits. Second: the register address in the low 5 bits. Then a WRITE's data."""
    r = rx[0]; return [2 - (r[0] >> 7), r[0] >> 2 & 31, r[1] & 31] + r[2:] if len(r) > 1 else r
