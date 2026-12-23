# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Top-level tests for tt_um_watcher_protoemu_b. They use only the chip's pins
(host SPI, uio pads), so they run unchanged on the gate-level netlist.
Programs are assembled from asm/programs with the repo's own assembler and
loaded at run time: this is the post-fabrication programming path."""
import os
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path[:0] = [os.path.join(ROOT, "asm"), os.path.join(ROOT, "driver"),
                os.path.join(ROOT, "driver", "examples")]
import pasm  # noqa: E402
import protoemu as drv  # noqa: E402  the board's MicroPython driver, run here unchanged
import programs as drv_programs  # noqa: E402
import export_programs  # noqa: E402
import uart_demo  # noqa: E402
import pasm_mp  # noqa: E402  the board's own assembler
import identify  # noqa: E402  idea 2 helper: what is on the sniff pads?
import identify_demo  # noqa: E402
try:
    from cocotb import bridge, resume
except ImportError:                      # cocotb 2.1 keeps them in cocotb._bridge
    from cocotb._bridge import bridge, resume

PROG = os.path.join(ROOT, "asm", "programs")
HALF = 8  # SCK half period in clk cycles (SCK = clk/16)
FL = 1    # fast test branch: with prefetch a row lasts P + 1 (P >= 2, or P >= 5 for a conditional row)


class Host:
    """Bit-banged SPI controller on ui_in[0]=SCK, ui_in[1]=CS_n, ui_in[2]=MOSI, MISO=uo_out[0]."""

    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b010

    def _set(self, sck=None, cs=None, mosi=None):
        for bit, v in ((0, sck), (1, cs), (2, mosi)):
            if v is not None:
                self.ui = (self.ui & ~(1 << bit)) | (int(v) << bit)
        self.dut.ui_in.value = self.ui

    async def xfer(self, data):
        out = []
        self._set(cs=0, sck=0)
        await ClockCycles(self.dut.clk, HALF)
        for b in data:
            r = 0
            for i in range(7, -1, -1):
                self._set(mosi=(b >> i) & 1)
                await ClockCycles(self.dut.clk, HALF)
                self._set(sck=1)
                r = (r << 1) | (int(self.dut.uo_out.value) & 1)
                await ClockCycles(self.dut.clk, HALF)
                self._set(sck=0)
            out.append(r)
        await ClockCycles(self.dut.clk, HALF)
        self._set(cs=1)
        await ClockCycles(self.dut.clk, HALF)
        return out

    async def write_rows(self, start, rows):
        """Command 0x01 (5 bytes a row, bits 40-47 written as 0) unless a row uses bit 40
        or above (readback), then 0x06 (6 bytes a row, the whole 48-bit SRAM row)."""
        n = 6 if any(w >> 40 for w in rows) else 5
        data = []
        for w in rows:
            data += [(w >> (8 * i)) & 0xFF for i in range(n)]
        await self.xfer([0x06 if n == 6 else 0x01, start] + data)

    async def write_regs(self, addr, vals):
        await self.xfer([0x02, addr] + list(vals))

    async def read_regs(self, addr, n):
        return (await self.xfer([0x03, addr] + [0] * n))[2:]

    async def push(self, eng, data):
        await self.xfer([0x04, eng] + list(data))

    async def pop(self, eng, n):
        return (await self.xfer([0x05, eng] + [0] * n))[2:]

    async def config(self, eng, role, p0, od=0, lsb=0, errvec=0, entry=0, wdt=0, pmode=0, p1=1, p2=1, lsh=0):
        regs = [role, p0 & 0xFF, p0 >> 8, p1 & 0xFF, p1 >> 8, p2 & 0xFF, p2 >> 8, od, lsb,
                errvec, entry, wdt & 0xFF, wdt >> 8, 0, pmode | (lsh << 2)]
        await self.write_regs(0x20 * eng, regs)

    async def run(self, eng, on=1):
        await self.write_regs(0x20 * eng + 13, [on])

    async def status(self, eng):
        s = await self.read_regs(0x80 + 0x20 * eng, 8)
        return dict(pc=s[0], err_count=s[1], valid=s[2], err_latched=s[3] >> 7,
                    rx_empty=s[3] & 1, halted=(s[3] >> 1) & 1, tx_full=(s[7] >> 1) & 1)


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0b010
    dut.uio_ext_low.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    return Host(dut)


def load(name, base):
    return pasm.assemble_file(os.path.join(PROG, name), base)


ROLE = {"A": 0, "B": 1, "MON": 2}


async def config_program(h, eng, prog, base, role, p0, pmode, p1=1, lsh=0):
    ev = prog.role_errvec.get(role, prog.errvec) + base
    od = sum(1 << i for i, x in enumerate(prog.opendrain) if x)
    await h.config(eng, ROLE[role], p0, od=od, lsb=int(prog.lsb_first), errvec=ev, entry=base,
                   pmode=pmode, p1=p1, lsh=lsh)


async def start_program(h, eng, prog, base, role, p0, pmode, p1=1, lsh=0):
    await config_program(h, eng, prog, base, role, p0, pmode, p1=p1, lsh=lsh)
    await h.run(eng)


@cocotb.test()
async def test_id_and_registers(dut):
    h = await setup(dut)
    assert (await h.read_regs(0xFF, 1)) == [0xB2]
    await h.write_regs(0x20, [2, 0x34, 0x12])
    assert await h.read_regs(0x20, 3) == [2, 0x34, 0x12]


@cocotb.test()
async def test_uart_loopback_round_trip(dut):
    """Engine 0 talks, engine 1 listens, both running the SAME rows of the shared
    image, over the internal loopback bus (pin mode 3)."""
    h = await setup(dut)
    prog = load("uart.pasm", 0)
    await h.write_rows(0, prog.rows)
    await start_program(h, 1, prog, 0, "B", 30, pmode=3)
    await start_program(h, 0, prog, 0, "A", 30, pmode=3)
    data = [0x55, 0xA3, 0x00]
    await h.push(0, data)
    await ClockCycles(dut.clk, 12 * 34 * len(data) + 300)
    st = await h.status(1)
    assert st["err_count"] == 0 and st["valid"] == len(data), st
    assert await h.pop(1, len(data)) == data


@cocotb.test()
async def test_spi_loopback_full_duplex(dut):
    """SPI mode 0 rows placed at row 8 of the image: engine 0 controller, engine 1
    peripheral, bytes cross in both directions at once."""
    h = await setup(dut)
    prog = load("spi_mode0.pasm", 8)
    await h.write_rows(8, prog.rows)
    await start_program(h, 1, prog, 8, "B", 6, pmode=3)
    await start_program(h, 0, prog, 8, "A", 6, pmode=3)
    await h.push(1, [0x11, 0xEE])
    await h.push(0, [0x5A, 0xC3])
    await ClockCycles(dut.clk, 900)
    a, b = await h.status(0), await h.status(1)
    assert a["err_count"] == 0 and b["err_count"] == 0, (a, b)
    assert await h.pop(1, 2) == [0x5A, 0xC3]
    assert await h.pop(0, 2) == [0x11, 0xEE]


@cocotb.test()
async def test_two_protocols_on_pins(dut):
    """Concurrency from one image: engine 0 sends UART on uio[0] while engine 1
    is an SPI controller on uio[7:4]. Both are decoded from the pads here."""
    h = await setup(dut)
    uart, spi = load("uart.pasm", 0), load("spi_mode0.pasm", 8)
    await h.write_rows(0, uart.rows)
    await h.write_rows(8, spi.rows)
    P_U = 30
    trace = []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            trace.append(int(dut.uio_in.value))
    cocotb.start_soon(sample())
    await start_program(h, 0, uart, 0, "A", P_U, pmode=0)
    await start_program(h, 1, spi, 8, "A", 6, pmode=0)
    await h.push(0, [0x4B])
    await h.push(1, [0x96])
    await ClockCycles(dut.clk, 700)
    # UART on uio[0]: find the start bit, sample mid-bit (bit = P0 + fetch latency FL)
    line = [(v >> 0) & 1 for v in trace]
    t0 = line.index(0)
    bitlen = P_U + FL
    bits = [line[t0 + bitlen // 2 + k * bitlen] for k in range(10)]
    assert bits[0] == 0 and bits[9] == 1, bits
    assert sum(b << i for i, b in enumerate(bits[1:9])) == 0x4B
    # SPI on uio[7:4] = cs, sck, mosi, miso: sample MOSI on SCK rising edges while CS low
    cs = [(v >> 4) & 1 for v in trace]
    sck = [(v >> 5) & 1 for v in trace]
    mosi = [(v >> 6) & 1 for v in trace]
    got = [mosi[t] for t in range(1, len(trace)) if cs[t] == 0 and sck[t] and not sck[t - 1]]
    assert got[:8] == [(0x96 >> (7 - i)) & 1 for i in range(8)], got
    st = await h.status(1)
    assert st["err_count"] == 0
    assert await h.pop(1, 1) == [0xFF]      # nobody drives MISO: pull-up reads 1s


@cocotb.test()
async def test_nrzi_usb_pair(dut):
    """N16: NRZI data lanes. Engine 0 sends a USB-shaped packet (K, 3 NRZI bytes,
    SE0 SE0 J) on the pair dp=uio[0], dm=uio[1] (dm also inverted, N15). The pads
    are decoded here with the USB rule (0 = level change), and engine 1 receives
    the same rows on the same pads (pin mode 1)."""
    h = await setup(dut)
    prog = load("usb_nrzi.pasm", 0)
    await h.write_rows(0, prog.rows)
    P = 30
    trace = []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            trace.append((int(dut.uio_in.value) & 3, int(dut.uio_oe.value) & 3))
    cocotb.start_soon(sample())
    # engine 0 talks on its own uio nibble; engine 1 listens on the same pads (pin mode 1)
    for eng, role, pmode in ((0, "A", 0), (1, "B", 1)):
        await h.config(eng, ROLE[role], P, od=0b0010 << 4, lsb=1, errvec=0, entry=0, pmode=pmode)
        await h.write_regs(0x20 * eng + 15, [0b0011])      # NRZI on dp and dm
    assert await h.read_regs(15, 1) == [0b0011]
    await h.run(1)
    await h.run(0)
    data = [0xA5, 0x00, 0x7E]
    await h.push(0, data)
    await ClockCycles(dut.clk, 30 * (P + FL) * 3 + 600)
    st0, st1 = await h.status(0), await h.status(1)
    assert st0["err_count"] == 0 and st1["err_count"] == 0, (st0, st1)
    assert st1["valid"] == 3, st1
    assert await h.pop(1, 3) == data
    # pads: while engine 0 drives both, dm is the inverse of dp except in SE0
    driven = [lv for lv, oe in trace if oe == 3]
    assert driven, "engine 0 never drove the pair"
    assert all(lv != 3 for lv in driven), "SE1 on the pair"
    assert any(lv == 0 for lv in driven), "no SE0 end of packet"
    # decode dp from the pads: K at t0, then rows of P+FL cycles (+FL+1 for the byte setup row)
    dp = [lv & 1 for lv, oe in trace]
    t0 = next(t for t in range(len(trace)) if trace[t][1] == 3 and dp[t] == 0)
    row = P + FL
    lvl, bits, t = 0, [], t0 + row + FL + 1
    for k in range(8):
        v = dp[t + row // 2]
        bits.append(1 if v == lvl else 0)
        lvl, t = v, t + row
    assert sum(b << i for i, b in enumerate(bits)) == data[0], bits


@cocotb.test()
async def test_shared_sram_high_rows_and_write_guard(dut):
    """The shared image is one 256x48 IHP SRAM. A UART program at row 200 runs on both
    engines (same rows, fixed turns). A row write while an engine runs is ignored (the
    SRAM's one port is busy with fetches), so the running program keeps working."""
    h = await setup(dut)
    base = 200
    prog = load("uart.pasm", base)
    await h.write_rows(base, prog.rows)
    await start_program(h, 1, prog, base, "B", 30, pmode=3)
    await start_program(h, 0, prog, base, "A", 30, pmode=3)
    data = [0x3C, 0xC3]
    await h.push(0, data)
    await ClockCycles(dut.clk, 12 * 34 * len(data) + 300)
    st = await h.status(1)
    assert st["err_count"] == 0 and st["valid"] == len(data), st
    assert st["pc"] >= base, st
    assert await h.pop(1, len(data)) == data
    await h.write_rows(base, [0] * len(prog.rows))   # ignored: engines are running
    data = [0x81]
    await h.push(0, data)
    await ClockCycles(dut.clk, 12 * 34 * len(data) + 300)
    st = await h.status(1)
    assert st["err_count"] == 0 and st["valid"] == 3, st
    assert await h.pop(1, 1) == data


async def send_uart_pad(dut, h, pad_bit, data, bit):
    for b in data:
        for v in [0] + [(b >> i) & 1 for i in range(8)] + [1, 1]:
            h.ui = (h.ui & ~(1 << pad_bit)) | (v << pad_bit)
            dut.ui_in.value = h.ui
            await ClockCycles(dut.clk, bit)


def decode_uart(levels, bit):
    """Bytes from a sampled UART line (one sample per clock), LSB first, 8N1."""
    out, t = [], 1
    while t < len(levels):
        if levels[t - 1] == 1 and levels[t] == 0:
            mid = t + bit // 2
            if mid + 9 * bit >= len(levels):
                break
            out.append(sum(levels[mid + (i + 1) * bit] << i for i in range(8)))
            t = mid + 9 * bit
        t += 1
    return out


@cocotb.test()
async def test_interposer_edit_rule(dut):
    """Idea 3, the interposer: engine 0 receives UART on pad ui_in[4] (pin mode 2); the
    bridge (0x7C bit 0) hands each byte to engine 1, which re-sends it as UART on uio[4]
    (its own nibble); the edit rule (0x78-0x7A, on with bit 7 of 0x7C) replaces every 'A'
    with 'Z' on the way. Both engines run from the one shared image. Decoded from the pad."""
    h = await setup(dut)
    uart = load("uart.pasm", 0)
    await h.write_rows(0, uart.rows)
    await h.write_regs(0x78, [0x41, 0xFF, 0x5A])
    await h.write_regs(0x7C, [0x81])
    assert await h.read_regs(0x78, 3) == [0x41, 0xFF, 0x5A]
    assert await h.read_regs(0x7C, 1) == [0x81]
    h.ui |= 1 << 4
    dut.ui_in.value = h.ui
    trace = []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            trace.append((int(dut.uio_in.value) >> 4) & 1)
    cocotb.start_soon(sample())
    await start_program(h, 1, uart, 0, "A", 30, pmode=0)
    await start_program(h, 0, uart, 0, "B", 30, pmode=2)
    await ClockCycles(dut.clk, 60)
    data = [0x41, 0x42, 0x41, 0x7E]
    await send_uart_pad(dut, h, 4, data, 30 + FL)
    await ClockCycles(dut.clk, 12 * (30 + FL) + 200)
    st0, st1 = await h.status(0), await h.status(1)
    assert st0["err_count"] == 0 and st1["err_count"] == 0, (st0, st1)
    assert decode_uart(trace, 30 + FL) == [0x5A, 0x42, 0x5A, 0x7E], decode_uart(trace, 30 + FL)
    assert await h.read_regs(0xFB, 1) == [2]          # edit count


@cocotb.test()
async def test_interposer_cross_block(dut):
    """Hybrid branch: the bridge ring across the two memories. Engines 1 and 3 both
    receive UART on pad ui_in[4] (pin mode 2); bridge bits 1 and 3 hand their bytes to
    engine 2 (other block, sends on uio[0]) and engine 0 (other block, sends on uio[1],
    lane offset 1). The edit rule replaces every 'A' with 'Z' on both paths."""
    h = await setup(dut)
    uart = load("uart.pasm", 0)
    await h.write_rows(0, uart.rows)                 # both memories (0x7F reset = both)
    await h.write_regs(0x78, [0x41, 0xFF, 0x5A])
    await h.write_regs(0x7C, [0x8A])                 # bridge 1 -> 2 and 3 -> 0, edit on
    h.ui |= 1 << 4
    dut.ui_in.value = h.ui
    tr2, tr0 = [], []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            v = int(dut.uio_in.value)
            tr2.append(v & 1)
            tr0.append((v >> 1) & 1)
    cocotb.start_soon(sample())
    await start_program(h, 2, uart, 0, "A", 30, pmode=0)
    await start_program(h, 0, uart, 0, "A", 30, pmode=0, lsh=1)
    await start_program(h, 1, uart, 0, "B", 30, pmode=2)
    await start_program(h, 3, uart, 0, "B", 30, pmode=2)
    await ClockCycles(dut.clk, 60)
    data = [0x41, 0x42, 0x41, 0x7E]
    await send_uart_pad(dut, h, 4, data, 30 + FL)
    await ClockCycles(dut.clk, 12 * (30 + FL) + 200)
    for e in range(4):
        st = await h.status(e)
        assert st["err_count"] == 0, (e, st)
    want = [0x5A, 0x42, 0x5A, 0x7E]
    assert decode_uart(tr2, 30 + FL) == want, ("1 -> 2", decode_uart(tr2, 30 + FL))
    assert decode_uart(tr0, 30 + FL) == want, ("3 -> 0", decode_uart(tr0, 30 + FL))
    assert await h.read_regs(0xFB, 1) == [4]          # edit count: 2 per path


@cocotb.test()
async def test_identify_unknown_baud(dut):
    """Idea 2, several listeners: a UART arrives on pad ui_in[4] at a bit time the chip is
    not told (47 cycles). The edge probe (0x77 = pad 12, ui_in[4]) measures the shortest
    gap between edges; engines 1-3 sniff the same pad (pin mode 2) and listen at three
    guesses (32, 48, 72 cycles per bit) at once. Only the 48 guess decodes every byte with
    no error, and the probe points at it too."""
    h = await setup(dut)
    uart = load("uart.pasm", 0)
    await h.write_rows(0, uart.rows)
    h.ui |= 1 << 4
    dut.ui_in.value = h.ui
    await h.write_regs(0x77, [12])
    for e, bit in ((1, 32), (2, 48), (3, 72)):
        await start_program(h, e, uart, 0, "MON", bit - FL, pmode=2)
    await ClockCycles(dut.clk, 60)
    data = [0x55, 0x13, 0xC8, 0x6A]                   # 4 bytes, as when the RX FIFOs were 4 deep
    await send_uart_pad(dut, h, 4, data, 47)
    await ClockCycles(dut.clk, 300)
    gap = sum(v << (8 * i) for i, v in enumerate(await h.read_regs(0xF9, 2)))
    assert 45 <= gap <= 49, gap
    clean = []
    for e in (1, 2, 3):
        st = await h.status(e)
        dut._log.info(f"guess engine {e}: {st['valid']} frames, {st['err_count']} errors")
        if st["err_count"] == 0 and st["valid"] == len(data):
            clean.append(e)
    assert clean == [2], clean
    assert await h.pop(2, len(data)) == data


@cocotb.test()
async def test_interposer_full_duplex_uart(dut):
    """Idea 3 both ways at once, on the real pins and with no hardware change: device X
    sends on pad ui_in[4] and listens on uio[5]; device Y sends on ui_in[5] and listens on
    uio[4]. X -> Y: engine 0 (pin mode 2, uart.pasm, lane 0) -> bridge bit 0 -> engine 1
    (own nibble, lane 0 = uio[4]). Y -> X: engine 2 (pin mode 2, uart_l1.pasm, lane 1 =
    ui_in[5]) -> bridge bit 2 -> engine 3 (own nibble, lane 1 = uio[5]). One shared image
    (uart at row 0, uart_l1 at row 8), one edit rule ('A' -> 'Z') for both directions."""
    h = await setup(dut)
    uart, uart1 = load("uart.pasm", 0), load("uart_l1.pasm", 8)
    await h.write_rows(0, uart.rows)
    await h.write_rows(8, uart1.rows)
    await h.write_regs(0x78, [0x41, 0xFF, 0x5A])
    await h.write_regs(0x7C, [0x85])
    h.ui |= (1 << 4) | (1 << 5)
    dut.ui_in.value = h.ui
    tx, ty = [], []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            v = int(dut.uio_in.value)
            ty.append((v >> 4) & 1)          # what Y hears
            tx.append((v >> 5) & 1)          # what X hears
    cocotb.start_soon(sample())
    bit = 30 + FL
    await start_program(h, 1, uart, 0, "A", 30, pmode=0)
    await start_program(h, 3, uart1, 8, "A", 30, pmode=0)
    await start_program(h, 0, uart, 0, "B", 30, pmode=2)
    await start_program(h, 2, uart1, 8, "B", 30, pmode=2)
    await ClockCycles(dut.clk, 60)
    dx = [0x41, 0x10, 0x7F, 0x41]
    dy = [0x00, 0x41, 0xC3, 0x5A]
    sx = cocotb.start_soon(send_uart_pad(dut, h, 4, dx, bit))
    await ClockCycles(dut.clk, 23)
    sy = cocotb.start_soon(send_uart_pad(dut, h, 5, dy, bit))
    await sx
    await sy
    await ClockCycles(dut.clk, 12 * bit + 200)
    for e in range(4):
        st = await h.status(e)
        assert st["err_count"] == 0, (e, st)
    fix = lambda d: [0x5A if b == 0x41 else b for b in d]   # noqa: E731
    assert decode_uart(ty, bit) == fix(dx), decode_uart(ty, bit)
    assert decode_uart(tx, bit) == fix(dy), decode_uart(tx, bit)
    assert await h.read_regs(0xFB, 1) == [3]          # edit count, both directions


async def spi_ctrl_pads(dut, h, data, half, cs=4, sck=5, mosi=6):
    """SPI mode 0 controller bit-banged on ui_in pads (an outside device X)."""
    def setb(bit, v):
        h.ui = (h.ui & ~(1 << bit)) | (int(v) << bit)
        dut.ui_in.value = h.ui
    for b in data:
        setb(cs, 0)
        await ClockCycles(dut.clk, half)
        for i in range(7, -1, -1):
            setb(mosi, (b >> i) & 1)
            await ClockCycles(dut.clk, half)
            setb(sck, 1)
            await ClockCycles(dut.clk, half)
            setb(sck, 0)
        await ClockCycles(dut.clk, half)
        setb(cs, 1)
        await ClockCycles(dut.clk, 3 * half)


def decode_spi0(trace):
    """MOSI bytes from samples of (cs, sck, mosi), SPI mode 0, one byte per CS frame."""
    out, cur, n, prev = [], 0, 0, (1, 0, 0)
    for cs, sck, mosi in trace:
        if prev[0] == 1 and cs == 0:
            cur, n = 0, 0
        if cs == 0 and prev[1] == 0 and sck == 1:
            cur, n = (cur << 1) | mosi, n + 1
        if prev[0] == 0 and cs == 1 and n == 8:
            out.append(cur)
        prev = (cs, sck, mosi)
    return out


@cocotb.test()
async def test_interposer_spi_one_way(dut):
    """Idea 3 for SPI, controller to target: controller X drives CS, SCK, MOSI on pads
    ui_in[4:6]. Engine 0 (MON, pin mode 2, spi_mosi.pasm) takes each MOSI byte, the bridge
    applies the edit rule (any 0x3? -> '#'), engine 1 (controller, spi_mode0.pasm, own
    nibble) sends the byte on to target Y on uio[4:7]. MISO can't go back in the same
    frame (SPI shifts both ways on the same clocks), so X gets no reply; engine 1 keeps
    Y's MISO bytes in its RX FIFO for the host."""
    h = await setup(dut)
    rx, sp = load("spi_mosi.pasm", 0), load("spi_mode0.pasm", 8)
    await h.write_rows(0, rx.rows)
    await h.write_rows(8, sp.rows)
    await h.write_regs(0x78, [0x30, 0xF0, 0x23])
    await h.write_regs(0x7C, [0x81])
    h.ui = (h.ui & ~0x70) | (1 << 4)                  # X idle: CS high, SCK low
    dut.ui_in.value = h.ui
    ty = []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            v = int(dut.uio_in.value)
            ty.append(((v >> 4) & 1, (v >> 5) & 1, (v >> 6) & 1))
    cocotb.start_soon(sample())
    await start_program(h, 1, sp, 8, "A", 9, pmode=0)
    await start_program(h, 0, rx, 0, "MON", 9, pmode=2)
    await ClockCycles(dut.clk, 40)
    data = [0x31, 0xA5, 0x3F, 0x00]
    await spi_ctrl_pads(dut, h, data, 20)
    await ClockCycles(dut.clk, 600)
    st0, st1 = await h.status(0), await h.status(1)
    assert st0["err_count"] == 0 and st1["err_count"] == 0, (st0, st1)
    assert st0["valid"] == 4, st0
    exp = [0x23 if (b & 0xF0) == 0x30 else b for b in data]
    assert decode_spi0(ty) == exp, decode_spi0(ty)
    assert await h.read_regs(0xFB, 1) == [2]
    assert await h.pop(1, 4) == [0xFF] * 4            # Y's MISO (pad idle high here)


@cocotb.test()
async def test_lane_offset_one_binary_full_duplex(dut):
    """Lane offset (register 14 bits 3:2): the same full-duplex interposer as above, but all
    four engines run the ONE uart.pasm image at row 0. Engines 2 and 3 use lane offset 1, so
    their lane 0 is pad 1 of the nibble: engine 2 hears Y on ui_in[5], engine 3 talks to X
    on uio[5]. No uart_l1.pasm copy is loaded. Pads 6 and 7 must stay idle."""
    h = await setup(dut)
    uart = load("uart.pasm", 0)
    await h.write_rows(0, uart.rows)
    await h.write_regs(0x78, [0x41, 0xFF, 0x5A])
    await h.write_regs(0x7C, [0x85])
    h.ui |= (1 << 4) | (1 << 5)
    dut.ui_in.value = h.ui
    tx, ty, idle = [], [], []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            v = int(dut.uio_in.value)
            ty.append((v >> 4) & 1)
            tx.append((v >> 5) & 1)
            idle.append((v >> 6) & 3)
    cocotb.start_soon(sample())
    bit = 30 + FL
    await start_program(h, 1, uart, 0, "A", 30, pmode=0)
    await start_program(h, 3, uart, 0, "A", 30, pmode=0, lsh=1)
    await start_program(h, 0, uart, 0, "B", 30, pmode=2)
    await start_program(h, 2, uart, 0, "B", 30, pmode=2, lsh=1)
    assert await h.read_regs(0x20 * 2 + 14, 1) == [0b0110]
    await ClockCycles(dut.clk, 60)
    dx = [0x41, 0x10, 0x7F, 0x41]
    dy = [0x00, 0x41, 0xC3, 0x5A]
    sx = cocotb.start_soon(send_uart_pad(dut, h, 4, dx, bit))
    await ClockCycles(dut.clk, 23)
    sy = cocotb.start_soon(send_uart_pad(dut, h, 5, dy, bit))
    await sx
    await sy
    await ClockCycles(dut.clk, 12 * bit + 200)
    for e in range(4):
        st = await h.status(e)
        assert st["err_count"] == 0, (e, st)
    fix = lambda d: [0x5A if b == 0x41 else b for b in d]   # noqa: E731
    assert decode_uart(ty, bit) == fix(dx), decode_uart(ty, bit)
    assert decode_uart(tx, bit) == fix(dy), decode_uart(tx, bit)
    assert all(v == 3 for v in idle), "pads uio[7:6] should stay idle"
    assert await h.read_regs(0xFB, 1) == [3]


@cocotb.test()
async def test_pad_collision_low_wins_readback(dut):
    """Two engines on one pad. Engines 0 and 2 both use uio[3:0] (pin mode 0) with lane
    offset 1, so both drive pad uio[1]; engine 1 listens there (pin mode 1, offset 1). They
    run arb.pasm (rows written with command 0x06, readback bit set) and send 0x5A and 0x59 at
    the same time (run mask 0x7E). Pad rule: low wins, never contention. The engine that let
    the pad go high but read back a 0 has lost: it releases and halts with no frame; the other
    finishes and the listener gets its byte. uio[0] is untouched (the offset moved the lane)."""
    h = await setup(dut)
    arb = load("arb.pasm", 0)
    assert any(w >> 40 for w in arb.rows)
    await h.write_rows(0, arb.rows)
    pads = []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            pads.append(int(dut.uio_in.value) & 3)
    cocotb.start_soon(sample())
    await config_program(h, 1, arb, 0, "B", 8, pmode=1, lsh=1)
    await config_program(h, 0, arb, 0, "A", 8, pmode=0, lsh=1)
    await config_program(h, 2, arb, 0, "A", 8, pmode=0, lsh=1)
    await h.push(0, [0x5A])
    await h.push(2, [0x59])
    await h.write_regs(0x7E, [0b0111])
    await ClockCycles(dut.clk, 20 * (8 + FL) + 200)
    s0, s1, s2 = await h.status(0), await h.status(1), await h.status(2)
    assert s0["err_count"] == 0 and s1["err_count"] == 0 and s2["err_count"] == 0, (s0, s1, s2)
    assert s0["halted"] and s0["valid"] == 0, s0            # 0x5A loses at the 7th bit sent
    assert s2["halted"] and s2["valid"] == 1, s2            # 0x59 won
    assert await h.pop(1, 1) == [0x59]
    assert all(p & 1 for p in pads), "uio[0] should never be pulled"
    assert any(not (p & 2) for p in pads)


# ---------------- the RP2350 driver (driver/protoemu.py) against the RTL ----------------
# The driver is plain blocking code, as on the board. It runs in a cocotb bridge thread;
# SimPins is its pin object, so every SCK/CS/MOSI change and MISO read it makes goes to the
# chip's real pins in simulation. Simulated clock: 100 MHz (1 us = 100 cycles).
SIM_HZ = 100_000_000


@resume
async def _set_ui(dut, v):
    dut.ui_in.value = v


@resume
async def _get_uo(dut):
    return str(dut.uo_out.value)


@resume
async def _cycles(dut, n):
    await ClockCycles(dut.clk, n)


class SimPins:
    def __init__(self, dut, h, half=HALF):
        self.dut, self.h, self.half = dut, h, half   # half: SCK half period in clocks

    def set(self, sck=None, cs=None, mosi=None):
        for bit, v in ((0, sck), (1, cs), (2, mosi)):
            if v is not None:
                self.h.ui = (self.h.ui & ~(1 << bit)) | (int(v) << bit)
        _set_ui(self.dut, self.h.ui)

    def miso(self):
        v = _get_uo(self.dut)[-1]                # uo_out as text, bit 0 last
        # MISO is X before the SPI block's first CS (its shift register has no reset);
        # a real pin reads 0 or 1 there. Such bytes are never used: every value the
        # driver returns is checked by the tests.
        return 1 if v == "1" else 0

    def wait(self):
        _cycles(self.dut, self.half)

    def sleep_us(self, us):
        _cycles(self.dut, max(1, int(us * SIM_HZ / 1_000_000)))


@cocotb.test()
async def test_driver_programs_export_and_relocation(dut):
    """driver/programs.py matches the assembler's output (re-run driver/export_programs.py
    after editing a .pasm), and the driver's relocation equals assembling at that row."""
    with open(os.path.join(ROOT, "driver", "programs.py")) as f:
        assert f.read() == export_programs.render(), "driver/programs.py is stale"
    for name, p in drv_programs.PROGRAMS.items():
        for base in (8, 100):
            if base + len(p["rows"]) > 256:
                continue
            want = load(name + ".pasm", base).rows
            assert drv.relocate(p["rows"], base) == want, (name, base)
    assert drv.period_for_baud(60_000_000, 115200) == 520   # round(60e6 / 115200) - FL = 521 - 1


@cocotb.test()
async def test_driver_uart_loopback_example(dut):
    """driver/examples/uart_demo.py loopback() unchanged: the driver checks the chip ID, loads
    uart from programs.py with command 0x01, configures engines 0/1/2 (A, B, MON, pin mode 3),
    starts them with the run mask and moves 8 bytes through the push/pop FIFOs."""
    h = await setup(dut)
    pins = SimPins(dut, h)

    def body():
        pe = drv.ProtoEmu(pins)
        return uart_demo.loopback(pe, SIM_HZ, pins.sleep_us, baud=2_500_000, data=b"protoemu")
    got, mon, st = await bridge(body)()
    assert bytes(got) == b"protoemu", bytes(got)
    assert bytes(mon) == b"protoemu", bytes(mon)
    assert all(s["err_count"] == 0 for s in st), st
    assert st[1]["valid"] == 8 and st[2]["valid"] == 8, st


@cocotb.test()
async def test_driver_uart_pins_and_readback(dut):
    """uart_pins(): engine 3 sends on uio[5] through the lane offset (decoded from the pad),
    engine 0 receives what the testbench sends on uio[0]. Then the driver loads arb.pasm,
    which uses readback, so write_rows must pick command 0x06, and runs the pad collision."""
    h = await setup(dut)
    pins = SimPins(dut, h)
    bit = 40
    trace = []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            trace.append((int(dut.uio_in.value) >> 5) & 1)

    async def device_tx():                 # outside device: answers once TX starts
        while not trace or trace[-1] == 1:
            await RisingEdge(dut.clk)
        for b in b"OK!":
            for v in [0] + [(b >> i) & 1 for i in range(8)] + [1, 1]:
                dut.uio_ext_low.value = 0 if v else 1
                await ClockCycles(dut.clk, bit)
        dut.uio_ext_low.value = 0
    cocotb.start_soon(sample())
    cocotb.start_soon(device_tx())

    def body():
        pe = drv.ProtoEmu(pins)
        got, s0, s3 = uart_demo.uart_pins(pe, SIM_HZ, pins.sleep_us, baud=2_500_000,
                                          send=b"\x55\xa3hi", rx_wait_us=60)
        pe.stop_all()
        n = pe.write_rows(0, drv.relocate(drv_programs.PROGRAMS["arb"]["rows"], 0))
        arb = drv_programs.PROGRAMS["arb"]
        pe.setup_engine(1, arb, 0, "B", 8, pin_mode=drv.PIN_SHARED, lane_offset=1, run=False)
        pe.setup_engine(0, arb, 0, "A", 8, pin_mode=drv.PIN_OWN, lane_offset=1, run=False)
        pe.setup_engine(2, arb, 0, "A", 8, pin_mode=drv.PIN_OWN, lane_offset=1, run=False)
        pe.push(0, [0x5A])
        pe.push(2, [0x59])
        pe.start(0b0111)
        pins.sleep_us(5)
        st = [pe.status(e) for e in range(3)]
        return got, s0, s3, n, st, pe.read_all(1)
    got, s0, s3, n, st, won = await bridge(body)()
    assert decode_uart(trace, bit)[:4] == [0x55, 0xA3, 0x68, 0x69], decode_uart(trace, bit)
    assert bytes(got) == b"OK!", bytes(got)
    assert s0["err_count"] == 0 and s3["err_count"] == 0, (s0, s3)
    assert n == 6
    assert all(s["err_count"] == 0 for s in st), st
    assert st[0]["halted"] and st[0]["valid"] == 0 and st[2]["valid"] == 1, st
    assert won == [0x59], won


# ---------------- on-board assembler (driver/pasm_mp.py) ----------------
def _random_source(rng):
    """A random program in the assembly language, valid or not, to compare both assemblers."""
    lanes = ["scl", "sda", "x", "y"]
    out = [".lanes " + " ".join(lanes), ".opendrain " + rng.choice(lanes),
           ".bitorder " + rng.choice(["lsb", "msb"]), ".period P0 %d" % rng.randint(4, 999)]
    labels = ["l%d" % i for i in range(6)]
    n = rng.randint(1, 12)
    for i in range(n):
        items = []
        for ln in rng.sample(lanes, rng.randint(0, 4)):
            items.append(ln + "=" + rng.choice(["0@A", "1@B", "D@A", "D@B", "-", "1@A"]))
        for f in ("shift", "soft", "frame", "nowdt", "rb"):
            if rng.random() < 0.2:
                items.append(f)
        if rng.random() < 0.3:
            items.append("sync=%s:%s" % (rng.choice(lanes), rng.choice(["rise", "fall", "any"])))
        if rng.random() < 0.2:
            items.append("by=" + rng.choice("AB"))
        if rng.random() < 0.4:
            items.append("t=" + rng.choice(["P0", "P1", "P2", "1"]))
        if rng.random() < 0.3:
            items.append("obs=" + rng.choice(["edge", "full", "half", "track"]))
        if rng.random() < 0.3:
            items.append(rng.choice(["ld.A", "ld.B", "st.A", "st.B"]))
        r = rng.random()
        if r < 0.15:
            items.append("jnz c%d, %s" % (rng.randint(0, 1), rng.choice(labels[:n])))
        elif r < 0.3:
            items.append("ldc c%d,%s" % (rng.randint(0, 1), rng.choice(["8", "0x1f", "255", "3"])))
        elif r < 0.4:
            items.append(rng.choice(["jmp", "jf", "jnf"]) + " " + rng.choice(labels[:n] + ["0", "0x10"]))
        elif r < 0.45:
            items.append(rng.choice(["halt", "parodd", "pareven"]))
        if rng.random() < 0.03:
            items.append(rng.choice(["bogus", "t=P9", "zz=1@A", "halt"]))   # invalid on purpose
        rng.shuffle(items)
        lab = (labels[i] + ": ") if i < len(labels) else ""
        out.append(lab + " ".join(items) + ("  ; c" if rng.random() < 0.3 else ""))
    out.append(".errvec " + labels[0])
    return "\n".join(out) + "\n"


@cocotb.test()
async def test_onboard_assembler_matches_pasm(dut):
    """driver/pasm_mp.py (runs on the RP2350) gives exactly what asm/pasm.py gives: for every
    program in asm/programs at rows 0, 8 and 100 (rows, open-drain mask, bit order, error
    rows, lanes, periods), and for 2,000 random programs, where both must agree on the rows
    or both refuse the source."""
    import random
    names = sorted(f for f in os.listdir(PROG) if f.endswith(".pasm"))
    assert len(names) >= 18
    for name in names:
        with open(os.path.join(PROG, name)) as f:
            text = f.read()
        assert pasm_mp.assemble(text) == export_programs.program_dict(pasm.assemble(text)), name
        for base in (8, 100):
            try:
                want = pasm.assemble(text, base).rows
            except pasm.AsmError:
                continue
            assert pasm_mp.assemble(text, base)["rows"] == want, (name, base)
    rng = random.Random(1219)
    both_ok = both_err = 0
    for _ in range(2000):
        src = _random_source(rng)
        try:
            want = pasm.assemble(src).rows
        except Exception:
            want = None
        try:
            got = pasm_mp.assemble(src)["rows"]
        except pasm_mp.AsmError:
            got = None
        assert got == want, src
        if want is None:
            both_err += 1
        else:
            both_ok += 1
    assert both_ok > 500 and both_err > 500, (both_ok, both_err)
    dut._log.info("on-board assembler: %d programs identical, random: %d same rows, %d both refused",
                  len(names), both_ok, both_err)


@cocotb.test()
async def test_onboard_assembler_loads_and_runs(dut):
    """The board flow with no PC step: .pasm text -> pasm_mp.assemble -> driver load() at row 40
    -> UART round trip between engines 0 and 1 on the internal bus."""
    h = await setup(dut)
    pins = SimPins(dut, h)
    with open(os.path.join(PROG, "uart.pasm")) as f:
        text = f.read()

    def body():
        pe = drv.ProtoEmu(pins)
        prog = pasm_mp.assemble(text)
        pe.load(prog, 40)
        pe.setup_engine(1, prog, 40, "B", 35, pin_mode=drv.PIN_LOOPBACK, run=False)
        pe.setup_engine(0, prog, 40, "A", 35, pin_mode=drv.PIN_LOOPBACK, run=False)
        pe.start(0b0011)
        pe.push(0, [0x3C, 0x00, 0xFF])
        pins.sleep_us(15)
        return pe.read_all(1), pe.status(1)
    got, st = await bridge(body)()
    assert got == [0x3C, 0x00, 0xFF], got
    assert st["err_count"] == 0 and st["valid"] == 3, st


@cocotb.test()
async def test_fifo_16_deep_with_levels(dut):
    """16-byte FIFOs: register 0xFC reads 16; 16 bytes fit in a stopped engine's TX FIFO
    (TX level 16, tx_full), a 17th is refused; the bytes cross engine 0 -> 1 on the internal
    bus and all 16 wait in engine 1's RX FIFO (RX level 16, no overflow), and the driver's
    read_all() takes them in one pop."""
    h = await setup(dut)
    pins = SimPins(dut, h)
    data = [(i * 37 + 5) & 0xFF for i in range(16)]

    def body():
        pe = drv.ProtoEmu(pins)
        depth = pe.fifo_depth
        uart = drv_programs.PROGRAMS["uart"]
        pe.load(uart, 0)
        p0 = drv.period_for_baud(SIM_HZ, 2_500_000)
        pe.setup_engine(1, uart, 0, "B", p0, pin_mode=drv.PIN_LOOPBACK, run=False)
        pe.setup_engine(0, uart, 0, "A", p0, pin_mode=drv.PIN_LOOPBACK, run=False)
        pe.push(0, data + [0xEE])                     # one more than fits
        before = pe.status(0)
        pe.start(0b0011)
        pins.sleep_us(16 * 12 * 0.4 + 10)
        after = pe.status(1)
        level = pe.rx_level(1)
        n_xfers = [0]
        real = pe.xfer

        def counting(d):
            n_xfers[0] += 1
            return real(d)
        pe.xfer = counting
        got = pe.read_all(1)
        return depth, before, after, level, got, n_xfers[0]
    depth, before, after, level, got, n = await bridge(body)()
    assert depth == 16
    assert before["tx_level"] == 16 and before["tx_full"], before
    assert after["err_count"] == 0 and after["valid"] == 16 and after["rx_level"] == 16, after
    assert level == 16
    assert got == data, got
    assert n == 3, n                                  # level, pop 16, level = 0


# ---------------- identify an unknown signal through the host pins (driver/identify.py) -------
# A device the chip is told nothing about drives ui_in[4..7] (the sniff pads) in a loop; the
# driver's identify() runs on the host pins only: edge probe survey, then guesses on all four
# engines as passive listeners, then it reads the on-chip counters and picks.
def _set_pad(dut, h, bit, v):
    h.ui = (h.ui & ~(1 << bit)) | (int(v) << bit)
    dut.ui_in.value = h.ui


async def _dev_uart(dut, h, stop, sent, bit=60):
    rng = __import__("random").Random(11)
    while not stop[0]:
        b = rng.randrange(256)
        sent.append(b)
        for v in [0] + [(b >> i) & 1 for i in range(8)] + [1, 1]:
            _set_pad(dut, h, 4, v)
            await ClockCycles(dut.clk, bit)
        await ClockCycles(dut.clk, rng.randrange(3) * bit)


def _dev_spi(mode, half=20):
    """SPI controller in mode 0-3: CS ui_in[4], SCK ui_in[5], MOSI ui_in[6]; 1 byte per CS
    frame, MSB first. CPHA 0: MOSI changes on the trailing edge (and before the first
    leading one); CPHA 1: MOSI changes on the leading edge. SCK idles at CPOL."""
    cpol, cpha = mode >> 1, mode & 1

    async def dev(dut, h, stop, sent):
        rng = __import__("random").Random(12 + mode)
        _set_pad(dut, h, 4, 1)
        _set_pad(dut, h, 5, cpol)
        while not stop[0]:
            b = rng.randrange(256)
            sent.append(b)
            _set_pad(dut, h, 4, 0)
            await ClockCycles(dut.clk, half)
            for i in range(7, -1, -1):
                if not cpha:
                    _set_pad(dut, h, 6, (b >> i) & 1)
                    await ClockCycles(dut.clk, half)
                _set_pad(dut, h, 5, 1 - cpol)               # leading edge
                if cpha:
                    _set_pad(dut, h, 6, (b >> i) & 1)
                await ClockCycles(dut.clk, half)
                _set_pad(dut, h, 5, cpol)                   # trailing edge
                if cpha:
                    await ClockCycles(dut.clk, half)
            await ClockCycles(dut.clk, half)
            _set_pad(dut, h, 4, 1)
            await ClockCycles(dut.clk, 6 * half)
    return dev


async def _dev_i2c(dut, h, stop, sent, q=20):
    """I2C bus as seen on the wires (controller + target): SCL ui_in[4], SDA ui_in[5].
    Writes of 1-4 data bytes and register reads (address+W, register, repeated START,
    address+R, 1-3 bytes from the target, NACK on the last) in random order. q = quarter
    SCL period. Every byte on the wire, address bytes included, goes to `sent`."""
    rng = __import__("random").Random(13)

    async def byte(b, ack):
        sent.append(b)
        for v in [(b >> i) & 1 for i in range(7, -1, -1)] + [ack]:
            await ClockCycles(dut.clk, q)
            _set_pad(dut, h, 5, v)
            await ClockCycles(dut.clk, q)
            _set_pad(dut, h, 4, 1)
            await ClockCycles(dut.clk, 2 * q)
            _set_pad(dut, h, 4, 0)

    async def start(repeated):
        if repeated:                                     # SDA up while SCL low, then SCL up
            await ClockCycles(dut.clk, q)
            _set_pad(dut, h, 5, 1)
            await ClockCycles(dut.clk, q)
            _set_pad(dut, h, 4, 1)
            await ClockCycles(dut.clk, 2 * q)
        _set_pad(dut, h, 5, 0)                           # START: SDA falls, SCL high
        await ClockCycles(dut.clk, 2 * q)
        _set_pad(dut, h, 4, 0)

    _set_pad(dut, h, 4, 1)
    _set_pad(dut, h, 5, 1)
    while not stop[0]:
        addr = rng.randrange(128)
        await start(False)
        await byte(addr << 1, 0)
        if rng.randrange(2):                             # write, 1-4 data bytes
            for _ in range(1 + rng.randrange(4)):
                await byte(rng.randrange(256), 0)
        else:                                            # register read
            await byte(rng.randrange(256), 0)
            await start(True)
            await byte((addr << 1) | 1, 0)
            n = 1 + rng.randrange(3)
            for i in range(n):
                await byte(rng.randrange(256), 1 if i == n - 1 else 0)
        await ClockCycles(dut.clk, q)
        _set_pad(dut, h, 5, 0)                          # STOP: SDA rises with SCL high
        await ClockCycles(dut.clk, q)
        _set_pad(dut, h, 4, 1)
        await ClockCycles(dut.clk, 2 * q)
        _set_pad(dut, h, 5, 1)
        await ClockCycles(dut.clk, 8 * q)


async def _identify_with(dut, dev, h=None):
    if h is None:
        h = await setup(dut)
    pins = SimPins(dut, h, half=4)            # SCK = clk/8, the fastest the driver allows
    stop, sent = [False], []
    cocotb.start_soon(dev(dut, h, stop, sent))

    def body():
        pe = drv.ProtoEmu(pins)
        pe.check_id()
        rep = identify_demo.run(pe, SIM_HZ, pins.sleep_us, survey_us=20)   # the board example
        return rep, identify.format_report(rep)
    rep, text = await bridge(body)()
    stop[0] = True
    await ClockCycles(dut.clk, 2000)          # let the device finish its frame
    for line in text.split("\n"):
        dut._log.info(line)
    w = rep["winner"]
    if w and w["bytes"]:                      # the captured bytes are bytes the device sent
        n = len(w["bytes"])
        assert any(sent[i:i + n] == w["bytes"] for i in range(len(sent))), (w["bytes"], sent)
    return rep


@cocotb.test()
async def test_identify_uart_through_host_pins(dut):
    """identify() on a UART at 60 clocks per bit (1.67 Mbaud at the 100 MHz sim clock) on
    ui_in[4]: the probe measures the bit time, the 8N1 listener is the only clean guess
    (8E1 sees parity errors), and the report names UART 8N1 on ui_in[4]."""
    rep = await _identify_with(dut, _dev_uart)
    w = rep["winner"]
    assert rep["active"] == [0], rep["active"]
    assert w and w["protocol"] == "UART" and w["framing"] == "8N1", w
    assert w["lines"] == {"line": "ui_in[4]"}, w
    assert abs(w["rate"]["measured"] - SIM_HZ // 60) <= SIM_HZ // 60 // 20, w["rate"]
    assert rep["confidence"] == "high", rep["confidence"]


@cocotb.test()
async def test_identify_spi_through_host_pins(dut):
    """identify() on SPI in each of the four modes (CS ui_in[4], SCK ui_in[5], MOSI
    ui_in[6], SCK 2.5 MHz at the sim clock), one after the other on one chip: SPI wins over
    a UART guess on the CS line, because it explains every active line; CPOL comes from the
    error counts, CPHA from comparing the bytes of the two phase listeners; the captured
    bytes are ones the device sent."""
    h = await setup(dut)
    for mode in range(4):
        rep = await _identify_with(dut, _dev_spi(mode), h)
        w = rep["winner"]
        assert w and w["protocol"] == "SPI", (mode, w, rep["results"])
        assert w["framing"].startswith("mode %d " % mode), (mode, w["framing"])
        assert w["lines"] == {"cs": "ui_in[4]", "sck": "ui_in[5]", "mosi": "ui_in[6]"}, w
        assert w["errors"] == 0 and w["frames"] >= 8, w
        assert abs(w["rate"]["value"] - SIM_HZ // 40) <= SIM_HZ // 40 // 20, w["rate"]
        assert rep["confidence"] in ("high", "medium"), rep["confidence"]


@cocotb.test()
async def test_identify_i2c_through_host_pins(dut):
    """identify() on an I2C bus (SCL ui_in[4], SDA ui_in[5]) carrying writes of 1-4 bytes
    and register reads (repeated START, NACK on the last byte) in random order: the I2C
    sniffer is clean, every SPI guess on the same lines is not, and the bytes it captured,
    address bytes included, are the ones on the wire."""
    rep = await _identify_with(dut, _dev_i2c)
    w = rep["winner"]
    assert w and w["protocol"] == "I2C", (w, rep["results"])
    assert w["lines"] == {"scl": "ui_in[4]", "sda": "ui_in[5]"}, w
    assert w["errors"] == 0 and w["frames"] >= 8, w
    assert rep["confidence"] in ("high", "medium"), rep["confidence"]


@cocotb.test()
async def test_identify_decide(dut):
    """The host half of "never confidently wrong" (the chip half is formal P14): for a true
    protocol on its lines, identify's rounds (with their early stop) and decide() are run on
    made-up listener results. Whenever the true guess is clean (P14: it never errs) and saw
    a frame, a confident answer (high or medium) names the true guess or its SPI clock-phase
    twin, which _phase then settles from bytes. Every UART case and 30,000 random
    others; plus _phase_rel on every byte pair: one byte not 00 or ff never fits both
    phases at one alignment."""
    rng = __import__("random").Random(14)
    gaps = {k: 100 for k in range(4)}
    truths = []
    for k in range(4):
        truths += [(("uart", k), [k]), (("uart_8e1", k), [k])]
        for m in range(4):
            truths += [(("spi%d" % m, k), [k, (k + 1) & 3, (k + 2) & 3]),
                       (("spi%d" % m, k), [k, (k + 1) & 3])]          # MOSI never moves
        truths.append((("i2c", k), [k, (k + 1) & 3]))
    outcomes = [(1, 0), (0, 1), (0, 8), (0, 30)]                     # (errors, frames)
    checked = confident = 0

    def run(truth, act, outcome_of):
        todo = identify._guesses(sorted(act), gaps)
        assert truth in todo, (truth, act)
        results = []
        for i in range(0, len(todo), drv.NENG):
            for g in todo[i:i + drv.NENG]:
                e, f, rs = outcome_of(g)
                results.append({"kind": g[0], "offset": g[1], "errors": e, "frames": f,
                                "restarts": rs})
            if identify._can_stop(results, todo[i + drv.NENG:], sorted(act), 8):
                break
        return identify.decide(results, sorted(act), 8)

    def check(truth, act, outcome_of):
        nonlocal checked, confident
        w, conf, tied = run(truth, act, outcome_of)
        checked += 1
        if conf in ("high", "medium"):
            confident += 1
            ok = (w["kind"], w["offset"]) == truth or (
                w["offset"] == truth[1] and identify._PHASE_TWIN.get(truth[0]) == w["kind"])
            assert ok, (truth, act, w, conf, tied)

    for truth, act in truths:
        todo = identify._guesses(sorted(act), gaps)
        others = [g for g in todo if g != truth]
        if len(others) <= 3:                                         # UART: every case
            for tf in (1, 8, 30):
                for combo in __import__("itertools").product(outcomes, repeat=len(others)):
                    table = dict(zip(others, combo))
                    check(truth, act, lambda g: (0, tf, 0) if g == truth else table[g] + (0,))
        for _ in range(30000 // len(truths)):
            tf, tr = rng.choice((1, 8, 30)), rng.randrange(2)
            table = {g: rng.choice(outcomes) + (rng.randrange(2),) for g in others}
            check(truth, act, lambda g: (0, tf, tr) if g == truth else table[g])
    dut._log.info("decide: %d cases, %d confident, all name the true guess" % (checked, confident))
    assert confident > 1000                                          # the check isn't vacuous

    for a in range(256):                                             # one-byte windows x 4
        for b in range(256):
            e, s_ = identify._phase_rel([a] * 4, [b] * 4)
            if a not in (0, 0xFF):
                assert not (e and s_), (a, b)
    # the two phases' byte relations, on bytes from a CPHA 0 and a CPHA 1 bus
    data = [rng.randrange(1, 255) for _ in range(12)]
    cpha0 = [((d << 1) | rng.randrange(2)) & 0xFF for d in data]     # trailing sampler: next bit
    assert identify._phase_rel(data, data) == (True, False)
    assert identify._phase_rel(data, cpha0)[1]
    assert identify._phase_rel(data[2:], data) == (True, False)      # read at other times
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())         # (no chip needed here)
    await ClockCycles(dut.clk, 1)


# ---------------- random programs against a reference model written from ISA.md ----------------
import isa_ref  # noqa: E402  (test/isa_ref.py: a checker only, not part of the chip)

N_RANDOM = int(os.environ.get("RANDOM_PROGRAMS", "10"))


def _random_program(rng):
    """Rows built by the bit table of ISA.md section 3 (not by the assembler), for role A as
    timing owner. Fields the owner must ignore (sync, observer mode, soft, nowdt) are random
    too, so the test also checks that they are ignored."""
    n = rng.randrange(4, 17)
    rows = []
    for k in range(n):
        lanes = 0
        for i in range(4):
            op = rng.choice([0, 0, 0, 1, 1, 2, 2, 3, 3, 3])
            own = 1 if rng.random() < 0.15 and op != 3 else 0   # B owns constants only
            lanes |= (op | own << 2) << (3 * i)
        ld = rng.random() < 0.15
        shift = 0 if ld else int(rng.random() < 0.4)
        ctl = rng.choice([0] * 9 + [1] * 2 + [2, 3, 2, 3] + [4, 5, 4, 5] + [6, 7] + [9, 10]
                         + [8] * (1 if rng.random() < 0.3 else 0))
        if k == n - 1:
            ctl = 1                                  # stay inside the program
        tgt = rng.randrange(1, 11) if ctl in (4, 5) else rng.randrange(n)
        w = (lanes | shift << 12 | rng.randrange(4) << 13 | rng.randrange(4) << 15
             | rng.randrange(4) << 18 | rng.randrange(4) << 20 | (1 if ld else 0) << 22
             | rng.randrange(2) << 25 | int(rng.random() < 0.2) << 26 | ctl << 27
             | tgt << 31 | rng.randrange(2) << 39)
        rows.append(w)
    cfg = dict(p=(rng.randrange(1, 11), rng.randrange(1, 11), rng.randrange(1, 11)),
               od=rng.randrange(16), inv=rng.randrange(16), nrzi=rng.randrange(16),
               lsb_first=rng.randrange(2))
    tx = [rng.randrange(256) for _ in range(16)]
    return rows, cfg, tx


@cocotb.test()
async def test_random_programs_match_isa_reference(dut):
    """Random programs on engine 0 (role A, loopback bus, so uo_out[7:4] shows its lanes and
    uo_out[3] the halt flag) against test/isa_ref.py, a model written from ISA.md alone:
    every program must give the model's pins, halt flag and error flag (uo_out[1]) on every
    cycle, at one fixed start offset for all programs; when the program has halted or
    stalled by the end, its frame and error counts must match too. RANDOM_PROGRAMS=n sets how
    many (10 by default, so the gate-level run stays short)."""
    h = await setup(dut)
    rng = __import__("random").Random(2026)
    cycles = 1200
    offsets = None
    frozen = 0
    for prog in range(N_RANDOM):
        rows, cfg, tx = _random_program(rng)
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)
        await h.write_rows(0, rows)
        p0, p1, p2 = cfg["p"]
        regs = [0, p0, 0, p1, 0, p2, 0, (cfg["inv"] << 4) | cfg["od"], cfg["lsb_first"],
                0, 0, 0, 0, 0, 3, cfg["nrzi"]]
        await h.write_regs(0, regs)
        await h.push(0, tx)
        got = []

        async def sample():
            for _ in range(cycles + 600):
                await RisingEdge(dut.clk)
                v = str(dut.uo_out.value)               # bit 7 first: lanes 3-0, halt, -, err
                got.append(tuple(int(c) if c in "01" else 9 for c in v[0:5] + v[6]))
        task = cocotb.start_soon(sample())
        await h.run(0)
        await task
        model = isa_ref.Engine(rows, tx=tx, **cfg)
        trace = model.run(cycles)
        want = [tuple(reversed(t)) + (int(hl), int(er))
                for t, hl, er in zip(trace, model.halt_trace, model.err_trace)]
        ok = set(o for o in range(600) if got[o:o + cycles] == want)
        if not ok:
            first = min(range(600), key=lambda o: sum(a != b for a, b in zip(got[o:o + cycles], want)))
            bad = [i for i, (a, b) in enumerate(zip(got[first:first + cycles], want)) if a != b][:5]
            raise AssertionError("program %d: no start offset matches the model; best offset %d, "
                                 "first differing cycles %s\\nrows %s\\ncfg %s\\nchip %s\\nmodel %s"
                                 % (prog, first, bad, [hex(r) for r in rows], cfg,
                                    [got[first + i] for i in bad], [want[i] for i in bad]))
        offsets = ok if offsets is None else offsets & ok
        assert offsets, "program %d matches, but at a start offset no other program used" % prog
        if model.halted or model.stalled:            # counters frozen: compare them too
            st = await h.status(0)
            assert st["valid"] == model.valid, (prog, st, model.valid)
            assert st["err_count"] == model.errors, (prog, st, model.errors)
            frozen += 1
    dut._log.info("%d random programs match the ISA.md model (pins, halt and error flags on "
                  "every cycle; frame and error counts on the %d that halted or stalled), start "
                  "offset %s cycles" % (N_RANDOM, frozen, sorted(offsets)[:3]))


# ---------------- fast host paths: PIOPins and SPIPins (driver/protoemu.py) ----------------
class _MockRP2:
    """Stand-in for MicroPython's rp2 module: asm_pio keeps the decorator arguments, and the
    StateMachine replays every word as SPI mode 0 bits on the simulated host pins, the way
    the PIO program does it (MOSI set while SCK is low, MISO sampled as SCK rises, 4 state
    machine cycles per SCK period), so PIOPins' framing, shifts and CS handling meet the
    real host port of the RTL."""

    class PIO:
        SHIFT_LEFT, SHIFT_RIGHT, OUT_LOW, OUT_HIGH, IN_LOW = 0, 1, 0, 1, 0

    def __init__(self, pins):
        self.pins = pins
        self.machines = []

    def asm_pio(self, **kw):
        assert kw["out_shiftdir"] == self.PIO.SHIFT_LEFT and kw["pull_thresh"] == 8
        assert kw["in_shiftdir"] == self.PIO.SHIFT_LEFT and kw["push_thresh"] == 8
        assert kw["autopull"] and kw["autopush"]
        return lambda f: ("pio program", f.__name__)

    def StateMachine(self, sm_id, prog, freq, sideset_base, out_base, in_base):
        rp2 = self

        class SM:
            def __init__(self):
                self.tx, self.rx, self.freq = [], [], freq
                rp2.machines.append(self)

            def active(self, on):
                self.on = on

            def put(self, w):
                assert len(self.tx) < 4, "PIO TX FIFO overrun"
                self.tx.append(w)

            def get(self):
                while not self.rx:
                    w = self.tx.pop(0)
                    b, r = (w >> 24) & 0xFF, 0
                    for i in range(7, -1, -1):          # one SCK period = 4 SM cycles
                        rp2.pins.set(mosi=(b >> i) & 1, sck=0)
                        rp2.pins.wait()
                        rp2.pins.set(sck=1)
                        r = (r << 1) | rp2.pins.miso()
                        rp2.pins.wait()
                    rp2.pins.set(sck=0)
                    self.rx.append(r)
                return self.rx.pop(0)
        return SM()


class _SimPinObj:
    """A machine.Pin stand-in for one host input (here: CS). A MicroPython call takes
    microseconds, so CS never moves within a host clock of an SCK edge on the board; the
    wait gives the simulated pin the same margin."""

    def __init__(self, pins, name):
        self.pins, self.name = pins, name

    def value(self, v):
        self.pins.wait()
        self.pins.set(**{self.name: v})
        self.pins.wait()


class _SimSPI:
    """machine.SPI stand-in: write_readinto as mode 0 bytes on the simulated pins."""

    def __init__(self, pins):
        self.pins = pins

    def write_readinto(self, tx, rx):
        for k, b in enumerate(tx):
            r = 0
            for i in range(7, -1, -1):
                self.pins.set(mosi=(b >> i) & 1, sck=0)
                self.pins.wait()
                self.pins.set(sck=1)
                r = (r << 1) | self.pins.miso()
                self.pins.wait()
            self.pins.set(sck=0)
            rx[k] = r


@cocotb.test()
async def test_driver_fast_host_paths(dut):
    """PIOPins and SPIPins run the unchanged driver and the UART loopback example at SCK =
    clk/8 (the host port's limit), each against the RTL: chip ID, program load, FIFO bursts.
    The rp2 module and machine.SPI are stand-ins that turn each word into the same SPI bits
    the hardware would send (not run on a board yet)."""
    h = await setup(dut)
    sim = SimPins(dut, h, half=4)
    rp2 = _MockRP2(sim)

    def body():
        out = []
        pio = drv.PIOPins(None, None, None, _SimPinObj(sim, "cs"), SIM_HZ, rp2mod=rp2)
        pe = drv.ProtoEmu(pio)
        pe.check_id()
        out.append(uart_demo.loopback(pe, SIM_HZ, sim.sleep_us, baud=2_500_000, data=b"PIO path, 20 bytes!"))
        spi = drv.SPIPins(_SimSPI(sim), _SimPinObj(sim, "cs"))
        pe = drv.ProtoEmu(spi)
        pe.check_id()
        out.append(uart_demo.loopback(pe, SIM_HZ, sim.sleep_us, baud=2_500_000, data=b"SPI path"))
        return out, rp2.machines[0].freq
    (pio_res, spi_res), freq = await bridge(body)()
    assert freq == 4 * SIM_HZ // 8, freq                 # SCK = clk/8
    for (got, mon, st), want in ((pio_res, b"PIO path, 20 bytes!"), (spi_res, b"SPI path")):
        assert bytes(got) == want, bytes(got)
        assert bytes(mon) == want, bytes(mon)
        assert all(s["err_count"] == 0 for s in st), st


# ---------------- USB low speed: bit stuffing and CRC16 in the engine (usb_ls.pasm) ----------------
def _usb_crc16(data):
    """CRC-16/USB, the usual byte-wise reflected form (not the engine's LFSR form): the 16
    bits in transmission order."""
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    c = ~c & 0xFFFF
    return [(c >> i) & 1 for i in range(16)]


def _usb_ls_line(pid, data, crc_bits=None, stuff=True):
    """Reference low-speed packet as line states per bit time: 'J', 'K', 'SE0'. SYNC, PID,
    data and CRC16 LSB first, a 0 stuffed after six 1s, NRZI (0 = change), EOP."""
    bits = [(b >> i) & 1 for b in [0x80, pid] + list(data) for i in range(8)]
    bits += _usb_crc16(data) if crc_bits is None else crc_bits
    out, ones = [], 0
    for b in bits:
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 6 and stuff:
            out.append(0)
            ones = 0
    lvl, line = 1, []
    for b in out:
        if b == 0:
            lvl ^= 1
        line.append("J" if lvl else "K")
    return line + ["SE0", "SE0", "J"]


USB_P0 = 10                      # sim: a bit is P0 + FL = 15 clocks


async def _usb_engine(h, eng, role, pmode, p0=USB_P0, lsh=0, prog_name="usb_ls.pasm", r15=0x33):
    prog = load(prog_name, 0)
    ev = prog.role_errvec.get(role, prog.errvec)
    # reg 7 = {inv, od}: dm (lane 1) inverted; reg 15 = NRZI lanes 0, 1 + stuffing + CRC16
    regs = [ROLE[role], p0 & 0xFF, p0 >> 8, 1, 0, 1, 0, 0x20, int(prog.lsb_first), ev, 0, 0, 0,
            0, pmode | (lsh << 2), r15]
    await h.write_regs(0x20 * eng, regs)


@cocotb.test()
async def test_usb_ls_stuffing_and_crc_on_chip(dut):
    """usb_ls.pasm with the engine's USB helpers: engine 0 sends DATA0 with two bytes, engine
    1 receives and engine 2 checks, on the loopback bus. Bytes 0xFF 0x7F force stuffed bits
    in the data and in the CRC16. The line, sampled once per bit, must equal an independent
    reference encoder (stuffing, CRC-16/USB, NRZI, EOP) bit for bit, and the receiver and
    the checker must store PID and data with no error (CRC checked on chip)."""
    h = await setup(dut)
    prog = load("usb_ls.pasm", 0)
    await h.write_rows(0, prog.rows)
    for e, role in ((0, "A"), (1, "B"), (2, "MON")):
        await _usb_engine(h, e, role, 3)
    pid, data = 0xC3, [0xFF, 0x7F]
    await h.push(0, [0x80, pid] + data)
    trace = []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            v = str(dut.uo_out.value)           # bit 7 first: uo_out[5] = dm pin, [4] = dp pin
            trace.append((v[3], v[2]))
    task = cocotb.start_soon(sample())
    await h.write_regs(0x7E, [0b0111])
    await ClockCycles(dut.clk, 1500)
    task.cancel()
    # decode the line: from the first K, one sample per bit time, in the middle of the bit
    bit = USB_P0 + FL
    start = next(i for i, (dp, dm) in enumerate(trace) if dp == "0" and dm == "1")
    states = []
    for k in range(len(_usb_ls_line(pid, data))):
        dp, dm = trace[start + k * bit + bit // 2]
        states.append({"10": "J", "01": "K", "00": "SE0"}.get(dp + dm, dp + dm))
    want = _usb_ls_line(pid, data)
    if states != want:
        k = next(i for i, (a, b) in enumerate(zip(states, want)) if a != b)
        raise AssertionError("line differs from bit %d: chip %s / reference %s"
                             % (k, " ".join(states[k - 4:k + 8]), " ".join(want[k - 4:k + 8])))
    assert want.count("K") + want.count("J") > 8 * 4 + 16 + 3, "test data must cause stuffing"
    for e in (1, 2):
        st = await h.status(e)
        assert st["err_count"] == 0 and st["valid"] == 1, (e, st)
        assert await h.pop(e, 3) == [pid] + data, e


async def _usb_send_pads(dut, h, line, bit):
    """Drive a line-state list on ui_in[4] (dp) and ui_in[5] (dm)."""
    for s in line:
        dp, dm = {"J": (1, 0), "K": (0, 1), "SE0": (0, 0)}[s]
        h.ui = (h.ui & ~0x30) | (dp << 4) | (dm << 5)
        dut.ui_in.value = h.ui
        await ClockCycles(dut.clk, bit)


@cocotb.test()
async def test_usb_ls_receiver_checks_crc_and_stuffing(dut):
    """A receiver engine (role B, sniff pads ui_in[4] dp / ui_in[5] dm) against packets from
    the reference encoder, at a bit time 3% off its own: a good packet is stored with no
    error; one with a flipped CRC bit is caught by crcchk at EOP; one with a missing stuffed
    bit (seven 1s on the wire) is caught in the stuff slot. The first error's lane tells the
    two apart: 7 for the CRC check, the dp/dm lane for a stuff slot that saw no transition.
    After the stuffing error the engine restarts at its error vector and resyncs on the rest
    of the broken packet, so more errors may follow; only the first one is checked."""
    h = await setup(dut)
    prog = load("usb_ls.pasm", 0)
    await h.write_rows(0, prog.rows)
    bit = 31                                     # the engine's bit is 30 clocks (P0 = 30 - FL)
    h.ui = (h.ui & ~0x30) | 0x10                 # idle J
    dut.ui_in.value = h.ui
    pid, data = 0x4B, [0xFE, 0x3F]               # DATA1; 0xFE 0x3F needs stuffing
    cases = (("good", _usb_ls_line(pid, data), 0, None),
             ("bad CRC", _usb_ls_line(pid, data, crc_bits=[b ^ (i == 3) for i, b in enumerate(_usb_crc16(data))]), 1, (7,)),
             ("no stuffing", _usb_ls_line(pid, data, stuff=False), None, (0, 1)))
    for name, line, errs, lanes in cases:
        await h.run(1, 0)
        await _usb_engine(h, 1, "B", 2, p0=30 - FL)
        await h.run(1, 1)
        await ClockCycles(dut.clk, 100)
        await _usb_send_pads(dut, h, line + ["J"] * 4, bit)
        await ClockCycles(dut.clk, 200)
        st = await h.status(1)
        if errs is None:
            assert st["err_count"] >= 1 and st["valid"] == 0, (name, st)
        else:
            assert st["err_count"] == errs, (name, st)
        if lanes:
            lane = ((await h.read_regs(0x80 + 0x20 * 1 + 3, 1))[0] >> 2) & 7
            assert lane in lanes, (name, lane)
        if errs == 0:
            assert st["valid"] == 1, (name, st)
            assert await h.pop(1, 3) == [pid] + data, name
        else:
            while not (await h.status(1))["rx_empty"]:
                await h.pop(1, 1)


@cocotb.test()
async def test_usb_ls_noise_on_one_wire(dut):
    """Noise flips one wire of the USB pair for one bit. The stored byte and the CRC must come
    from the same wire: a packet counted as good holds the bytes that were sent, and noise on
    dp, the wire that is stored, is caught. (Before Dec 23 the byte came from dm and the CRC
    from dp: noise on dm alone stored 0x1E for 0x12 in a packet with no error.)"""
    h = await setup(dut)
    prog = load("usb_ls.pasm", 0)
    await h.write_rows(0, prog.rows)
    bit = 30
    pid, data = 0xC3, [0x12, 0x34]
    line = _usb_ls_line(pid, data) + ["J"] * 4
    level = {"J": (1, 0), "K": (0, 1), "SE0": (0, 0)}
    for wire, k in [(None, 0)] + [(w, k) for w in (0, 1) for k in (18, 21, 30)]:
        await h.run(1, 0)
        h.ui = (h.ui & ~0x30) | 0x10             # idle J
        dut.ui_in.value = h.ui
        await _usb_engine(h, 1, "B", 2, p0=bit - FL)
        await h.run(1, 1)
        await ClockCycles(dut.clk, 100)
        for n, s in enumerate(line):
            pair = list(level[s])
            for noise, clocks in ((0, 7), (1, 16), (0, bit - 23)):     # around mid-bit
                p = list(pair)
                if noise and n == k and wire is not None:
                    p[wire] ^= 1
                h.ui = (h.ui & ~0x30) | (p[0] << 4) | (p[1] << 5)
                dut.ui_in.value = h.ui
                await ClockCycles(dut.clk, clocks)
        await ClockCycles(dut.clk, 100)
        st = await h.status(1)
        name = "%s, bit %d" % ({None: "clean", 0: "noise on dp", 1: "noise on dm"}[wire], k)
        got = []
        while not (await h.status(1))["rx_empty"]:
            got += await h.pop(1, 1)
        if wire is None:
            assert st["valid"] == 1 and st["err_count"] == 0, (name, st)
        if wire == 0:
            assert st["valid"] == 0 and st["err_count"] >= 1, (name, st, got)
        if st["valid"]:
            assert got == [pid] + data, (name, st, [hex(b) for b in got])


# A clocked byte with a CRC16. The listener samples on the last clock of its row.
CLOCKED_CRC = """
.lanes clk dat
.bitorder msb
.errvec idle
idle: clk=0@A ld.A ldc c0,8 crcclr t=P0
      ldc c1,16
bit:  clk=1@A dat=D@A shift crc sync=clk:rise OBS t=P0 nowdt
      clk=0@A sync=clk:fall t=P0 jnz c0,bit
crc:  clk=1@A dat=D@A crcout sync=clk:rise OBS t=P0
      clk=0@A sync=clk:fall t=P0 jnz c1,crc
      crcchk frame st.A obs=full t=P0 jmp idle
"""


@cocotb.test()
async def test_crc_when_the_sample_is_the_last_clock(dut):
    """A listener row can sample on its last clock: obs=half, or right after an edge (the
    default). The CRC must take that bit, not the one from the row before, so clean bytes
    pass the check on chip. (Before Dec 23 the CRC ran one bit late on such rows, and every
    clean byte was reported as damaged.)"""
    h = await setup(dut)
    data = [0xA6, 0x01, 0xFF]
    for obs in ("obs=half", "obs=edge"):
        prog = pasm.assemble(CLOCKED_CRC.replace("OBS", obs))
        await h.write_regs(0x7E, [0])
        await h.write_rows(0, prog.rows)
        for eng, role in ((1, "B"), (0, "A")):
            await config_program(h, eng, prog, 0, role, 8, pmode=3)
            await h.write_regs(0x20 * eng + 15, [0x20])       # CRC16
        await h.push(0, data)
        await h.write_regs(0x7E, [0b0011])
        await ClockCycles(dut.clk, len(data) * 60 * (8 + FL) + 200)
        st = await h.status(1)
        assert st["err_count"] == 0 and st["valid"] == len(data), (obs, st)
        assert await h.pop(1, len(data)) == data, obs


# ---------------- gate-level coverage for programs tested only in the selfcheck (Dec 20) ----------------

def _usb_crc5(bits):
    """CRC5 of USB tokens as the spec writes it (reflected poly 0x14, init 0x1F, sent
    inverted, LSB first): the 5 bits in transmission order."""
    c = 0x1F
    for b in bits:
        c = (c >> 1) ^ 0x14 if (c ^ b) & 1 else c >> 1
    c ^= 0x1F
    return [(c >> i) & 1 for i in range(5)]


def _usb_token_line(pid, addr, ep, crc_flip=0):
    tok = [(addr >> i) & 1 for i in range(7)] + [(ep >> i) & 1 for i in range(4)]
    crc = [b ^ ((crc_flip >> i) & 1) for i, b in enumerate(_usb_crc5(tok))]
    bits = [(b >> i) & 1 for b in (0x80, pid) for i in range(8)] + tok + crc
    out, ones = [], 0
    for b in bits:
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 6:
            out.append(0)
            ones = 0
    lvl, line = 1, []
    for b in out:
        if b == 0:
            lvl ^= 1
        line.append("J" if lvl else "K")
    return line + ["SE0", "SE0", "J"]


@cocotb.test()
async def test_usb_token_crc5_on_chip(dut):
    """usb_token.pasm with the engine's USB helpers in CRC5 mode (register 15 = 0x13): an
    IN token to address 0x7F, endpoint 5 (seven 1s in a row, so a stuffed bit falls
    inside the token). The line, sampled once per bit, must equal an independent encoder
    (CRC5 as the USB spec writes it); the receiver and the checker check the CRC5 on chip.
    Then a token with one CRC5 bit flipped, driven on the sniff pads, must be caught at EOP."""
    assert _usb_crc5([0] * 11) == [0, 1, 0, 0, 0]          # SETUP to address 0: CRC5 = 0x02
    h = await setup(dut)
    prog = load("usb_token.pasm", 0)
    await h.write_rows(0, prog.rows)
    for e, role in ((0, "A"), (1, "B"), (2, "MON")):
        await _usb_engine(h, e, role, 3, prog_name="usb_token.pasm", r15=0x13)
    pid, addr, ep = 0x69, 0x7F, 0x5
    b1, b2 = addr | ((ep & 1) << 7), ep >> 1
    await h.push(0, [0x80, pid, b1, b2])
    trace = []

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            v = str(dut.uo_out.value)
            trace.append((v[3], v[2]))
    task = cocotb.start_soon(sample())
    await h.write_regs(0x7E, [0b0111])
    await ClockCycles(dut.clk, 1000)
    task.cancel()
    bit = USB_P0 + FL
    want = _usb_token_line(pid, addr, ep)
    start = next(i for i, (dp, dm) in enumerate(trace) if dp == "0" and dm == "1")
    states = [{"10": "J", "01": "K", "00": "SE0"}.get(dp + dm, dp + dm)
              for dp, dm in (trace[start + k * bit + bit // 2] for k in range(len(want)))]
    assert states == want, (states, want)
    assert len(want) == 8 + 8 + 11 + 5 + 1 + 3, "test data must cause one stuffed bit"
    for e in (1, 2):
        st = await h.status(e)
        assert st["err_count"] == 0 and st["valid"] == 1, (e, st)
        assert await h.pop(e, 3) == [pid, b1, ((b2 & 7) << 5) | (b1 >> 3)], e
    # receiver on the sniff pads: good token, then one with a CRC5 bit flipped
    await h.run(1, 0)
    for flip, errs in ((0, 0), (0b00100, 1)):
        await _usb_engine(h, 1, "B", 2, p0=30 - FL, prog_name="usb_token.pasm", r15=0x13)
        h.ui = (h.ui & ~0x30) | 0x10
        dut.ui_in.value = h.ui
        await h.run(1, 1)
        await ClockCycles(dut.clk, 100)
        await _usb_send_pads(dut, h, _usb_token_line(pid, addr, ep, flip) + ["J"] * 4, 31)
        await ClockCycles(dut.clk, 200)
        st = await h.status(1)
        assert st["err_count"] == errs, (flip, st)
        if errs:
            assert ((await h.read_regs(0x80 + 0x20 + 3, 1))[0] >> 2) & 7 == 7   # the CRC check
        else:
            assert await h.pop(1, 3) == [pid, b1, ((b2 & 7) << 5) | (b1 >> 3)]
        await h.run(1, 0)


@cocotb.test()
async def test_i2c_read_and_target_stretch_on_pins(dut):
    """I2C register read through the chip's own loopback bus (open drain): i2c_read.pasm with
    engine 0 controller, 1 target, 2 sniffer (repeated START, ACK then NACK), then
    i2c_read_ts.pasm where the engine target holds SCL low until the host pushes its data
    bytes late; the controller waits by reading back its own SCL. Checked from the pins:
    SCL (uo_out[4]) held low far longer than a bit while the target waits."""
    h = await setup(dut)
    P = 12
    for name, late in (("i2c_read.pasm", False), ("i2c_read_ts.pasm", True)):
        prog = load(name, 0)
        await h.write_rows(0, prog.rows)
        for e, role in ((1, "B"), (2, "MON"), (0, "A")):
            await config_program(h, e, prog, 0, role, P, pmode=3, p1=P)
        if not late:
            await h.push(1, [0x5A, 0xC3])
        await h.push(0, [0xA0, 0x10, 0xA1])
        scl = []

        async def watch():
            while True:
                await RisingEdge(dut.clk)
                scl.append(str(dut.uo_out.value)[3])
        task = cocotb.start_soon(watch())
        await h.write_regs(0x7E, [0b0111])
        if late:
            await ClockCycles(dut.clk, 40 * (3 * (P + FL)))
            await h.push(1, [0x5A])
            await ClockCycles(dut.clk, 600)
            await h.push(1, [0xC3])
        await ClockCycles(dut.clk, 50 * (3 * (P + FL)) + 600)
        task.cancel()
        for e in (0, 1, 2):
            st = await h.status(e)
            assert st["err_count"] == 0, (name, e, st)
        assert await h.pop(0, 2) == [0x5A, 0xC3], name
        assert await h.pop(1, 3) == [0xA0, 0x10, 0xA1], name
        if not late:
            assert await h.pop(2, 5) == [0xA0, 0x10, 0xA1, 0x5A, 0xC3], name
        longest, run = 0, 0
        for v in scl:
            run = run + 1 if v == "0" else 0
            longest = max(longest, run)
        if late:
            assert longest > 500, (name, longest)         # the target stretched the clock
        else:
            assert longest < 3 * (P + FL), (name, longest)
        await h.write_regs(0x7E, [0])


@cocotb.test()
async def test_ps2_both_directions_on_pins(dut):
    """PS/2 through the chip's loopback bus (open drain CLK and DATA): ps2_rx.pasm (device ->
    host, the device makes the clock) and ps2_tx.pasm (host -> device: request to send,
    device clocks, ACK), engine 0 talker, 1 receiver, 2 sniffer; odd parity made and
    checked on chip. Bytes with even and odd numbers of 1s."""
    h = await setup(dut)
    P = 20
    data = [0x00, 0xA7, 0xFF]
    for name in ("ps2_rx.pasm", "ps2_tx.pasm"):
        prog = load(name, 0)
        await h.write_rows(0, prog.rows)
        for e, role in ((1, "B"), (2, "MON"), (0, "A")):
            await config_program(h, e, prog, 0, role, P, pmode=3)
        await h.push(0, data)
        await h.write_regs(0x7E, [0b0111])
        await ClockCycles(dut.clk, len(data) * 90 * (P + FL) + 600)
        for e in (0, 1, 2):
            st = await h.status(e)
            assert st["err_count"] == 0, (name, e, st)
        assert (await h.status(1))["valid"] == len(data), name
        assert await h.pop(1, len(data)) == data, name
        assert await h.pop(2, len(data)) == data, name
        await h.write_regs(0x7E, [0])
