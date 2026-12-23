# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""check.py: run a plan on the chip's own Verilog (Icarus) with random bytes.

Both listeners run the original programs on the same wires. After every round each engine must have
handed over exactly the bytes the other side sent, and no engine may have logged an error."""
import os
import random
import shutil
import subprocess
import tempfile

from plan import ROOT

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = [os.path.join(ROOT, "src", f) for f in ("protoemu_engine.v", "protoemu_cluster.v", "protoemu_hcore.v")]


def pack(values, width):
    return "%d'h%x" % (width * len(values), sum(v << width * i for i, v in enumerate(values)))


def host_view(setup, given):
    """The bytes each engine must hand over, with a mask of the bits that are known."""
    out = []
    for k in range(4):
        sent, lsb = given[k ^ 1], setup.engines[k].prog.lsb_first
        want = []
        for bits in setup.bytes_out(k):
            v = m = 0
            for b in bits:
                v, m = v << 1, m << 1
                if b is not None:
                    byte, bit = b
                    v, m = v | sent[byte] >> (bit if lsb else 7 - bit) & 1, m | 1
            want.append((v, m))
        out.append(want)
    return out


def run(setup, rounds=20, seed=1, record=None, texts=None):
    """Returns (rounds that went right, rounds, what the first bad one looked like)."""
    rng = random.Random(seed)
    wait = (setup.slots + 8) * setup.slot // 16 + 8
    host, wants = [], []
    for n in range(rounds):
        given = [[rng.randrange(256) for _ in range(setup.bytes_in(k))] for k in range(4)]
        for k, t in (texts or {}).items():
            w = setup.bytes_in(k)
            given[k] = list(t[n * w:(n + 1) * w])
        wants.append(host_view(setup, given))
        for k in setup.order():
            if k == 2 * setup.leader:
                host.append(0x2002)
            host += [0x1000 | k << 8 | b for b in given[k]]
        left = wait
        while left > 4000:
            host.append(0x2000 | 4000 - 1)
            left -= 3999
        host.append(0x2000 | left)
    if wait > 4000:                                                # keep the marker below unique
        wait = left
    host.append(0x3000)
    d = tempfile.mkdtemp(prefix="fit_")
    try:
        for b in (0, 1):
            with open(os.path.join(d, "img%d.mem" % b), "w") as f:
                f.write("".join("%012x\n" % w for w in setup.rows(b)))
        with open(os.path.join(d, "host.hex"), "w") as f:
            f.write("".join("%04x\n" % w for w in host))
        e = setup.engines
        with open(os.path.join(d, "run.vh"), "w") as f:
            f.write("`define ACTIONS %d\n`define ROUND %d\n" % (len(host), wait))
            for i in range(3):
                f.write("`define P%d %s\n" % (i, pack([x.periods[i] for x in e], 16)))
            f.write("`define LSB %s\n" % pack([int(x.prog.lsb_first) for x in e], 1))
            f.write("`define ERRVEC %s\n" % pack([setup.errvec(k) for k in range(4)], 8))
            f.write("`define ENTRY %s\n" % pack([x.base for x in e], 8))
        subprocess.run(["iverilog", "-g2012", "-I", d, "-o", os.path.join(d, "fit.vvp"), os.path.join(HERE, "tb_fit.v")] + SRC, check=True)
        out = subprocess.run(["vvp", "-n", "fit.vvp"] + (["+rec"] if record else []), cwd=d, check=True, capture_output=True, text=True).stdout
        if record:
            shutil.copy(os.path.join(d, "wires.bin"), record)
    finally:
        shutil.rmtree(d)
    good, bad, got, n = 0, None, [[], [], [], []], 0
    for line in out.splitlines():
        w = line.split()
        if w[:1] == ["rx"]:
            got[int(w[1])].append(int(w[2]))
        elif w[:2] == ["round", "errors"]:
            ok = w[2] == "0000" and all(len(got[k]) == len(wants[n][k]) and all(g & m == v for g, (v, m) in zip(got[k], wants[n][k]))
                                        for k in range(4))
            good += ok
            if not ok and bad is None:
                bad = "round %d: engine errors %s, got %s, wanted %s" % (n, w[2], got, [[v for v, _ in x] for x in wants[n]])
            got, n = [[], [], [], []], n + 1
    return good, rounds, bad
