"""Trial card, not on either list: a made-up radio message (an upside-down UART frame) that tests the rtl_433 side of the judge.
rtl_433 is told only the bit time and hands back plain bits; the devices on the second list go through its own named readers."""
KIND = "fsk"
ID, WIRES, IDLE = "radio_fsk", ["key"], {"key": 0}
STACK, SHOW = "rtl_433 %s -R 0 -X n=trial,m=%s_PCM,s=104,l=104,r=2000" % (KIND, KIND.upper()), "model,codes"
BIT = 1e9 / 9600
def message(rng): return [rng.randrange(128) for _ in range(3)]          # below 128, so every byte ends in a carrier-on bit
def bits(m): return 24
def wave(m): return [1 - x for b in m for x in [0] + [b >> i & 1 for i in range(8)] + [1]]
def lines(m):
    w = "".join(map(str, wave(m))).rstrip("0") + "0" * 5                   # rtl_433 adds zeros until the carrier stops
    h = "".join("%x" % int(w[i:i + 4].ljust(4, "0"), 2) for i in range(0, len(w), 4)); return ["model=trial codes=['{%d}%s']" % (len(w), h)]
def rx(m): return m
def duration(m): return BIT * 45
def reference(m): return [((5 + i) * BIT, {"key": x}) for i, x in enumerate(wave(m))]
