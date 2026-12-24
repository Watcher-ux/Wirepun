# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Every example program (asm/programs/*.pasm), set up the way it is meant to
be used: a talker, a listener and a passive checker on shared wires, with the bytes that
should come out. Used by selftest.py (model alone) and compare.py (model against the chip).
"""
import os
import sys

from chip import Chip, Config
from rows import A, B, MON

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "asm"))
import pasm                                                          # noqa: E402

ROLE_NAME = {A: "A", B: "B", MON: "MON"}


class Scenario:
    def __init__(self, name, image, configs, tx, clocks, expect, push=None, outside=None):
        self.name = name
        self.image = image              # program rows, from row 0
        self.configs = configs          # one Config or None per engine
        self.tx = tx                    # bytes waiting in each send FIFO at the start
        self.clocks = clocks
        self.expect = expect            # {engine: the bytes it receives first}, no errors
        self.push = push or {}          # {clock: [(engine, byte)]}
        self.outside = outside or {}    # {clock: (uio levels, ui levels)}, or an outside
                                        # device: an object with step(chip) -> uio levels

    def run(self):
        chip = Chip(self.image, self.configs)
        for engine, data in enumerate(self.tx):
            if data:
                chip.engines[engine].tx.extend(data)
        for t in range(self.clocks):
            if hasattr(self.outside, "step"):
                uio, ui = self.outside.step(chip), None
            else:
                uio, ui = self.outside.get(t, (None, None))
            chip.clock(uio=uio, ui=ui, push=self.push.get(t, ()))
        return chip


def load(name, base=0):
    return pasm.assemble_file(os.path.join(ROOT, "asm", "programs", name + ".pasm"), base)


def config(prog, role, base=0, periods=(12, 12, 1), **more):
    errvec = prog.role_errvec.get(ROLE_NAME[role], prog.errvec) + base
    return Config(role=role, periods=periods, lsb_first=int(prog.lsb_first), entry=base,
                  errvec=errvec, open_drain=sum(1 << i for i, x in enumerate(prog.opendrain) if x),
                  **more)


def trio(name, tx, expect, clocks, periods=(12, 12, 1), label="", push=None, **more):
    """Talker, listener and checker running the same rows on the loopback bus."""
    prog = load(name)
    return Scenario(name + label, prog.rows,
                    [config(prog, role, periods=periods, **more) for role in (A, B, MON)],
                    tx, clocks, expect, push)


def all_scenarios():
    text = [0x55, 0xA3, 0x00, 0xFF]
    s = []
    for name in ("uart", "uart_full", "uart_l1", "uart_8e1"):
        s.append(trio(name, [text], {1: text, 2: text}, 3500))
    s.append(trio("uart", [text], {1: text, 2: text}, 3500, label="_inverted", invert=1))

    for name in ("spi_mode0", "spi_mode1"):
        for cpol in (0, 1):
            s.append(trio(name, [[0x5A, 0xC3], [0x11, 0xEE]],
                          {0: [0x11, 0xEE], 1: [0x5A, 0xC3], 2: [0x5A, 0x11, 0xC3, 0xEE]},
                          1500, label="_cpol%d" % cpol, invert=cpol << 1))
    for name, talker in (("spi_mosi", "spi_mode0"), ("spi_mosi1", "spi_mode1")):
        talk, base = load(talker), 16
        listen = load(name, base)
        s.append(Scenario(name, talk.rows + [0] * (base - len(talk.rows)) + listen.rows,
                          [config(talk, A), None, config(listen, MON, base)],
                          [[0x5A, 0xC3]], 1500, {0: [0xFF, 0xFF], 2: [0x5A, 0xC3]}))

    s.append(trio("i2c_write", [[0xA0, 0x3C]], {1: [0xA0, 0x3C], 2: [0xA0, 0x3C]}, 2500))
    ask, answer = [0xA0, 0x10, 0xA1], [0x5A, 0xC3]
    s.append(trio("i2c_read", [ask, answer], {0: answer, 1: ask, 2: ask + answer}, 4000))
    s.append(trio("i2c_read_ts", [ask], {0: answer, 1: ask, 2: ask + answer}, 8000,
                  push={2600: [(1, 0x5A)], 4500: [(1, 0xC3)]}))
    prog, base = load("i2c_read"), 64
    sniff = load("i2c_sniff", base)
    s.append(Scenario("i2c_sniff", prog.rows + [0] * (base - len(prog.rows)) + sniff.rows,
                      [config(prog, A, periods=(24, 24, 1)), config(prog, B, periods=(24, 24, 1)),
                       config(sniff, MON, base, periods=(4, 1, 1))],
                      [ask, answer], 7000, {0: answer, 1: ask, 2: ask + answer}))
    s.append(i2c_read_cs())
    s.append(i2c_stretch())

    s.append(trio("ps2_rx", [[0x00, 0xA7]], {1: [0x00, 0xA7], 2: [0x00, 0xA7]}, 4000))
    s.append(trio("ps2_tx", [[0x00, 0xA7]], {1: [0x00, 0xA7], 2: [0x00, 0xA7]}, 5000))
    for name in ("stream", "stream_full"):
        s.append(trio(name, [text], {1: text, 2: text}, 45 * 15))

    prog = load("arb")
    s.append(Scenario("arb", prog.rows,
                      [config(prog, A), config(prog, A), config(prog, B)],
                      [[0b10110010], [0b10100111]], 800, {2: [0b10100111]}))

    pair = dict(invert=0b10, nrzi=0b11)                      # dp on lane 0, dm on lane 1
    s.append(trio("usb_nrzi", [[0xA5, 0x00, 0x7E]], {1: [0xA5, 0x00, 0x7E],
                                                     2: [0xA5, 0x00, 0x7E]}, 1000, **pair))
    pid, data = 0xC3, [0xFF, 0x7F]
    s.append(trio("usb_ls", [[0x80, pid] + data], {1: [pid] + data, 2: [pid] + data}, 1300,
                  stuffing=1, crc16=1, **pair))
    token = [0x69, 0xFF, 0x02]                               # address 7F, endpoint 5
    got = [0x69, 0xFF, 0b010 << 5 | 0xFF >> 3]
    s.append(trio("usb_token", [[0x80] + token], {1: got, 2: got}, 1000, stuffing=1, **pair))
    return s


class SlowI2cTarget:
    """An outside I2C device on uio[0] (SCL) and uio[1] (SDA): ACKs its bytes, answers a read
    with `answer`, and holds SCL low for `hold` clocks after every ACK (clock stretching)."""

    def __init__(self, answer, hold):
        self.answer, self.hold = answer, hold

    def step(self, chip):
        if chip.time == 0:
            self.scl = self.sda = 1
            self.bits, self.byte, self.bytes, self.out = 0, 0, 0, list(self.answer)
            self.sending, self.pull, self.wait = False, None, 0
        scl, sda = chip.wires["uio"][:2]
        if scl and self.scl and sda != self.sda:            # START or STOP
            self.bits, self.bytes, self.sending, self.pull = 0, 0, False, None
        elif scl and not self.scl:                          # SCL rises: a bit is on the wire
            self.byte = (self.byte << 1 | sda) & 0xFF
            self.bits += 1
        elif self.scl and not scl and self.bits:            # SCL falls: get the next bit ready
            if self.bits == 8:
                read_address = self.bytes == 0 and self.byte & 1
                self.pull = None if self.sending else 0     # my ACK, or let the reader answer
                self.next_sending = self.sending or read_address
            elif self.bits == 9:
                self.bits, self.bytes, self.wait = 0, self.bytes + 1, self.hold
                self.sending = self.next_sending and bool(self.out)
                self.current = self.out.pop(0) if self.sending else 0
                self.pull = None
            if self.sending and self.bits < 8:
                self.pull = None if self.current >> (7 - self.bits) & 1 else 0
        self.scl, self.sda = scl, sda
        self.wait = max(self.wait - 1, 0)
        return [0 if self.wait else None, self.pull] + [None] * 6


def i2c_read_cs():
    """The controller that waits for a slow target. An engine can't be that target (see the
    header of the .pasm), so the target here is an outside device."""
    prog = load("i2c_read_cs")
    ask, answer = [0xA0, 0x10, 0xA1], [0x5A, 0xC3]
    return Scenario("i2c_read_cs", prog.rows, [config(prog, A, pin_mode=0), None,
                                               config(prog, MON, pin_mode=0)],
                    [ask], 5000, {0: answer, 2: ask + answer}, outside=SlowI2cTarget(answer, 90))


def i2c_stretch():
    prog = load("i2c_stretch")
    outside = {t: ([0 if 100 <= t < 400 else None] + [None] * 7, None) for t in (0, 100, 400)}
    return Scenario("i2c_stretch", prog.rows, [config(prog, A, pin_mode=0)], [], 900, None,
                    outside=outside)
