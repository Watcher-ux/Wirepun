# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Two messages on one wire at the same moment, checked from the chip's pins only.

The talkers in fit/programs/ are loaded through the host SPI, onto pads that two or more engines
share (pin mode 1, wired-AND, pulled up). Readers written here in plain Python, which know nothing
of the plan, watch the pads; so do the repo's own listener programs on the chip's other engines."""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge

from test import ROOT, setup, config_program  # also puts asm/ on the path
sys.path.insert(0, os.path.join(ROOT, "fit"))
import fit  # noqa: E402

SLOT = 8  # clocks in a time slot here; fit/programs/*/setup.txt uses 26 and 52, for standard baud rates


class Uart:
    """8N1 receiver: three looks around the middle of each bit, majority wins."""

    def __init__(self, wire, bit):
        self.wire, self.bit, self.got, self.errors, self.t = wire, bit, [], [], None

    def clock(self, v):
        if self.t is None:
            if v >> self.wire & 1 == 0:
                self.t, self.votes, self.byte = 0, 0, 0
            return
        self.t += 1
        n, at = divmod(self.t, self.bit)
        if at in (self.bit * 7 // 16, self.bit // 2, self.bit * 9 // 16):
            self.votes += v >> self.wire & 1
        if at == self.bit * 9 // 16:
            b, self.votes = int(self.votes >= 2), 0
            if n == 0 and b or n == 9 and not b:
                self.errors.append("start" if n == 0 else "stop")
                self.t = None
            elif n == 9:
                self.got.append(self.byte)
                self.t = None
            elif n:
                self.byte |= b << n - 1


class I2cTarget:
    """Target by the book: START and STOP are SDA edges while SCL is high, a bit is SDA at a rising
    SCL. It answers every byte with an ACK, through the pads' external pull-down."""

    def __init__(self, dut, scl, sda):
        self.dut, self.scl, self.sda, self.got, self.errors = dut, scl, sda, [], []
        self.was, self.n = (1, 1), None

    def clock(self, v):
        c, d = v >> self.scl & 1, v >> self.sda & 1
        c0, d0 = self.was
        self.was = c, d
        if c0 and c and d != d0:
            if d == 0:
                self.n, self.msg, self.byte = 0, [], 0
            else:
                if self.n != 1:                                    # STOP comes after the clock's rise: one spare bit
                    self.errors.append("STOP after %s bits" % self.n)
                self.got.append(self.msg)
                self.n = None
        elif self.n is not None and c and not c0:
            if self.n < 8:
                self.byte = self.byte << 1 & 255 | d
            self.n += 1
        elif self.n is not None and c0 and not c:
            if self.n == 8:
                self.msg.append(self.byte)
                self.dut.uio_ext_low.value = 1 << self.sda
            elif self.n == 9:
                self.dut.uio_ext_low.value = 0
                self.n = 0


async def watch(dut, readers):
    while True:
        await RisingEdge(dut.clk)
        v = int(dut.uio_in.value)
        for r in readers:
            r.clock(v)


async def start(h, name, engines):
    """Load one set of fit/programs/ through the host pins and start the named engines."""
    assert fit.ship(only_check=True) == 0                          # the files are what the tool writes today
    s = fit.shipped(name)
    d = os.path.join(ROOT, "fit", "programs", name)
    progs = []
    for k, f in enumerate(("talker_1", "listener_1", "talker_2", "listener_2")):
        prog = fit.emit.pasm.assemble_file(os.path.join(d, f + ".pasm"), s.engines[k].base)
        assert prog.rows == s.engines[k].prog.rows
        progs.append(prog)
        await h.write_regs(0x7F, [1 << k // 2])                    # engines 0, 1 and 2, 3 have a memory each
        await h.write_rows(s.engines[k].base, prog.rows)
    await h.write_regs(0x7F, [3])
    for k in engines:
        e, scale = s.engines[k], SLOT / s.slot
        p = [round((x + 1) * scale) - 1 if x > 4 else x for x in e.periods]
        prog = progs[k]
        await h.config(k, "AB".index(e.role), p[0], od=15, lsb=int(prog.lsb_first), errvec=s.errvec(k),
                       entry=e.base, pmode=1, p1=p[1], p2=p[2])
    await h.write_regs(0x7E, [sum(1 << k for k in engines)])
    return s


async def rounds(dut, h, s, data):
    """data[k]: the bytes for engine k, a list for every round."""
    for n in range(max(len(x) for x in data.values())):
        for k in s.order():
            if k in data:
                await h.push(k, data[k][n])
        await ClockCycles(dut.clk, (s.slots + 10) * SLOT)


@cocotb.test()
async def test_one_wire_two_baud_rates(dut):
    """uio[0] alone carries two texts: a UART receiver at one speed reads the first, one at half
    that speed reads the second."""
    h = await setup(dut)
    s = await start(h, "onewire_speeds", (0, 1, 2, 3))
    fast, slow = Uart(0, 20 * SLOT), Uart(0, 40 * SLOT)
    cocotb.start_soon(watch(dut, [fast, slow]))
    a, b = fit.DEMO
    heard = [], []
    for n in range(0, len(b), 6):                                  # the chip's FIFOs hold 16 bytes: read them on the way
        now = b[n:n + 6]
        await rounds(dut, h, s, {0: [a[2 * i:2 * i + 2] for i in range(n, n + len(now))], 2: [now[i:i + 1] for i in range(len(now))]})
        heard[0].extend(await h.pop(1, 2 * len(now)))
        heard[1].extend(await h.pop(3, len(now)))
    dut._log.info("one wire reads %r at one speed and %r at half of it", bytes(fast.got), bytes(slow.got))
    assert bytes(fast.got) == a and bytes(slow.got) == b and not fast.errors + slow.errors
    assert (bytes(heard[0]), bytes(heard[1])) == (a, b)
    for k in range(4):
        assert (await h.status(k))["err_count"] == 0, k


@cocotb.test()
async def test_uart_text_inside_i2c_writes(dut):
    """SDA carries UART text while SCL and SDA carry I2C writes to a target outside the chip, which
    pulls SDA low for its ACKs. The chip's own UART listener hears the text too."""
    h = await setup(dut)
    s = await start(h, "onewire_uart_i2c", (0, 1, 2))
    scl, sda = s.plan.wires.index("scl"), s.plan.m.wires[0]
    sda = s.plan.wires.index(sda)
    text, i2c = Uart(sda, s.plan.m.fine * SLOT), I2cTarget(dut, scl, sda)
    cocotb.start_soon(watch(dut, [text, i2c]))
    nu, ni = s.bytes_in(0), s.bytes_in(2)
    msgs = [[0x78, 0x00], [0x78, 0xA5], [0x78, 0xFF], [0x00, 0x55]]
    assert ni == 2
    say = b"Hi on SDA, no spare pin."[:nu * len(msgs)]
    await rounds(dut, h, s, {0: [say[nu * i:nu * i + nu] for i in range(len(msgs))], 2: msgs})
    dut._log.info("SDA reads %r as UART, the target got %r, errors %r %r", bytes(text.got), i2c.got, text.errors, i2c.errors)
    assert bytes(text.got) == say and i2c.got == msgs and not text.errors + i2c.errors
    assert bytes(await h.pop(1, len(say))) == say
    for k in range(3):
        assert (await h.status(k))["err_count"] == 0, k
