"""The host adds the checksum (and the count) when sending. Listening, the chip hands over all bytes of the packet; the count, its first byte, says how many are the packet's."""
def pack(m):
    b = [len(m["data"]) + 7, m["to"], m["from"], m["id"], m["flags"]] + m["data"]; c = 0xFFFF
    for x in b:
        for i in range(8): c = c >> 1 ^ (0x8408 if (c ^ x >> i) & 1 else 0)
    c ^= 0xFFFF; return {0: b + [c & 255, c >> 8]}
def unpack(rx): r = rx[0]; return r[:r[0]] if r else r
