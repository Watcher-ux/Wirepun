# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""figure.py: draw the two pictures of one wire from a simulation of the chip's Verilog.

docs/one_wire_hi_5.svg   the short one: "Hi" at 115200 baud, "5" at 57600
docs/one_wire.svg        the texts of fit.DEMO in full, and their first letters up close

Dots mark the moments at which an ordinary receiver of each speed looks. The letters in the pictures
are read back from the simulated wire at those moments."""
import os
import tempfile

import check
import fit

X0, X1, PER_ROW = 130, 1240, 4
FAST, SLOW, INK = "#c2410c", "#1d4ed8", "#222"


def record(texts):
    """The wire that carries the two texts, one level a clock, the clocks its rounds start at, and the bit times."""
    s = fit.shipped("onewire_speeds")
    rounds = len(texts[1])
    with tempfile.TemporaryDirectory() as d:
        rec = os.path.join(d, "wires.bin")
        good, n, first = check.run(s, rounds, record=rec, texts={0: texts[0], 2: texts[1]})
        if good != n:
            raise SystemExit(first)
        with open(rec, "rb") as f:
            w = [b & 1 for b in f.read()]
    slow = s.plan.n.fine * s.slot
    starts, t = [], 0
    while len(starts) < rounds:                                    # a round opens with the first edge after the last one
        t = next(i for i in range(t + 1, len(w)) if w[i] == 0 and w[i - 1] == 1)
        starts.append(t)
        t += 10 * slow
    return w, starts, (s.plan.m.fine * s.slot, slow)


def chars(w, start, bit, count):
    """[(start clock, character)] for `count` characters in a row, each from its own start edge."""
    out = []
    for _ in range(count):
        out.append((start, chr(sum(w[start + int((k + 1.5) * bit)] << k for k in range(8)))))
        i = start + int(9.5 * bit)
        while i < len(w) - 1 and not (w[i] == 0 and w[i - 1] == 1):
            i += 1
        start = i
    return out


def strip(out, w, first, span, top, groups, zoom):
    """One stretch of wire. groups: [(name, color, bit, characters, above?)]."""
    high, low = top + 72, top + (127 if zoom else 104)

    def x(c):
        return X0 + (X1 - X0) * (c - first) / span
    for name, color, bit, letters, above in groups:
        at = top + 32 if above else low + (52 if zoom else 34)
        out.append('<text x="20" y="%d" font-size="13" fill="%s">%s</text>' % (at, color, name))
        for c0, ch in letters:
            y = at - 22 if above and zoom else at + 22 if zoom else at
            text, size = ("space", 10) if ch == " " else (ch, 20 if zoom else 18)
            out.append('<text x="%.1f" y="%d" font-size="%d" font-weight="bold" fill="%s" text-anchor="middle">%s</text>' % (
                x(c0 + 5 * bit), y, size, color, text))
            for k in range(10):
                c = c0 + (k + .5) * bit
                v = w[int(c)]
                level = high if v else low
                if zoom:
                    out.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="%s" stroke-width=".6" stroke-dasharray="2 3"/>'
                               '<text x="%.1f" y="%d" font-size="%d" fill="%s" text-anchor="middle">%s</text>' % (
                                   x(c), x(c), at + 6 if above else at - 14, level, color,
                                   x(c), at, 13 if 0 < k < 9 else 10, color, "start" if k == 0 else "stop" if k == 9 else v))
                out.append('<circle cx="%.1f" cy="%d" r="%s" fill="%s"/>' % (x(c), level, (3.5 if above else 4.5) if zoom else (1.9 if above else 2.6), color))
    begin = max(first - int(span * .008), 0)
    last = w[begin]
    path = ["M%.1f %d" % (x(begin), high if last else low)]
    for c in range(begin, min(first + int(span * 1.005), len(w))):
        if w[c] != last:
            last = w[c]
            path.append("H%.1f V%d" % (x(c), high if last else low))
    path.append("H%.1f" % x(min(first + int(span * 1.005), len(w))))
    dots = out.index("DOTS")                                       # the wire goes under the dots
    out.insert(dots, '<path d="%s" fill="none" stroke="%s" stroke-width="%s"/>' % (" ".join(path), INK, 1.8 if zoom else 1.1))
    out.append('<text x="20" y="%d" font-size="13" fill="%s">the wire</text>' % ((high + low) // 2 + 4, INK))


def page(height, title, note):
    return ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1270 %d" font-family="sans-serif">' % height,
            '<rect width="1270" height="%d" fill="#fff"/>' % height,
            '<text x="20" y="32" font-size="20" fill="#111">One wire, read at two speeds: <tspan font-weight="bold" fill="%s">%s</tspan> and <tspan font-weight="bold" fill="%s">%s</tspan></text>' % (
                FAST, title[0], SLOW, title[1]),
            '<text x="20" y="54" font-size="12" fill="#555">From a simulation of the chip\'s own Verilog. Dots mark the moments each receiver looks. %s</text>' % note, "DOTS"]


def draw(name, texts, in_full):
    w, starts, (fast, slow) = record(texts)
    read = [(chars(w, s, fast, 2), chars(w, s, slow, 1)) for s in starts]
    one, two = ("".join(ch for r in read for _, ch in r[k]) for k in (0, 1))
    if (one.encode(), two.encode()) != texts:
        raise SystemExit("the picture would show %r and %r" % (one, two))
    rows = [range(i, min(i + PER_ROW, len(starts))) for i in range(0, len(starts), PER_ROW)] if in_full else []
    out = page(80 + 165 * len(rows) + (250 if rows else 218), (one.split()[0], two), "The faster one has time for its word twice." if rows else "")
    for n, row in enumerate(rows):
        strip(out, w, starts[row[0]], PER_ROW * (starts[1] - starts[0]), 62 + 165 * n, [
            ("at 115200 baud", FAST, fast, [c for r in row for c in read[r][0]], True),
            ("at 57600 baud", SLOW, slow, [c for r in row for c in read[r][1]], False)], False)
    top = 78
    if rows:
        top = 114 + 165 * len(rows)
        out.append('<line x1="20" x2="1250" y1="%d" y2="%d" stroke="#ddd"/><text x="20" y="%d" font-size="14" fill="#111">The first letters up close</text>' % (top - 34, top - 34, top - 12))
    strip(out, w, starts[0], int(10.2 * slow), top, [
        ("at 115200 baud", FAST, fast, read[0][0], True), ("at 57600 baud", SLOW, slow, read[0][1], False)], True)
    out.remove("DOTS")
    with open(os.path.join(fit.ROOT, "docs", name), "w") as f:
        f.write("\n".join(out) + "\n</svg>\n")


def main():
    draw("one_wire_hi_5.svg", (b"Hi", b"5"), False)
    draw("one_wire.svg", fit.DEMO, True)


if __name__ == "__main__":
    main()
