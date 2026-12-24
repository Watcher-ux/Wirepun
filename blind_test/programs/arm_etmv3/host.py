"""Builds the trace packets (the message's own bytes) for the UART and hands on what came. The wire is the program's work (general UART rows, entry 0)."""
def pack(m):
    out = [0, 0, 0, 0, 0, 0x80, 8, m["reason"] << 5 | 1] + list((m["pc"] | 1).to_bytes(4, "little")); last = m["pc"]
    for kind, *x in m["trace"]:
        if kind == "run": out.append(0x80 | x[1] << 6 | x[0] << 2)
        elif kind == "two": out.append(0x82 | x[0] << 3 | x[1] << 2)
        elif kind == "return": out.append(0x76)
        elif kind == "trigger": out.append(0x0C)
        else:
            a, exc = x; n = 1
            while a >> (7, 13, 20, 27, 32)[n - 1] != last >> (7, 13, 20, 27, 32)[n - 1] or (exc and n == 1): n += 1
            last = a; p = [a & 0x7E | 1] + [a >> 7 * i & 127 for i in range(1, n)]
            if n == 5: p[4] |= 16
            elif n > 1: p[-1] &= 63
            if exc: p[-1] |= 64
            out += [b | 128 for b in p[:-1]] + [p[-1]] + ([exc[1] << 5 | exc[0] << 1] if exc else [])
    return {0: out}
def unpack(rx): return rx[0]
