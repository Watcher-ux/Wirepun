"""Sending: the host picks the shortest form of each address (as the controller does) and deals its bits to the engines, plus the two bits that say how many
nibbles follow, which go out twice (two groups of pads need them). Never more bits than the message's own bytes have.
Listening: engine 0 hands over 2 bytes a branch (the command's two low bits, then audata1), engines 1 to 3 one (audata0, 2, 3); the host turns lines into nibbles.
That is 5 bytes a branch, more than the message has when a branch is shorter than 8 nibbles."""
def join(bits): bits = bits + [0] * (-len(bits) % 8); return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
def pack(m):
    n = [3] + [next(k for k in range(4) if a >> (4 << k) == b >> (4 << k)) for a, b in zip(m, m[1:])]; low, high, sync = [], [], [len(m) - 1 >> 1, len(m) - 1 & 1]
    for i, (a, k) in enumerate(zip(m, n)):
        nib = [a >> 4 * j & 15 for j in range(1 << k)]; lo = [x for v in nib for x in (v >> 1 & 1, v & 1)]; code = [k >> 1, k & 1]
        low += join(lo) if not i else join(code + lo) if k < 2 else join(code) + join(lo)
        high += join([x for v in nib for x in (v >> 3, v >> 2 & 1)]); sync += code if i else []
    return {0: low, 1: join(sync), 2: high}
def unpack(rx):
    out = []
    for c, l1, l0, l2, l3 in zip(rx[0][::2], rx[0][1::2], rx[1], rx[2], rx[3]):
        k = (c & 1) << 1 | c >> 1 & 1; n = 1 << k                                      # audata0's bit came first
        v = sum((x >> n - 1 - j & 1) << 4 * j + b for b, x in enumerate((l0, l1, l2, l3)) for j in range(n)); out += [8 + k] + [v >> 8 * i & 255 for i in range((n + 1) // 2)]
    return out
