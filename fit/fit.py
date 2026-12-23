# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""fit.py: fit two protocol programs onto one wire, or say why they don't fit.

    python3 fit/fit.py uart_full:line i2c_write:sda            # plan, check on the Verilog, write out/
    python3 fit/fit.py uart_full:line my_new.pasm:data         # any .pasm program, no other settings
    python3 fit/fit.py --alone my_new.pasm:data                # does it work by itself, and what was read from it
    python3 fit/fit.py --table                                 # every pair of the example programs
    python3 fit/fit.py --table my_new.pasm:data                # a new program beside each of them

NAME:LANE is a program (a file, or a name from asm/programs) and the lane that goes on the shared
wire. Exit code 0: they fit and the check passed; 1: refused, with the reason; 2: no answer or a
failed check, which is never to be read as a refusal.

out/ gets the two talker programs, the two listeners (the originals, lanes in pad order) and
setup.txt: what the host loads and in which order it sends."""
import argparse
import itertools
import os
import sys

import check
import emit
from plan import ROOT, Cannot, GaveUp, Program, plan

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = os.path.join(ROOT, "asm", "programs")
# the lane that carries data in each example program (the others have none, or nobody sends)
EXAMPLES = ["uart_full:line", "uart:line", "uart_8e1:line", "i2c_write:sda", "i2c_read:sda", "spi_mode0:mosi",
            "spi_mode1:mosi", "spi_mosi:mosi", "spi_mosi1:mosi", "ps2_rx:dat"]
# the sets kept in fit/programs/ (python3 fit/fit.py --programs), pin-tested by test/test_fit.py and
# proved in formal/onewire.sby: the two programs, --slot and --hold
SHIPPED = {"onewire_speeds": ("uart_full:line", "uart_full:line", 26, 1),      # 115200 and 57600 baud at 60 MHz
           "onewire_uart_i2c": ("uart_full:line", "i2c_write:sda", 26, 2),     # 115200 baud, SCL within the 400 kHz limits
           "onewire_uart_spi": ("uart_full:line", "spi_mode0:mosi", 52, 1)}    # 115200 baud
# the demo on one wire: what a 115200 baud receiver reads, and a 57600 baud receiver. The faster one gets
# two characters for every one of the slower, and can't pause, or it would take the other's bits for
# a new character. So its word is there twice
DEMO = b"JaneStreet JaneStreet ", b"TinyTapeout"
NOT_PLANNED = ["ps2_tx:dat", "stream:line", "usb_ls:dp", "i2c_read_cs:sda", "i2c_sniff:sda", "arb:line"]


def program(spec):
    path, _, lane = spec.rpartition(":")
    if not path:
        raise SystemExit("%s: say which lane is shared, as NAME:LANE" % spec)
    if not os.path.exists(path):
        path = os.path.join(PROGRAMS, path + ".pasm")
    return Program(path, lane)


def facts(p):
    def names(x):
        return ", ".join(sorted(p.lane(i) for i in x)) or "none"
    s = "%s: %s a message, shares %s, clock lanes: %s" % (
        p.name, "%d byte%s" % (p.per_message, "s"[:p.per_message != 1]) if p.per_message else "receive-only, 1 byte", p.lane(p.share), names(p.clocks))
    for d, c, lv in p.steady:
        s += "; %s may only move with %s %s inside a message" % (p.lane(d), p.lane(c), "low" if lv else "high")
    if p.timed:
        s += "; its listener keeps its own time"
    return s


def setup_text(s, clock):
    out = ["One time slot is %d clocks (%.2f us at %g MHz). Wires: %s = uio[0]%s, pulled up, never driven high." % (
        s.slot, s.slot / clock, clock, ", ".join(s.plan.wires), " to uio[%d]" % (len(s.plan.wires) - 1) if len(s.plan.wires) > 1 else ""),
        "Program memory 0 holds engines 0 and 1, memory 1 holds 2 and 3.", ""]
    for k, e in enumerate(s.engines):
        out.append("engine %d  %-22s role %s  row %3d (%d rows)  P0=%d P1=%d P2=%d  error row %d  %s first  open drain on all wires" % (
            (k, e.name, e.role, e.base, len(e.prog.rows)) + tuple(e.periods) + (s.errvec(k), "lsb" if e.prog.lsb_first else "msb")))
    out += ["", "Each round, in this order (the last one starts it):"]
    out += ["  %d byte%s to engine %d" % (s.bytes_in(k), "s"[:s.bytes_in(k) != 1], k) for k in s.order() if s.bytes_in(k)]
    out.append("A round takes %d clocks (%.1f us)." % (s.slots * s.slot, s.slots * s.slot / clock))
    for k, m in ((1, s.plan.m), (3, s.plan.n)):
        if m.p.timed:
            bit = m.fine * s.slot
            out.append("%s: %d clocks for its shortest row, %.0f a second at %g MHz." % (m.p.name, bit, clock * 1e6 / bit, clock))
    limits = [", ".join([w] + ["shortest %s %.2f us" % (n, x * s.slot / clock) for n, x in (("low", lo), ("high", hi)) if x]) for w, lo, hi in pulses(s)]
    if limits:
        out.append("Compare with the data sheet of the device (--hold makes these longer): %s." % "; ".join(limits))
    return "\n".join(out) + "\n"


def read(path):
    if os.path.exists(path):
        with open(path) as f:
            return f.read()
    return None


def command(a, b, slot, hold):
    return "%s %s --slot %d%s" % (a, b, slot, " --hold %d" % hold if hold > 1 else "")


def pulses(s):
    """[(wire, shortest low, shortest high)] in slots, for the clock wires, inside a round."""
    out = []
    for w in s.plan.wires:
        if not any(m.p.lane(i) for m in (s.plan.m, s.plan.n) for i, x in m.wires.items() if x == w and i in m.p.clocks and i != m.p.share):
            continue
        levels = [emit.level(s.plan, k, w) for k in range(len(s.plan.path))]
        runs = [(v, len(list(g))) for v, g in itertools.groupby(1 if v is None else v for v in levels)][1:-1]
        out.append((w, min([n for v, n in runs if v == 0] or [0]), min([n for v, n in runs if v == 1] or [0])))
    return out


def outputs(s, clock, how):
    """{file name: text}: the four programs and the settings."""
    out = {"setup.txt": setup_text(s, clock)}
    for name, e in zip(("talker_1", "listener_1", "talker_2", "listener_2"), s.engines):
        out[name + ".pasm"] = "; %s, written by: python3 fit/fit.py %s\n" % (e.name, how) + e.text
    return out


def shipped(name):
    """The Setup of one of these sets."""
    a, b, slot, hold = SHIPPED[name]
    return emit.Setup(plan(program(a), program(b), hold=hold), slot)


def ship(only_check):
    old = []
    for name, (a, b, slot, hold) in SHIPPED.items():
        d = os.path.join(HERE, "programs", name)
        for f, text in outputs(shipped(name), 60, command(a, b, slot, hold)).items():
            f = os.path.join(d, f)
            if read(f) != text:
                old.append(os.path.relpath(f, ROOT))
                if not only_check:
                    os.makedirs(d, exist_ok=True)
                    with open(f, "w") as h:
                        h.write(text)
    if only_check and old:
        print("out of date: %s; run python3 fit/fit.py --programs" % ", ".join(old))
    return 1 if only_check and old else 0


def table(new):
    """Every pair of the example programs, or the programs in `new` beside each example and each other."""
    known, bad, notes = [program(x) for x in EXAMPLES], 0, []
    rows, cols = known, known
    if new:
        rows, out = [], []
        for x in new:
            try:
                p = program(x)
                good, n, first = check.run(emit.Alone(p), 5) if p.per_message else (0, 0, "")
                if good != n:
                    raise Cannot("%s doesn't get its bytes across by itself: %s" % (p.name, first))
                rows.append(p)
            except Cannot as e:
                out.append("- %s." % e)
        print("\n".join(out + [""]) if out else "", end="")
        cols = known + rows
    print("| | %s |\n|---|%s" % (" | ".join(p.name for p in cols), "---|" * len(cols)))
    for i, p in enumerate(rows):
        row = []
        for q in cols:
            if cols.index(q) < i + (len(known) if new else 0) and q in rows:
                row.append("")                                     # already in the row above
                continue
            try:
                s = emit.fastest(plan(p, q))
                good, n, first = check.run(s, 5)
                bad += good != n
                row.append("fits" if good == n else "**CHECK FAILED** " + first)
            except Cannot as e:
                notes.append("%s + %s: %s." % (p.name, q.name, e))
                row.append("no (%d)" % len(notes))
            except GaveUp:
                row.append("no answer")
        print("| **%s** | %s |" % (p.name, " | ".join(row)), flush=True)
    print()
    for k, t in enumerate(notes):
        print("%d. %s" % (k + 1, t))
    print()
    for x in [] if new else NOT_PLANNED:
        try:
            print("- %s: %s" % (x, facts(program(x))))
        except Cannot as e:
            print("- %s." % e)
    return 2 if bad else 0


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("programs", nargs="*", metavar="NAME:LANE")
    a.add_argument("--alone", action="store_true", help="check one program by itself")
    a.add_argument("--table", action="store_true", help="every pair of the example programs, or the given programs beside each of them")
    a.add_argument("--programs", dest="programs_kept", action="store_true", help="rewrite the sets kept in fit/programs/")
    a.add_argument("--in-step", action="store_true", help="with --programs: only check that they are up to date")
    a.add_argument("--slot", type=int, default=0, help="clocks in a time slot, 6 or more (default 26)")
    a.add_argument("--hold", type=int, default=1, help="slots every row of a clocked program lasts at least, for slower devices (default 1)")
    a.add_argument("--rate", type=float, default=0, help="rows a second of the first self-timed program, e.g. 115200 (sets --slot)")
    a.add_argument("--clock", type=float, default=60, help="chip clock in MHz")
    a.add_argument("--most", type=int, default=8, help="messages to try between the two (default 8)")
    a.add_argument("--rounds", type=int, default=20, help="random rounds to check")
    a.add_argument("--record", help="also write the wires to this file, one byte a clock (sigrok: binary:numchannels=4)")
    a.add_argument("--out", default=os.path.join(HERE, "out"))
    a.add_argument("-v", action="store_true", help="show every try")
    o = a.parse_args()
    if o.table:
        return table(o.programs)
    if o.programs_kept:
        return ship(o.in_step)
    try:
        ps = [program(x) for x in o.programs]
        for p in ps:
            print(facts(p))
        if o.alone:
            s = emit.Alone(ps[0], slot=o.slot or 8)
            good, n, first = check.run(s, o.rounds)
            print("alone on the chip's Verilog: %d of %d random rounds right%s" % (good, n, "" if good == n else "\n" + first))
            return 0 if good == n else 2
        if len(ps) != 2:
            a.error("give two programs")
        pl = plan(*ps, most=o.most, hold=o.hold, verbose=o.v)
        slot = max(o.slot or 26, 0 if o.slot else emit.Setup(pl, 99).min_slot)
        if o.rate:
            m = next((m for m in (pl.m, pl.n) if m.p.timed), None)
            slot = round(o.clock * 1e6 / o.rate / m.fine) if m else slot
        s = emit.Setup(pl, slot)
        for e in s.engines[1::2]:
            if e.base + len(e.prog.rows) > 256:
                raise Cannot("%s and its listener need %d rows, a program memory has 256" % (e.name, e.base + len(e.prog.rows)))
    except Cannot as e:
        print("REFUSED: %s" % e)
        return 1
    except GaveUp as e:
        print("NO ANSWER: %s" % e)
        return 2
    print("FITS: %d message%s of %s beside %d of %s in %d slots (0 1 fixed, a b data bits, . nobody looks, ? left to the other device)" % (
        pl.m.count, "s"[:pl.m.count != 1], ps[0].name, pl.n.count, ps[1].name, s.slots))
    print(pl.picture())
    os.makedirs(o.out, exist_ok=True)
    files = outputs(s, o.clock, command(*o.programs, slot, o.hold))
    for name, text in files.items():
        with open(os.path.join(o.out, name), "w") as f:
            f.write(text)
    print("\n" + files["setup.txt"])
    good, n, first = check.run(s, o.rounds, record=o.record)
    print("on the chip's Verilog, both listeners as written: %d of %d random rounds right%s" % (good, n, "" if good == n else "\n" + first))
    return 0 if good == n else 2


if __name__ == "__main__":
    sys.exit(main())
