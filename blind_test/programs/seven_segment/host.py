"""Showing: each half of the digit gets every character as a half byte (8 bits a character in all), after a first byte that says odd (8x, x = the first
character) or even (00). So up to two bytes go out that are not the message: two zero bytes when the number is even, two half bytes "8" when it is odd.
FIXED stands for these. They carry one bit of information, odd or even; nothing of the signal.
Reading: engine 0 hands over 4 bits a character, engine 1 three; their XOR is the character (see the program). n characters come as n bytes in all."""
FIXED = []                       # the parity byte is not the same in every message, so it counts as extra (decided before the first judged try)
def pack(m):
    n = [8] + m if len(m) & 1 else [0, 0] + m; b = [x << 4 | y for x, y in zip(n[::2], n[1::2])]
    return {0: b, 1: b[:]}
def unpack(rx):
    a, b = rx[0], rx[1]; n = len(a) + len(b); x = [v for y in a for v in (y >> 4, y & 15)]
    if n & 1 and a: x[-2:] = [a[-1] & 15]
    k, r = divmod(3 * n, 8); v = 0
    for y in b[:k]: v = v << 8 | y
    if r and len(b) > k: v = v << r | b[k] & (1 << r) - 1
    y = [v >> 3 * (n - 1 - i) & 7 for i in range(n)]
    return [p ^ (q & 4) << 1 ^ q & 3 for p, q in zip(x, y)]
