def parity(x): return bin(x).count("1") & 1
def request(m):
    f = m["ap"] | m["read"] << 1 | m["addr"]                      # A2, A3 are bits 2 and 3 of the address already
    return 0x81 | f << 1 | parity(f) << 5
def data(m): return list(m["data"].to_bytes(4, "little")) + [parity(m["data"])]
def pack(m): return {0: [request(m)] + ([] if m["read"] else data(m))}
def listen_pack(m): return {0: data(m)} if m["read"] else {}      # what the target answers
def unpack(rx):
    r = rx[0]                                                     # request, and in a write 4 bytes and the parity bit (bit 7)
    if len(r) == 6: return r[:5] if parity(int.from_bytes(bytes(r[1:5]), "little")) == r[5] >> 7 else []
    return r
