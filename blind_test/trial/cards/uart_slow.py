"""Trial card, not on the list: UART again, but 300 baud with the chip's clock turned down, and 40 bytes, more than the chip can store."""
ID, WIRES, IDLE = "uart_slow", ["tx"], {"tx": 1}
STACK, SHOW = "uart:rx={tx}:baudrate=300", "uart=rx-data:rx-warnings:rx-parity-err"
BIT = 1e9 / 300
def message(rng): return [rng.randrange(256) for _ in range(40)]
def bits(m): return 8 * len(m)
def lines(m): return ["%02X" % b for b in m]
def rx(m): return m
def duration(m): return BIT * (10 * len(m) + 25)
def reference(m):
    t, out = 5 * BIT, []
    for b in m:
        for x in [0] + [b >> i & 1 for i in range(8)] + [1]: out.append((t, {"tx": x})); t += BIT
    return out
