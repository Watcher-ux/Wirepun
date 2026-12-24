"""WS281x RGB LEDs: one complete refresh of a string of 1 to 3 LEDs (24 bits each) and the reset time after it, at 800 kbit/s.

Document: WS2812B datasheet (https://cdn.shopify.com/s/files/1/0174/1800/files/WS2812B-LED-datasheet.pdf).

One wire, `din`, driven high and low by the controller. It rests at 0. Every bit is a high level and then a low level; 1.25 us together:
              high, nominal (allowed)       low, nominal (allowed)
    bit 0     0.40 us (0.25 to 0.55)        0.85 us (0.70 to 1.00)
    bit 1     0.80 us (0.65 to 1.00)        0.45 us (0.25 to 0.60)
(Editions of the datasheet give 0.80/0.45 or 0.85/0.40 for a 1, each +-0.15 us; the ranges cover both.) sigrok calls a bit 1 if it is high for more than
half of its time from rising edge to rising edge; the very last bit, if it is high for 0.625 us or more.
The bits follow each other without a pause, also from LED to LED. After the last bit the wire stays at 0: more than 50 us of it is the reset, which makes the
LEDs show their new colours (newer parts want 280 us; this card leaves the wire alone for over 300 us).

Each LED gets 24 bits: green, red, blue, 8 bits each, most significant bit first. The first 24 bits are for the LED nearest to the controller. No checksum.

Message: m = list of 3, 6 or 9 bytes in the order on the wire: G, R, B of the first LED, G, R, B of the second... All random.
Example: [0x10, 0xFF, 0x03] = one LED with red 0xFF, green 0x10, blue 0x03.

Talk: the chip is the controller. Nobody answers.
Listen: the chip takes in the whole string's data (as an LED string or a tester would).
Bytes (rx): the same bytes in the same order: 10 FF 03. The number of bytes is not known beforehand.
The other side's clock may be up to 1% off.

sigrok prints each bit as 0 or 1, after every 24 bits the colour as #rrggbb (red first: #ff1003 in the example), and RESET after 50 us of rest. For the last LED it
prints the colour just before the last bit."""
ID, WIRES, IDLE = "rgb_led_ws281x", ["din"], {"din": 0}
STACK, SHOW = "rgb_led_ws281x:din={din}", "rgb_led_ws281x=bit:reset:rgb"
LIMITS = [("din", 1, 250, 1000), ("din", 0, 250, 1000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return [rng.randrange(256) for _ in range(3 * rng.randint(1, 3))]
def bits(m): return 8 * len(m)
def lines(m):
    out = []
    for i in range(0, len(m), 3):
        g, r, b = m[i:i + 3]; out += [str(x >> k & 1) for x in (g, r, b) for k in range(7, -1, -1)] + ["#%02x%02x%02x" % (r, g, b)]
    out[-2:] = out[:-3:-1]                                            # sigrok's order at the end: colour, then bit
    return out + ["RESET"]
def rx(m): return list(m)
def duration(m): return 5000 + 1250 * 8 * len(m) + 350_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5000, []
    for x in [b >> k & 1 for b in m for k in range(7, -1, -1)]: out += [(t, {"din": 1}), (t + (800 if x else 400), {"din": 0})]; t += 1250
    return out
