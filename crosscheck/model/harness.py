# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Run the same case on the model and on the chip's Verilog (Icarus), and compare
everything both can show, on every clock.

What is compared after every clock edge: the eight pads (level and whether driven), the
loopback bus, the edit count and the edge probe, and for each engine the row number, error count, frame count, halted flag, the
first-error record (code, row, tick, lane) and the fill of both FIFOs. At the end of a case
every received byte is read out and compared too.
"""
import atexit
import os
import shutil
import subprocess
import sys
import tempfile

from chip import Chip

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = tempfile.mkdtemp(prefix="crosscheck_")
atexit.register(lambda pid=os.getpid(): os.getpid() == pid and shutil.rmtree(WORK, True))
START_DELAY = 1        # clocks from the edge that sets the run bit to the engine's first clock


class Case:
    def __init__(self, name, image, configs, tx=(), clocks=600, push=None, outside=None,
                 bridge=0, edit=None, probe_pad=None):
        self.name, self.image, self.configs = name, list(image), list(configs)
        self.tx, self.clocks = [list(t) for t in tx], clocks
        self.push = push or {}
        self.outside = outside or {}       # {clock: (uio, ui)} or a device with .step(chip)
        self.bridge, self.edit, self.probe_pad = bridge, edit, probe_pad

    @staticmethod
    def from_scenario(s):
        return Case(s.name, s.image, s.configs, s.tx, s.clocks, s.push, s.outside)


SIGNALS = ("pad levels", "pads driven", "loopback bus", "edit count", "probe edges",
           "probe shortest gap")
PER_ENGINE = ("row", "errors", "frames", "error latched", "halted", "first error code",
              "first error row", "first error tick", "first error lane", "RX level", "TX level")


def model_state(chip):
    levels, driven = 0, 0
    for k, d in enumerate(chip.driven["uio"]):
        levels |= (1 if d is None else d) << k
        driven |= (d is not None) << k
    probe = (chip.probe.edges, chip.probe.shortest) if chip.probe else (None, None)
    state = [levels, driven, sum(v << k for k, v in enumerate(chip.wires["loop"])),
             chip.edits, *probe]
    for e, running in zip(chip.engines, chip.running):
        if not running:
            state.append((None,) * 9 + (len(e.rx), len(e.tx)))
        else:
            first = e.first_error or (0, 0, 0, 0)
            state.append((e.pc, e.errors, e.valid, int(e.first_error is not None), int(e.halted),
                          first[0], first[1], first[2], first[3], len(e.rx), len(e.tx)))
    return tuple(state)


def run_model(case):
    """(state after every clock, bytes left in each RX FIFO, what outside devices did)
    The states stop early if the program does something undefined."""
    chip = Chip(case.image, case.configs, bridge=case.bridge, edit=case.edit,
                probe_pad=case.probe_pad)
    for e, data in enumerate(case.tx):
        chip.engines[e].tx.extend(data)
    trace, moves, defined = [], {}, True
    for t in range(case.clocks):
        if hasattr(case.outside, "step"):
            uio, ui = case.outside.step(chip), None
        else:
            uio, ui = case.outside.get(t, (None, None))
        chip.clock(uio=uio, ui=ui, push=case.push.get(t, ()))
        now = (tuple(chip.outside_uio), tuple(chip.outside_ui))
        if t == 0 or now != before:
            moves[t] = now
        before = now
        defined = defined and not any(e.undefined for e in chip.engines)
        if defined:
            trace.append(model_state(chip))
    return trace, [e.rx if defined else None for e in chip.engines], moves


def config_registers(c):
    p = c.periods
    return [c.role, p[0] & 255, p[0] >> 8, p[1] & 255, p[1] >> 8, p[2] & 255, p[2] >> 8,
            c.invert << 4 | c.open_drain, c.lsb_first, c.errvec, c.entry,
            c.watchdog & 255, c.watchdog >> 8, 0, c.pin_mode | c.lane_offset << 2,
            c.nrzi | c.stuffing << 4 | c.crc16 << 5]


def script(number, case, moves):
    """The case as commands for tb_compare.v."""
    out = ["5 0 f 0", "1 0 0 0", "6 %x 0 0" % number, "8 6 0 0"]
    for word in case.image:
        out += ["2 6 0 %x" % (word >> 8 * i & 255) for i in range(6)]
    run = 0
    for e, c in enumerate(case.configs):
        if c is not None:
            run |= 1 << e
            out += ["2 2 %x %x" % (0x20 * e + i, v) for i, v in enumerate(config_registers(c))]
    for e, data in enumerate(case.tx):
        out += ["2 4 %x %x" % (e, b) for b in data]
    if case.edit:
        out += ["2 2 %x %x" % (0x78 + i, v) for i, v in enumerate(case.edit)]
    # written twice: a write that changes the pad can itself look like an edge (ISA.md 5b)
    out += ["2 2 77 %x" % (case.probe_pad or 0), "4 5 0 0", "2 2 77 %x" % (case.probe_pad or 0)]
    out.append("2 2 7c %x" % (case.bridge | (0x80 if case.edit else 0)))
    out.append("3 2 7e %x" % run)
    if START_DELAY > 1:
        out.append("4 %x 0 0" % (START_DELAY - 1))
    # clocks on which nothing happens outside are run by one command
    t = 0
    events = sorted(t for t in set(moves) | set(case.push) if t < case.clocks)
    for ev in events + [case.clocks]:
        if ev > t:
            out.append("4 %x 0 0" % (ev - t))
            t = ev
        if ev == case.clocks:
            break
        pushes = case.push.get(ev, [])
        assert len(pushes) <= 1, "the host writes one byte a clock"
        out.append("3 4 %x %x" % pushes[0] if pushes else "4 1 0 0")
        t += 1
        if ev in moves:
            uio, ui = moves[ev]
            low = sum((v == 0) << k for k, v in enumerate(uio))
            out.append("5 %x %x 0" % (low, sum(v << (k - 4) for k, v in enumerate(ui) if k > 3)))
    out += ["7 %x 0 0" % e for e in range(4)]
    return out


def build_simulator(root, name):
    """Compile the chip in the repo copy `root`; returns the simulator file."""
    if not shutil.which("iverilog"):
        sys.exit("Icarus Verilog (iverilog) is needed to run the chip's Verilog.")
    vvp = os.path.join(WORK, "%s_%d.vvp" % (name, os.getpid()))
    src = os.path.join(root, "src")
    files = [os.path.join(d, f) for d in (src, os.path.join(root, "test", "sram_model"))
             for f in sorted(os.listdir(d)) if f.endswith(".v")]
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-I", src, "-s", "tb_compare",
                    "-o", vvp, os.path.join(HERE, "tb_compare.v")] + files,
                   check=True, stderr=subprocess.DEVNULL)
    return vvp


def chip_state(line):
    """One line of the trace, in the same form as model_state(). None if the chip shows an
    unknown value (X): that never matches."""
    if "x" in line.lower() or "z" in line.lower():
        return None
    w = [int(x, 16) for x in line.split()]
    (levels, driven, loop, pc, errors, valid, latched, halted, code, err_pc, tick, lane,
     rx, tx, edits, edges, gap) = w
    state = [levels, driven, loop, edits, edges, gap]
    for e in range(4):
        b, h = 8 * e, 16 * e
        # the first-error record means nothing until an error is latched
        first = (code >> 2 * e & 3, err_pc >> b & 255, tick >> h & 65535, lane >> 3 * e & 7) \
            if latched >> e & 1 else (0, 0, 0, 0)
        state.append((pc >> b & 255, errors >> b & 255, valid >> b & 255, latched >> e & 1,
                      halted >> e & 1) + first + (rx >> 5 * e & 31, tx >> 5 * e & 31))
    return tuple(state)


class Difference:
    def __init__(self, clock, what, model, chip, engine=None):
        self.clock, self.what, self.model, self.chip = clock, what, model, chip
        self.engine = engine

    def __str__(self):
        who = "" if self.engine is None else "engine %d " % self.engine
        return "clock %s: %s%s: model %s, chip %s" % (self.clock, who, self.what, self.model,
                                                      self.chip)


def first_difference(want, got, want_rx, got_rx):
    for t, (m, c) in enumerate(zip(want, got)):
        if m == c:
            continue
        if c is None:
            return Difference(t, "unknown value", "none", "X")
        n = len(SIGNALS)
        for k in range(n):
            if m[k] is not None and m[k] != c[k]:
                show = bin if k < 3 else int
                return Difference(t, SIGNALS[k], show(m[k]), show(c[k]))
        for e in range(4):
            for name, x, y in zip(PER_ENGINE, m[n + e], c[n + e]):
                if x is not None and x != y:
                    return Difference(t, name, x, y, e)
    for e in range(4):
        # the chip may store another byte while the FIFO is being read out: compare the ones
        # that were there (their number was already compared on the last clock)
        if want_rx[e] is not None and want_rx[e] != got_rx[e][:len(want_rx[e])]:
            return Difference("end", "received bytes", want_rx[e], got_rx[e], e)
    return None


def run_cases(cases, vvp, tag="run", models=None):
    """Yields (case, None or Difference) for every case. `models`: results of run_model, if
    the caller has them already."""
    models = models or [run_model(c) for c in cases]
    base = os.path.join(WORK, "%s_%d" % (tag, os.getpid()))
    with open(base + ".txt", "w") as f:
        for n, (case, (_, _, moves)) in enumerate(zip(cases, models)):
            f.write("\n".join(script(n, case, moves)) + "\n")
    subprocess.run(["vvp", "-n", vvp, "+script=" + base + ".txt", "+trace=" + base + ".trace"],
                   check=True, stdout=subprocess.DEVNULL)
    with open(base + ".trace") as f:
        blocks = f.read().split("case ")[1:]
    assert len(blocks) == len(cases), "the simulator stopped early"
    for case, (trace, rx, _), block in zip(cases, models, blocks):
        lines = block.split("\n")[1:]
        states = lines[:next(k for k, ln in enumerate(lines) if ln.startswith("rx"))]
        states = states[len(states) - case.clocks - START_DELAY:]
        got_rx = [[int(b, 16) if b.isalnum() and "x" not in b.lower() else None for b in ln.split()[2:]] for ln in lines if ln.startswith("rx")]
        got = [chip_state(ln) for ln in states[START_DELAY:]]
        assert len(got) == case.clocks, (len(got), case.clocks)
        case.compared = len(trace)                      # clocks that were defined
        yield case, first_difference(trace, got, rx, got_rx)
    os.remove(base + ".txt")
    os.remove(base + ".trace")
