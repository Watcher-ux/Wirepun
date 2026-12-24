def pack(m): return {0: [m["addr"], m["addr"] ^ 255, m["cmd"], m["cmd"] ^ 255, m["repeats"]]}      # the inverses are the code's check
def unpack(rx):
    """Address and command, then the number of repeat codes so far, after each one (1, 2, 3): the last number counts."""
    r = rx[0]; return r[:2] + r[-1:] if len(r) > 2 else r
