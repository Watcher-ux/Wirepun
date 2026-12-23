# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""made_up.py: try the tool on protocols it has never seen, made up at random.

    python3 fit/made_up.py 0 200       # seeds 0 to 199; prints one line each and a count

Each seed makes two protocols (sometimes one of them is an example program): random framing, header
levels, bit count, bit order, parity and row lengths, either one wire with its own timing, or data
with a clock and an enable. Each must first work alone. If the tool then says that the two fit, both
messages must arrive on the RTL in every round. A refusal is not checked."""
import collections
import multiprocessing
import os
import random
import sys
import tempfile

import check
import emit
from fit import PROGRAMS
from plan import Cannot, GaveUp, Program, plan


def times(rng):
    return "t=" + rng.choice(("P0", "P0", "P1", "P2"))


def clocked(rng, bits, count):
    """Lanes en, ck, d: a frame between two edges of en, bits read on one edge of ck."""
    ck, en, late = rng.randint(0, 1), rng.randint(0, 1), rng.randint(0, 1)
    edge = ("fall", "rise")
    rows = ["idle: en=%d@A ck=%d@A d=1@A ld.A" % (en, ck),
            "en=%d@A ck=%d@A sync=en:%s nowdt %s" % (1 - en, ck, edge[1 - en], times(rng))]
    for _ in range(rng.randint(0, 2)):                             # header bits
        v = rng.randint(0, 1)
        rows += ["ck=%d@A d=%d@A sync=ck:%s %s" % (c, v, edge[c], times(rng)) for c in (1 - ck, ck)]
    for n in range(count):
        rows.append("ldc c0,%d" % bits)
        rows.append("b%d: d=D@A %s" % (n, times(rng)) if rng.random() < .5 else "b%d: ldc c1,1" % n)
        rows.append("ck=%d@A d=D@A %s sync=ck:%s %s" % (1 - ck, "" if late else "shift", edge[1 - ck], times(rng)))
        rows.append("ck=%d@A %s sync=ck:%s %s jnz c0,b%d" % (ck, "d=D@A shift" if late else "", edge[ck], times(rng), n))
        rows += ["st.A"] + ["ld.A"] * (n < count - 1)
    rows.append("en=%d@A ck=%d@A d=1@A sync=en:%s %s frame jmp idle" % (en, ck, edge[en], times(rng)))
    return "en ck d", [9] + [rng.choice((9, 19, 29)) for _ in range(2)], rows


def self_timed(rng, bits, count):
    """One lane, w: the listener lines up on the first edge and counts from there."""
    idle, unit = rng.randint(0, 1), rng.choice((99, 199))
    rows = ["idle: w=%d@A ld.A" % idle, "w=%d@A sync=w:%s nowdt %s obs=full" % (1 - idle, "fall" if idle else "rise", times(rng))]
    rows += ["w=%d@A %s obs=full" % (rng.randint(0, 1), times(rng)) for _ in range(rng.randint(0, 3))]
    before, after, parity = rng.random() < .5, rng.random() < .3, rng.random() < .3
    for n in range(count):
        rows.append("w=%d@A %s obs=full ldc c0,%d" % (rng.randint(0, 1), times(rng), bits))
        loop = ["w=%d@A %s obs=full" % (rng.randint(0, 1), times(rng))] * before + ["w=D@A shift %s obs=full" % times(rng)]
        loop += ["w=%d@A %s obs=full" % (rng.randint(0, 1), times(rng))] * after
        rows += ["b%d: %s" % (n, loop[0])] + loop[1:]
        rows[-1] += " jnz c0,b%d" % n
        if parity:
            rows.append("w=D@A %s obs=full %s" % (times(rng), rng.choice(("pareven", "parodd"))))
        rows.append("w=%d@A %s obs=full st.A" % (idle, times(rng)))
        rows += ["w=%d@A %s obs=full ld.A" % (idle, times(rng))] * (n < count - 1)
    rows.append("w=%d@A %s obs=half frame jmp idle" % (idle, times(rng)))
    return "w", [unit] + [rng.choice((unit, 2 * unit + 1, 3 * unit + 2)) for _ in range(2)], rows


def make(rng, name, folder):
    kind = rng.choice((clocked, self_timed))
    order = rng.choice(("lsb", "msb"))
    lanes, periods, rows = kind(rng, rng.choice((8, 8, 8, rng.randint(3, 8))), rng.randint(1, 2))
    path = os.path.join(folder, name + ".pasm")
    with open(path, "w") as f:
        f.write("\n".join([".lanes " + lanes, ".bitorder " + order, ".errvec idle"] +
                          [".period P%d %d" % x for x in enumerate(periods)] + rows) + "\n")
    return Program(path, lanes.split()[-1])


def one(seed):
    rng, pair = random.Random(seed), []
    with tempfile.TemporaryDirectory() as folder:
        try:
            for name in ("first", "second"):
                if rng.random() < .35:
                    x, lane = rng.choice((("uart_full", "line"), ("i2c_write", "sda"), ("spi_mosi", "mosi"), ("ps2_rx", "dat"), ("uart", "line")))
                    pair.append(Program(os.path.join(PROGRAMS, x + ".pasm"), lane))
                    continue
                p = make(rng, name, folder)
                good, n, bad = check.run(emit.Alone(p), 5, seed)
                if good != n:
                    return seed, "WRONG ALONE", bad
                pair.append(p)
            s = emit.fastest(plan(*pair, most=5))
            good, n, bad = check.run(s, 10, seed)
            return seed, "fits" if good == n else "WRONG", bad or "%s beside %s, %d slots" % (pair[0].name, pair[1].name, s.slots)
        except Cannot as e:
            return seed, "refused", str(e)
        except GaveUp as e:
            return seed, "no answer", str(e)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    count = collections.Counter()
    with multiprocessing.Pool() as pool:
        for seed, what, why in pool.imap(one, range(int(sys.argv[1]), int(sys.argv[2]))):
            count[what] += 1
            print("seed %d: %s, %s" % (seed, what, why), flush=True)
    print(", ".join("%d %s" % (n, w) for w, n in sorted(count.items())))
    return 1 if count["WRONG"] or count["WRONG ALONE"] else 0


if __name__ == "__main__":
    sys.exit(main())
