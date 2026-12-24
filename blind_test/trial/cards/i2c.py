"""Trial card, not on the list: I2C write, fast mode: address byte and one data byte, both acknowledged."""
ID, WIRES, IDLE = "i2c", ["scl", "sda"], {"scl": None, "sda": None}
STACK, SHOW = "i2c:scl={scl}:sda={sda}", "i2c=addr-data:warnings"
LIMITS = [("scl", 0, 1300, None), ("scl", 1, 600, None)]        # the I2C rules for 400 kHz
def message(rng): return [rng.randrange(8, 120) << 1, rng.randrange(256)]
def bits(m): return 8 * len(m)
def lines(m): return ["Start", "Write", "Address write: %02X" % (m[0] >> 1), "ACK", "Data write: %02X" % m[1], "ACK", "Stop"]
def lines_alone(m): return ["NACK" if x == "ACK" else x for x in lines(m)]       # with nobody there to acknowledge
def rx(m): return m
def duration(m): return 70_000
def reference(m):
    """The controller. It lets go of SDA for the ACK; the chip has to pull it low."""
    L, H, t, out = 1500, 1000, 5000, []
    out += [(t, {"sda": 0}), (t + H, {"scl": 0})]; t += H
    for b in m:
        for i in range(9):
            out.append((t + 400, {"sda": None if i == 8 or b >> (7 - i) & 1 else 0}))
            out += [(t + L, {"scl": None}), (t + L + H, {"scl": 0})]; t += L + H
    return out + [(t + 400, {"sda": 0}), (t + L, {"scl": None}), (t + L + H, {"sda": None})]
class Partner:
    """A target that only acknowledges: pulls SDA low 300 ns after the eighth SCL fall, lets go after the ninth."""
    def __init__(s, m): s.scl = s.sda = 1; s.n = None
    def see(s, ns, w):
        act = []
        if w["scl"] and s.scl and s.sda and not w["sda"]: s.n = 0                     # start
        elif w["scl"] and s.scl and not s.sda and w["sda"]: s.n = None                # stop
        elif s.scl and not w["scl"] and s.n is not None:
            s.n += 1
            if s.n % 9 == 0 and s.n: act = [(300, {"sda": 0})]                        # falls 1 and 10 end the START and the ACK
            elif s.n % 9 == 1 and s.n > 1: act = [(300, {"sda": None})]
        s.scl, s.sda = w["scl"], w["sda"]
        return act
