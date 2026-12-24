"""Trial card, not on the list: SPI mode 0, one byte each way. The chip is the controller when talking, the peripheral when listening."""
ID, WIRES, IDLE = "spi", ["cs", "clk", "mosi", "miso"], {"cs": 1, "clk": 0, "mosi": 0}
STACK, SHOW = "spi:cs={cs}:clk={clk}:mosi={mosi}:miso={miso}", "spi=mosi-data:miso-data"
def message(rng): return dict(out=rng.randrange(256), back=rng.randrange(256))
def bits(m): return 8
def lines(m): return ["%02X" % m["back"], "%02X" % m["out"]]
def lines_alone(m): return ["FF", "%02X" % m["out"]]
def rx(m): return [m["out"]]
def duration(m): return 20_000
def reference(m):
    H, t, out = 500, 2000, [(1500, {"cs": 0, "mosi": m["out"] >> 7})]
    for i in range(7, -1, -1):
        out += [(t + H, {"clk": 1}), (t + 2 * H, {"clk": 0, **({"mosi": m["out"] >> (i - 1) & 1} if i else {})})]; t += 2 * H
    return out + [(t + H, {"cs": 1})]
class Partner:
    """A peripheral that answers with the byte in the message, most significant bit first."""
    def __init__(s, m): s.q, s.cs, s.clk = [m["back"] >> i & 1 for i in range(7, -1, -1)], 1, 0
    def see(s, ns, w):
        act = []
        if s.cs and not w["cs"] or not w["cs"] and s.clk and not w["clk"]: act = [(30, {"miso": s.q.pop(0) if s.q else None})]
        s.cs, s.clk = w["cs"], w["clk"]; return act
