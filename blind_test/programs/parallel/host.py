"""Sending: low half bytes to engine 0, high ones to engine 1, two to a byte, and the number of bytes - 1 to the clock's engine.
Receiving: puts the wires of the three groups of pads together again: d0 from engine 0, one bit a clock; d1-d4 and d5-d7 from engines 1 and 3, eight
samples from their first 1 on. Each says when its first event was (see the program). Both directions pass more bits than the message has."""
CODE = "0001002003011012013021022023031032033111211312212313213322232333"           # the time code of row w, a symbol is 3 clocks
LAG = -5                   # from the first code symbol taken back to the edge, in the clocks of look(); measured on the simulated chip
def pack(m):
    def two(n): n = n + [0] * (len(n) & 1); return [a | b << 4 for a, b in zip(n[::2], n[1::2])]
    return {0: two([x & 15 for x in m]), 1: two([x >> 4 for x in m]), 2: [len(m) - 1]}
def first(b): return [b >> i & 1 for i in range(8)]                                  # the bits in the order they were taken
def look(b):
    """Middle of the span in which a wire left 0, in chip clocks."""
    n = (first(b[0]) * 2)[7::-1].index(1); k = first(b[1])[::-1].index(0) - 1        # n + 1 = c0 modulo 8
    return -24 * n + 6 * k - (3 if k else 6)
def unpack(rx):
    a, b, c = rx[0], rx[1], rx[3]
    if len(a) != 4 or len(b) not in (0, 6) or len(c) not in (0, 5): return []
    x, y = first(a[0])[4:], first(a[1])[4:]
    clk = 3 * (CODE * 2).index("".join(str(p << 1 | q) for p, q in zip(x[1:], y[1:]))) + LAG
    out = [x[0]] + [d for d, k in zip(first(a[2]), first(a[3])) if k]
    def add(t, wires):
        k = round(((t - clk + 24) % 192 - 12) / 24)                                  # the wires change half a cell before the clock
        for i in range(8):
            if k + i < len(out): out[k + i] |= sum(v[i] << w for w, v in wires.items())
    if b:
        p, q = first(b[0]) + first(b[2]), first(b[1]) + first(b[3]); add(look(b[4:]), {1: [1 - v for v in p[::2]], 2: q[::2], 3: p[1::2], 4: q[1::2]})
    if c:
        p, q = first(c[0]) + first(c[1]), first(c[2]); add(look(c[3:]), {5: [1 - v for v in p[::2]], 6: q, 7: p[1::2]})
    return out
