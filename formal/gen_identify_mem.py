# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Write formal/identify.mem: the exact program image driver/identify.py loads for its
scoring rounds (the quiet copies of its five listener programs), padded to 256 rows.
P14 (identify.sby) runs on this image, so the proof covers what identify really runs.
`python3 gen_identify_mem.py --check` fails if identify.mem is out of date."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "driver"))
import identify  # noqa: E402


class _Capture:
    def __init__(self):
        self.rows = [0] * 256

    def write_rows(self, base, rows):
        self.rows[base:base + len(rows)] = rows


def image():
    pe = _Capture()
    bases, free = identify._load_image(pe)
    return pe.rows, bases, free


def main():
    rows, bases, free = image()
    text = "".join("%012x\n" % w for w in rows)
    path = os.path.join(HERE, "identify.mem")
    if "--check" in sys.argv:
        with open(path) as f:
            if f.read() != text:
                sys.exit("formal/identify.mem is out of date: run python3 gen_identify_mem.py")
        return
    with open(path, "w") as f:
        f.write(text)
    print("bases", bases, "free", free)


if __name__ == "__main__":
    main()
