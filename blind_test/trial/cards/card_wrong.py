"""A card with a mistake in its own signal (bits sent in the wrong order). The judge must blame the card, not the program. UART 8N1, 115200 baud, 1 to 6 bytes."""
ID, WIRES, IDLE = "card_wrong", ["tx"], {"tx": 1}
STACK, SHOW = "uart:rx={tx}:baudrate=115200", "uart=rx-data:rx-warnings:rx-parity-err"
BIT = 1e9 / 115200
LIMITS = [("tx", None, BIT * .97, None)]
CLOCK_ERROR = 0.02
def message(rng): return [rng.randrange(256) for _ in range(rng.randint(1, 6))]
def bits(m): return 8 * len(m)
def lines(m): return ["%02X" % b for b in m]
def rx(m): return m
def duration(m): return BIT * (10 * len(m) + 25)
def reference(m):
    t, out = 5 * BIT, []
    for b in m:
        for x in [0] + [b >> 7 - i & 1 for i in range(8)] + [1]: out.append((t, {"tx": x})); t += BIT
    return out
