# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""sigrok_check.py: let sigrok, which I didn't write, read both messages from one recording.

    python3 fit/sigrok_check.py                                # the picture of the README: two texts, one wire
    python3 fit/sigrok_check.py uart_full:line i2c_write:sda   # one pair, random bytes
    python3 fit/sigrok_check.py --all                          # every pair of example programs that fits

Needs sigrok-cli with its decoders. The wires are recorded from the chip's Verilog, one sample a
clock at 60 MHz, and the same file is decoded once for each protocol."""
import os
import random
import re
import subprocess
import sys
import tempfile

import check
import emit
import fit
from plan import Cannot, GaveUp, plan

RATE = 60000000
BUS = {"i2c_write": "i2c", "i2c_read": "i2c", "ps2_rx": "ps2", "spi_mode0": "spi", "spi_mode1": "spi", "spi_mosi": "spi", "spi_mosi1": "spi"}


def decoder(msg, wires, slot):
    """sigrok's decoder for a message, with its settings, and which of its lines to print."""
    p, at = msg.p, {msg.p.lane(i): wires.index(w) for i, w in msg.wires.items()}
    kind = BUS.get(p.name, "uart")
    if kind == "uart":
        return "uart:rx=%d:baudrate=%d:parity=%s:format=hex" % (
            at["line"], round(RATE / (msg.fine * slot)), "even" if p.name == "uart_8e1" else "none"), ["uart=rx-data:rx-parity-err:rx-warnings"]
    if kind == "i2c":
        return "i2c:scl=%d:sda=%d:address_format=unshifted" % (at["scl"], at["sda"]), ["i2c"]
    if kind == "ps2":
        return "ps2:clk=%d:data=%d" % (at["clk"], at["dat"]), ["ps2"]
    both = "miso" in at
    return "spi:clk=%d:mosi=%d%s:cs=%d:cpol=0:cpha=%s" % (at["sck"], at["mosi"], ":miso=%d" % at["miso"] if both else "", at["cs"],
                                                         "1" if p.name.endswith("1") else "0"), ["spi=mosi-data"] + ["spi=miso-data"] * both


def expected(msg, sent, replies):
    """What sigrok should print for one round, in the order it prints it."""
    p, out = msg.p, []
    kind, a, b = BUS.get(p.name, "uart"), msg.nbytes // msg.count, msg.reply_bytes // msg.count
    for n in range(msg.count):
        s, r = ["%02X" % x for x in sent[a * n:a * n + a]], ["%02X" % x for x in replies[b * n:b * n + b]]
        if p.name == "i2c_read":
            out += ["Start", s[0], "ACK", s[1], "ACK", "Start repeat", s[2], "ACK", r[0], "ACK", r[1], "NACK", "Stop"]
        elif kind == "i2c":
            out += ["Start"] + sum([[x, "ACK"] for x in s], []) + ["Stop"]
        else:
            out += s
    return out, ["%02X" % x for x in replies] if kind == "spi" else []


def lines(path, spec, show):
    r = subprocess.run(["sigrok-cli", "-i", path, "-I", "binary:numchannels=4:samplerate=%d" % RATE, "-P", spec, "-A", show],
                       capture_output=True, text=True, check=True)
    out = []
    for x in r.stdout.splitlines():
        x = x.split(": ", 1)[-1]
        m = re.match(r"(?:Address|Data)(?: write| read)?: ([0-9A-Fa-f]{2})$", x)
        if m:
            out.append(m[1].upper())
        elif spec.startswith("ps2"):
            out += [x] if "NOK" in x or "rror" in x else []
        elif not re.match(r"(Write|Read|[01])$", x):
            out.append(x)
    return out


def read_both(a, b, texts=None, slot=0):
    """[(name, right, messages, what sigrok printed)] for the two programs of a pair."""
    pl = plan(fit.program(a), fit.program(b))
    s = emit.fastest(pl, slot or 26)
    rounds = max(len(t) // s.bytes_in(k) for k, t in texts.items()) if texts else 20 if s.slots < 700 else 8
    rng = random.Random(3)
    if not texts:
        texts = {k: bytes(rng.randrange(256) for _ in range(rounds * s.bytes_in(k))) for k in range(4)}
    out = []
    with tempfile.TemporaryDirectory() as d:
        rec = os.path.join(d, "wires.bin")
        good, n, first = check.run(s, rounds, record=rec, texts=texts)
        if good != n:
            raise SystemExit("%s beside %s: the chip's own listeners failed: %s" % (a, b, first))
        with open(rec, "rb") as f:
            wires = f.read()
        each = len(wires) // rounds
        for side, msg in enumerate((pl.m, pl.n)):
            sent, reply = texts[2 * side], texts.get(2 * side + 1, b"")
            spec, shows = decoder(msg, pl.wires, s.slot)
            want, got = [[], []], [[], []]
            for r in range(rounds):
                na, nb = msg.nbytes, msg.reply_bytes
                for w, x in zip(want, expected(msg, sent[na * r:na * r + na], reply[nb * r:nb * r + nb])):
                    w += x
            if spec.startswith("ps2"):
                # sigrok's PS/2 decoder waits for a 12th clock edge, so it eats the start bit of the next
                # message: give it the recording from every message on, and take the first byte it reads
                want[0] = want[0][::msg.count][:rounds - 1]
                for r in range(rounds - 1):
                    with open(rec, "wb") as f:
                        f.write(wires[r * each:(r + 2) * each])
                    got[0] += lines(rec, spec, shows[0])[:1]
                with open(rec, "wb") as f:
                    f.write(wires)
            else:
                for g, show in zip(got, shows):
                    g += lines(rec, spec, show)
            if len(shows) == 1:
                want[1] = []
            out.append((msg.p.name, got == want, len(want[0]) if spec.startswith("ps2") else rounds * msg.count, got[0]))
    return out


def main():
    if len(sys.argv) == 3:
        pairs = [tuple(sys.argv[1:])]
    elif sys.argv[1:] == ["--all"]:
        pairs = [(x, y) for i, x in enumerate(fit.EXAMPLES) for y in fit.EXAMPLES[i:]]
    elif not sys.argv[1:]:
        ok = True
        for (name, right, _, got), baud in zip(read_both("uart_full:line", "uart_full:line", {0: fit.DEMO[0], 2: fit.DEMO[1]}), (115200, 57600)):
            print("sigrok at %6d baud: %s" % (baud, bytes(int(x, 16) for x in got if len(x) == 2).decode("latin1")))
            ok = ok and right
        return 0 if ok else 1
    else:
        sys.exit(__doc__)
    bad = 0
    for a, b in pairs:
        try:
            r = read_both(a, b)
        except (Cannot, GaveUp) as e:
            if len(pairs) == 1:
                sys.exit("%s" % e)
            continue
        bad += not all(x[1] for x in r)
        print("%-10s beside %-10s %s" % (r[0][0], r[1][0], ", ".join("%d %s messages %s" % (x[2], x[0], "right" if x[1] else "WRONG %s" % x[3][:12]) for x in r)), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
