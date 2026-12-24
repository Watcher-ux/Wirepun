sw = lambda b: (b >> 4 | b << 4) & 255                    # LPC sends data low nibble first
def pack(m): return {0: [2 if m["write"] else 0, m["addr"] >> 8, m["addr"] & 255] + ([sw(m["data"])] if m["write"] else [])}
def listen_pack(m): return {} if m["write"] else {0: [sw(m["data"])]}                    # what the device answers
def unpack(rx): r = rx[0]; return r[:3] + [sw(b) for b in r[3:]]
