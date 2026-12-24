"""The message's half bytes, two to a byte; if their number is odd the first one goes alone (its byte's other half is not sent). Preamble, sync, bit code and
end are the program's work. Listening: the same way round; a lone first half byte comes in the byte's upper half."""
def pair(n): return [a | b << 4 for a, b in zip(n[::2], n[1::2])]
def pack(m): return {0: pair(m) if len(m) % 2 == 0 else [m[0]] + pair(m[1:])}
def unpack(rx):
    b = rx[0]; n = [x >> k & 15 for x in b for k in (0, 4)]
    if n[1:2] in ([15], [1]): n = n[1:] + [0]                 # the kinds F824 and 1984; 8 and 9 in C844 and 2914
    return pair(n)
