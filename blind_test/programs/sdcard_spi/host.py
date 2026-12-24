"""Talking: the command, and for CMD24 its block, topped up as the FIFO empties. Nothing about the waits, nor what kind of command it is.
Listening: what the card will say, waits included, loaded or topped up. In a write only the bytes up to R1 (engine 1) and those after the block (engine 2):
the FFs in between the program leaves on the wire itself. For all but writes, rcv hands over the number of the FFs that came after the command: see there.
Why CMD24 can't talk in the test bench: it polls every 205 clocks at 60 MHz, each time for 512 clocks or more, plus 64 per byte handed over. At 5 clocks a bit (the
fewest) 4170 bits need 102 such gaps: 105 000 clocks, and the message may take 82 000."""
def write(cmd): return cmd & 0x38 == 0x18
def pack(m): return {0: list(m["cmd"]) + list(m["block"])}
def listen_pack(m):
    b = list(m["miso"])
    if not write(m["cmd"][0]): return {1: b}
    k = b.index(0) + 1; return {1: b[:k], 2: b[k + 516:]}
def ones(x): return next((i for i in range(8) if not x >> i & 1), 8)
def unpack(rx):
    r = list(rx[0])
    if len(r) < 8 or write(r[0]): return r
    return r[:6] + [255] * (64 * len(r[6:-2]) + ones(r[-2]) + 8 * ones(r[-1]))
