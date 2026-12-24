def pack(m):
    w = [1]
    for b in m: w += [0] + [b >> i & 1 for i in range(8)] + [1]
    w += [1] * (-len(w) % 8)
    return {0: [sum(x << i for i, x in enumerate(w[k:k + 8])) for k in range(0, len(w), 8)]}
