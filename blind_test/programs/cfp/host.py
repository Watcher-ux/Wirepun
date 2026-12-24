"""Two frames, each: opcode, port, device in 12 bits (4 unused), then the 16 bits that the controller sends. Listening: a READ's data is loaded beforehand."""
def two(x): return [x >> 8, x & 255]
def pack(m):
    head = lambda op: two((op << 10 | m["port"] << 5 | 1) << 4)
    return {0: head(0) + two(m["reg"]) + (head(1) + two(m["data"]) if m["write"] else head(3))}
def listen_pack(m): return {} if m["write"] else {0: two(m["data"])}      # the register's content, which the module knows
def unpack(rx):
    r, out = list(rx[0]), []
    while len(r) > 1:                                                     # second opcode bit: 0 = ADDRESS; 1 = WRITE, or READ if nothing follows
        data = r[2:4]; out += [(1 if data else 3) if r[0] >> 7 else 0, r[0] >> 2 & 31, r[1] & 31] + data; r = r[4:]
    return out + r
