"""Trial card, not on the list: one low-speed USB data packet (DATA0 or DATA1, two bytes). Two decoders stacked."""
ID, WIRES, IDLE = "usb_packet", ["dp", "dm"], {"dp": 0, "dm": 1}
# Low speed idles with D- high. The repo's program calls that wire dp, so setup.json maps its lane 0 to D-.
STACK, SHOW = "usb_signalling:dp={dp}:dm={dm}:signalling=low-speed,usb_packet:signalling=low-speed", "usb_packet=fields"
BIT = 1e9 / 1.5e6
CLOCK_ERROR = 0.015
def message(rng): return [rng.choice([0xC3, 0x4B])] + [rng.choice([rng.randrange(256), 255, 0x7F]) for _ in range(2)]
def bits(m): return 8 * len(m)
def crc16(data):
    c = 0xFFFF
    for b in data:
        for i in range(8): c = c >> 1 ^ (0xA001 if (c ^ b >> i) & 1 else 0)
    return c ^ 0xFFFF
def lines(m): return ["SYNC: 00000001", "PID: DATA%d" % (m[0] == 0x4B)] + ["Databyte: %02X" % b for b in m[1:]] + ["CRC16: 0x%04X" % crc16(m[1:])]
def rx(m): return m
def duration(m): return BIT * 80
def reference(m):
    c = crc16(m[1:]); raw = [b >> i & 1 for b in [0x80] + m + [c & 255, c >> 8] for i in range(8)]
    t, lvl, ones, out = 5 * BIT, 1, 0, []
    def put(b):
        nonlocal t, lvl
        lvl ^= not b; out.append((t, {"dp": 1 - lvl, "dm": lvl})); t += BIT
    for b in raw:
        put(b); ones = ones + 1 if b else 0
        if ones == 6: put(0); ones = 0
    return out + [(t, {"dp": 0, "dm": 0}), (t + 2 * BIT, {"dp": 0, "dm": 1})]
