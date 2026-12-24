"""4 bytes a subframe, as the message has them; the host works out the parity bit. The receiver finds the two bits of the preamble's code
in the other order and place (bits 2, 3 = code bits 1, 0): put back here."""
def pack(m):
    out = []
    for i, (x, v, u, c) in enumerate(m["subs"]):
        n = x | v << 24 | u << 25 | c << 26; n |= (bin(n).count("1") & 1) << 27
        out += list((n << 4 | (3 if i & 1 else 1 if i // 2 == m["block"] else 2)).to_bytes(4, "little"))
    return {0: out}
def unpack(rx): return [b if i % 4 else b & 0xF0 | b >> 3 & 1 | b >> 1 & 2 for i, b in enumerate(rx[0])]
