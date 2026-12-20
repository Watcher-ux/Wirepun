# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""MicroPython driver for tt_um_watcher_protoemu_b (protoemu lab-b).

Runs on the RP2350 of the Tiny Tapeout demo board (TT SDK MicroPython) and, unchanged,
on a PC (CPython), where test/test.py drives it against the Verilog in cocotb.
It only needs a pin object with three methods:

    pins.set(sck=None, cs=None, mosi=None)   # set any of the three host SPI inputs
    pins.miso()                              # read MISO (uo_out[0]) -> 0 or 1
    pins.wait()                              # half an SCK period (keep SCK <= clk/8)

TTPins below is that object for the demo board (bit-banged, slow). A pin object can also
have xfer(data) to move whole transfers in hardware: PIOPins (an RP2350 PIO state machine
on the same pins, any GPIOs) and SPIPins (a machine.SPI peripheral, where the pins allow
one) do that and are much faster; see their notes. Everything else is plain Python: no
f-strings with format specs, no dataclasses, no typing, so MicroPython runs it as is.

The chip's host interface (src/project.v): SPI mode 0 on ui_in[0] SCK, ui_in[1] CS_n,
ui_in[2] MOSI, MISO on uo_out[0]. Each transfer = command, address, data bytes.
    0x01 write rows, 5 bytes per row (row bits 40-47 written as 0)
    0x06 write rows, 6 bytes per row (all 48 bits; needed for readback, bit 40)
    0x02 / 0x03 write / read registers      0x04 / 0x05 push TX / pop RX FIFO
Rows can only be written while every engine is stopped.
"""

ROLE_A, ROLE_B, ROLE_MON = 0, 1, 2
ROLES = {"A": ROLE_A, "B": ROLE_B, "MON": ROLE_MON, "M": ROLE_MON}
# pin modes (register 14 bits 1:0)
PIN_OWN = 0        # engines 0, 2: uio[3:0]; engines 1, 3: uio[7:4]
PIN_SHARED = 1     # uio[3:0] (engine 0's nibble), any engine
PIN_SNIFF = 2      # ui_in[7:4], listen only
PIN_LOOPBACK = 3   # internal bus, also visible on uo_out[7:4]
NENG = 4           # engines on the main lab-b chip (the 8-engine test chip reads 8 at 0xFE)
FL = 5             # row fetch cycles: a row of period P lasts P + FL clocks (5 on both chips)
CHIP_ID = 0xB2

# ctl codes whose target field is a row address (relocated by load()); ldc is an immediate
_JUMP_CTL = (1, 2, 3, 6, 7)   # jmp, jnz c0, jnz c1, jf, jnf


class ProtoEmuError(Exception):
    pass


class ProtoEmu:
    def __init__(self, pins):
        self.pins = pins
        self._depth = None
        self._neng = None
        self.bank = 0             # engine bank last written to 0x7B (8-engine chip)
        self._msel = 3            # program memories a row write goes to (0x7F, reset 3)
        pins.set(sck=0, cs=1, mosi=0)

    @property
    def neng(self):
        """Number of engines: 0xFE on the 8-engine test chip; 4 on a chip that reads 0 there."""
        if self._neng is None:
            self._neng = self.read_regs(0xFE, 1)[0] or NENG
        return self._neng

    def _eng_addr(self, eng, base):
        """Address of engine eng's registers (base 0x00) or status (base 0x80). Engines 4-7
        (8-engine chip) are reached through the bank register 0x7B, written only when the
        bank changes, so a 4-engine chip never sees it."""
        if eng < 0 or eng > 7:
            raise ProtoEmuError("engine out of range")
        b = eng >> 2
        if b != self.bank:
            self.write_regs(0x7B, [b])
            self.bank = b
        return base + 0x20 * (eng & 3)

    @property
    def fifo_depth(self):
        """TX/RX FIFO depth per engine: register 0xFC (16 on this chip); 4 on an older
        chip, which reads 0 there."""
        if self._depth is None:
            self._depth = self.read_regs(0xFC, 1)[0] or 4
        return self._depth

    # ---------------- SPI ----------------
    def xfer(self, data):
        """One transfer (CS low ... CS high). Returns the byte read during each byte sent.
        A pin object with its own xfer() (PIOPins, SPIPins) moves the bytes in hardware;
        otherwise the bits are bit-banged through set() / miso() / wait()."""
        p = self.pins
        if hasattr(p, "xfer"):
            return p.xfer(data)
        out = []
        p.set(cs=0, sck=0)
        p.wait()
        for b in data:
            r = 0
            for i in range(7, -1, -1):
                p.set(mosi=(b >> i) & 1)
                p.wait()
                p.set(sck=1)
                r = (r << 1) | (p.miso() & 1)
                p.wait()
                p.set(sck=0)
            out.append(r)
        p.wait()
        p.set(cs=1)
        p.wait()
        return out

    # ---------------- raw commands ----------------
    def write_rows(self, start, rows):
        """Write program rows from row `start`. Uses 0x06 (6 bytes a row) only if some
        row has bits above 39 set (readback), else 0x01 (5 bytes a row)."""
        if start < 0 or start + len(rows) > 256:
            raise ProtoEmuError("rows out of range")
        n = 6 if any(w >> 40 for w in rows) else 5
        data = [0x06 if n == 6 else 0x01, start]
        for w in rows:
            for i in range(n):
                data.append((w >> (8 * i)) & 0xFF)
        self.xfer(data)
        return n

    def write_regs(self, addr, vals):
        self.xfer([0x02, addr] + [v & 0xFF for v in vals])

    def read_regs(self, addr, n):
        return self.xfer([0x03, addr] + [0] * n)[2:]

    def push(self, eng, data):
        self.xfer([0x04, eng] + [b & 0xFF for b in data])

    def pop(self, eng, n):
        """Read n bytes from engine eng's RX FIFO. Check status()['rx_empty'] first:
        a pop from an empty FIFO returns whatever is on MISO."""
        return self.xfer([0x05, eng] + [0] * n)[2:]

    # ---------------- engines ----------------
    def chip_id(self):
        return self.read_regs(0xFF, 1)[0]

    def check_id(self):
        cid = self.chip_id()
        if cid != CHIP_ID:
            raise ProtoEmuError("chip ID is 0x%02x, expected 0x%02x (wrong project selected?)" % (cid, CHIP_ID))

    def config(self, eng, role, p0, p1=1, p2=1, od=0, inv=0, lsb_first=0, errvec=0, entry=0,
               wdt=0, pin_mode=PIN_OWN, lane_offset=0, nrzi=0):
        """Write engine eng's 16 registers. This also stops the engine (register 13 = 0).
        lane_offset k: lane i uses pad (i + k) mod 4 of the pin mode's group.
        nrzi: register 15, bits 3:0 NRZI lanes, bit 4 USB bit stuffing, bit 5 CRC16."""
        if isinstance(role, str):
            role = ROLES[role]
        regs = [role, p0 & 0xFF, p0 >> 8, p1 & 0xFF, p1 >> 8, p2 & 0xFF, p2 >> 8,
                ((inv & 0xF) << 4) | (od & 0xF), lsb_first & 1, errvec, entry,
                wdt & 0xFF, wdt >> 8, 0, (pin_mode & 3) | ((lane_offset & 3) << 2), nrzi & 0x3F]
        self.write_regs(self._eng_addr(eng, 0x00), regs)

    def run(self, eng, on=True):
        self.write_regs(self._eng_addr(eng, 0x00) + 13, [1 if on else 0])

    def start(self, mask):
        """Start every engine whose bit is set in mask on the same clock (register 0x7E)."""
        self.write_regs(0x7E, [mask & 0xFF])

    def stop_all(self):
        for e in range(self.neng):
            self.run(e, False)

    def status(self, eng):
        s = self.read_regs(self._eng_addr(eng, 0x80), 10)
        return {"pc": s[0], "err_count": s[1], "valid": s[2],
                "err_latched": s[3] >> 7, "err_code": (s[3] >> 5) & 3, "err_lane": (s[3] >> 2) & 7,
                "halted": (s[3] >> 1) & 1, "rx_empty": s[3] & 1, "err_pc": s[4],
                "err_tick": s[5] | (s[6] << 8), "tx_full": (s[7] >> 1) & 1, "running": s[7] & 1,
                "rx_level": s[8], "tx_level": s[9]}   # levels read 0 on an older chip

    def rx_level(self, eng):
        """Bytes waiting in engine eng's RX FIFO (one register read)."""
        return self.read_regs(self._eng_addr(eng, 0x80) + 8, 1)[0]

    def read_all(self, eng, limit=256):
        """Pop every byte the RX FIFO holds: one level read, then one transfer for all of
        them (two transfers per burst). An older chip without levels: byte by byte."""
        out = []
        if self.fifo_depth > 4:
            while len(out) < limit:
                n = min(self.rx_level(eng), limit - len(out))
                if not n:
                    break
                out += self.pop(eng, n)
            return out
        while len(out) < limit and not self.status(eng)["rx_empty"]:
            out += self.pop(eng, 1)
        return out

    def write_all(self, eng, data):
        """Push data, waiting for room in the TX FIFO (by its level) between pushes."""
        data = list(data)
        while data:
            room = self.fifo_depth - self.read_regs(self._eng_addr(eng, 0x80) + 9, 1)[0]
            if room > 0:
                self.push(eng, data[:room])
                data = data[room:]

    # ---------------- bridge, edit rule, probe ----------------
    def bridge(self, mask, edit=False):
        """Bit e: bytes engine e receives go straight to the next engine's TX FIFO, inside
        its block of 4 ((e+1) mod 4; on the 8-engine chip bits 4-7 do the same in engines
        4-7 through register 0x7D). edit=True applies the edit rule. Clears the edit count."""
        self.write_regs(0x7C, [(mask & 0xF) | (0x80 if edit else 0)])
        if mask >> 4:
            self.write_regs(0x7D, [(mask >> 4) & 0xF])

    def edit_rule(self, match, mask, replace):
        """A bridged byte d with (d & mask) == (match & mask) goes on as `replace`."""
        self.write_regs(0x78, [match, mask, replace])

    def edit_count(self):
        return self.read_regs(0xFB, 1)[0]

    def probe(self, pad):
        """Watch one input pad (0-7 uio_in, 8-15 ui_in); clears the probe."""
        self.write_regs(0x77, [pad])

    def probe_result(self):
        r = self.read_regs(0xF8, 3)
        gap = r[1] | (r[2] << 8)
        return {"edges": r[0], "shortest_gap": None if gap == 0xFFFF else gap}

    # ---------------- programs ----------------
    def load(self, prog, base=0, mem=None):
        """Write an assembled program (an entry of programs.PROGRAMS) at row `base`.
        Jump targets are moved by `base`; counter immediates are not. On the 8-engine chip
        mem picks the program memory: 0 (engines 0-3), 1 (engines 4-7) or None (both)."""
        msel = 3 if mem is None else 1 << mem
        if msel != self._msel:
            self.write_regs(0x7F, [msel])
            self._msel = msel
        self.write_rows(base, relocate(prog["rows"], base))
        return base

    def setup_engine(self, eng, prog, base, role, p0, p1=1, p2=1, pin_mode=PIN_OWN,
                     lane_offset=0, inv=0, nrzi=0, wdt=0, run=True):
        """Configure engine eng to run a loaded program in a role ('A', 'B' or 'MON')."""
        if isinstance(role, int):
            role = ("A", "B", "MON", "MON")[role]
        ev = prog["role_errvec"].get(role, prog["errvec"]) + base
        self.config(eng, ROLES[role], p0, p1=p1, p2=p2, od=prog["od"], inv=inv,
                    lsb_first=prog["lsb"], errvec=ev, entry=base, wdt=wdt,
                    pin_mode=pin_mode, lane_offset=lane_offset, nrzi=nrzi)
        if run:
            self.run(eng)


def relocate(rows, base):
    """Rows assembled at row 0, moved to start at row `base` (jump targets + base)."""
    out = []
    for w in rows:
        if base and ((w >> 27) & 0xF) in _JUMP_CTL:
            t = ((w >> 31) & 0xFF) + base
            if t > 255:
                raise ProtoEmuError("jump target past row 255")
            w = (w & ~(0xFF << 31)) | (t << 31)
        out.append(w)
    return out


def period_for_baud(clock_hz, baud):
    """P0 for a one-row-per-bit program (UART): a bit lasts P0 + FL clocks."""
    p0 = int(clock_hz / baud + 0.5) - FL
    if p0 < 4 or p0 > 0xFFFF:
        raise ProtoEmuError("baud out of range for this clock")
    return p0


class TTPins:
    """Pins of the Tiny Tapeout demo board through the TT SDK (ttboard). Call with the
    DemoBoard object after selecting this project and starting its clock, e.g.

        from ttboard.demoboard import DemoBoard
        tt = DemoBoard.get()
        tt.shuttle.tt_um_watcher_protoemu_b.enable()
        tt.clock_project_PWM(60_000_000)
        tt.reset_project(True); tt.reset_project(False)
        pe = ProtoEmu(TTPins(tt))

    Only ui_in[0..2] are written, bit by bit, so ui_in[7:4] (sniff lanes) stay free.
    MicroPython pin access takes microseconds, far slower than clk/8, so wait() is empty.
    """

    def __init__(self, tt):
        self.tt = tt

    def set(self, sck=None, cs=None, mosi=None):
        if sck is not None:
            self.tt.ui_in[0] = sck
        if cs is not None:
            self.tt.ui_in[1] = cs
        if mosi is not None:
            self.tt.ui_in[2] = mosi

    def miso(self):
        return 1 if self.tt.uo_out[0] else 0

    def wait(self):
        pass


class PIOPins:
    """Host SPI through an RP2350/RP2040 PIO state machine: SPI mode 0, MSB first, SCK =
    chip clock / 8 by default (the fastest the chip's host port takes), CS by software.
    The bits move in hardware, so a transfer costs one Python call per byte instead of
    six pin writes per bit. Works on any GPIOs (sck, mosi and miso need not be adjacent).

        pins = PIOPins.from_ttboard(tt, 60_000_000)    # ui_in[0..2], uo_out[0]
        pe = ProtoEmu(pins)

    Not yet run on a board: tested only against the RTL in cocotb with a stand-in for the
    rp2 module that replays each PIO word as SPI bits on the simulated pins.
    rp2mod: leave None on the board (the rp2 module); the testbench passes its stand-in.
    """

    def __init__(self, sck, mosi, miso, cs, chip_clock_hz, sck_div=8, sm_id=0, rp2mod=None):
        if rp2mod is None:
            import rp2 as rp2mod
        self.cs = cs
        cs.value(1)
        PIO = rp2mod.PIO

        @rp2mod.asm_pio(out_shiftdir=PIO.SHIFT_LEFT, in_shiftdir=PIO.SHIFT_LEFT,
                        autopull=True, pull_thresh=8, autopush=True, push_thresh=8,
                        sideset_init=PIO.OUT_LOW, out_init=PIO.OUT_LOW)
        def spi_mode0():
            out(pins, 1).side(0)[1]          # noqa: F821  MOSI changes while SCK is low
            in_(pins, 1).side(1)[1]          # noqa: F821  sample MISO as SCK rises

        # 4 state machine cycles per SCK period
        self.sm = rp2mod.StateMachine(sm_id, spi_mode0, freq=4 * chip_clock_hz // sck_div,
                                      sideset_base=sck, out_base=mosi, in_base=miso)
        self.sm.active(1)

    @classmethod
    def from_ttboard(cls, tt, chip_clock_hz, sck_div=8, sm_id=0):
        """The demo board's ui_in[0] SCK, ui_in[1] CS, ui_in[2] MOSI and uo_out[0] MISO, as
        machine.Pin objects from the TT SDK (tt.pins.<name>, or its raw_pin if wrapped).
        The SDK must leave ui_in[0..2] as RP2350 outputs (its usual mode for driving a
        design from the RP2350)."""
        def pin(name):
            p = getattr(tt.pins, name)
            return getattr(p, "raw_pin", p)
        return cls(pin("ui_in0"), pin("ui_in2"), pin("uo_out0"), pin("ui_in1"),
                   chip_clock_hz, sck_div, sm_id)

    def set(self, sck=None, cs=None, mosi=None):
        if cs is not None:
            self.cs.value(cs)

    def miso(self):
        return 0

    def wait(self):
        pass

    def xfer(self, data):
        sm = self.sm
        out = []
        self.cs.value(0)
        data = list(data)
        for i in range(0, len(data), 4):     # the PIO FIFOs hold 4 words each way
            chunk = data[i:i + 4]
            for b in chunk:
                sm.put(b << 24)              # left-justified: autopull shifts from bit 31
            for _ in chunk:
                out.append(sm.get() & 0xFF)
        self.cs.value(1)
        return out


class SPIPins:
    """Host SPI through a machine.SPI peripheral (mode 0, MSB first) and a CS pin, for a
    board whose wiring puts SCK, MOSI and MISO on pins that SPI block can use. Keep the
    baud rate at or below the chip clock / 8. Not run on a board yet.

        spi = machine.SPI(0, baudrate=7_500_000, polarity=0, phase=0, sck=..., mosi=..., miso=...)
        pe = ProtoEmu(SPIPins(spi, machine.Pin(..., machine.Pin.OUT)))
    """

    def __init__(self, spi, cs):
        self.spi, self.cs = spi, cs
        cs.value(1)

    def set(self, sck=None, cs=None, mosi=None):
        if cs is not None:
            self.cs.value(cs)

    def miso(self):
        return 0

    def wait(self):
        pass

    def xfer(self, data):
        tx = bytearray(data)
        rx = bytearray(len(tx))
        self.cs.value(0)
        self.spi.write_readinto(tx, rx)
        self.cs.value(1)
        return list(rx)
