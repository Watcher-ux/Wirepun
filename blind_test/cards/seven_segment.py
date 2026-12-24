"""7-segment display: one digit driven directly, segment by segment. One message is 4 to 8 characters (0-9, A-F) shown one after the other, half
a second each, with the display dark for a moment in between: how an appliance or a PC board shows a longer number or code on a one-digit display.

Documents: the segment names a to g and the shapes are those of any display datasheet and of hexadecimal display drivers such as Fairchild's DM9368
("numeric codes 0 thru 9 and alpha codes A through F using upper and lower case fonts"); the table below is the outside reader's own, which is the usual
one. There is no standard for the times: 500 ms on and 100 ms dark rest on general knowledge (a pace people can read; the dark gap
makes two equal characters in a row visible as two).

Wires a, b, c, d, e, f, g, all driven by the display's controller only: 1 = segment lit (common cathode), 0 = dark. Rest: all 0. No decimal point.
Segments: a top, b upper right, c lower right, d bottom, e lower left, f upper left, g middle.
    char  a b c d e f g      char  a b c d e f g      char  a b c d e f g      char  a b c d e f g
    0     1 1 1 1 1 1 0      4     0 1 1 0 0 1 1      8     1 1 1 1 1 1 1      C     1 0 0 1 1 1 0
    1     0 1 1 0 0 0 0      5     1 0 1 1 0 1 1      9     1 1 1 1 0 1 1      d     0 1 1 1 1 0 1
    2     1 1 0 1 1 0 1      6     1 0 1 1 1 1 1      A     1 1 1 0 1 1 1      E     1 0 0 1 1 1 1
    3     1 1 1 1 0 0 1      7     1 1 1 0 0 0 0      b     0 0 1 1 1 1 1      F     1 0 0 0 1 1 1
One message:
    1. all dark: 100 ms in listening; when talking any time up to 200 ms from the start
    2. for each character: its pattern for 500 ms (allowed 400 to 600), then all dark for 100 ms (allowed 80 to 120)
    3. all stays dark. There is no other end mark, no length and no checksum.
All seven wires change together. In listening they change at exactly the same time; when talking they must change within 1 us of each other, because
the reader takes any other pattern it catches for a character of its own.

Message: m = list of 4 to 8 values 0..15.
Talk: the chip drives the segments. Listen: the chip watches the seven lines (as a circuit that reads out another device's display does), and drives nothing.
Bytes (rx): one byte a character, its value 0..15, in the order shown. Example: "3 3 F" -> 03 03 0F.

sigrok prints a character when its pattern ends, and " " for each dark time that is followed by a character. It would show no line for a pattern that is not
in the table."""
ID, WIRES, IDLE = "seven_segment", list("abcdefg"), dict.fromkeys("abcdefg", 0)
STACK, SHOW = "seven_segment:" + ":".join("%s={%s}" % (x, x) for x in "abcdefg"), "seven_segment=decoded-digit"
LIMITS = [(x, 1, 400e6, 600e6) for x in "abcdefg"] + [(x, 0, 80e6, None) for x in "abcdefg"]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
SEGMENTS = ["1111110", "0110000", "1101101", "1111001", "0110011", "1011011", "1011111", "1110000",
            "1111111", "1111011", "1110111", "0011111", "1001110", "0111101", "1001111", "1000111"]       # a to g for 0 to F
def message(rng): return [rng.randrange(16) for _ in range(rng.randint(4, 8))]
def bits(m): return 8 * len(m)
def lines(m): return [x for v in m for x in (" ", "%X" % v)]
def rx(m): return m
def duration(m): return 400e6 + 725e6 * len(m)
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 100e6, []
    for v in m: out += [(t, {w: int(x) for w, x in zip("abcdefg", SEGMENTS[v])}), (t + 500e6, dict(IDLE))]; t += 600e6
    return out
