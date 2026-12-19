# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""MicroPython driver for tt_um_watcher_protoemu_b (protoemu lab-b).

Runs on the RP2350 of the Tiny Tapeout demo board (TT SDK MicroPython) and, unchanged,
on a PC (CPython), where test/test.py drives it against the Verilog in cocotb.
It only needs a pin object with three methods:

    pins.set(sck=None, cs=None, mosi=None)   # set any of the three host SPI inputs
    pins.miso()                              # read MISO (uo_out[0]) -> 0 or 1
    pins.wait()                              # half an SCK period (keep SCK <= clk/8)

TTPins below is that object for the demo board. Everything else is plain Python: no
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
NENG = 4
FL = NENG + 1      # row fetch cycles: a row of period P lasts P + FL clocks
CHIP_ID = 0xB2

# ctl codes whose target field is a row address (relocated by load()); ldc is an immediate
_JUMP_CTL = (1, 2, 3, 6, 7)   # jmp, jnz c0, jnz c1, jf, jnf


class ProtoEmuError(Exception):
    pass


class ProtoEmu:
    def __init__(self, pins):
        self.pins = pins
        self._depth = None
        pins.set(sck=0, cs=1, mosi=0)

    @property
    def fifo_depth(self):
        """TX/RX FIFO depth per engine: register 0xFC (16 on this chip); 4 on an older
        chip, which reads 0 there."""
        if self._depth is None:
            self._depth = self.read_regs(0xFC, 1)[0] or 4
        return self._depth

    # ---------------- SPI ----------------
    def xfer(self, data):
        """One transfer (CS low ... CS high). Returns the byte read during each byte sent."""
        p = self.pins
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
        lane_offset k: lane i uses pad (i + k) mod 4 of the pin mode's group."""
        if isinstance(role, str):
            role = ROLES[role]
        regs = [role, p0 & 0xFF, p0 >> 8, p1 & 0xFF, p1 >> 8, p2 & 0xFF, p2 >> 8,
                ((inv & 0xF) << 4) | (od & 0xF), lsb_first & 1, errvec, entry,
                wdt & 0xFF, wdt >> 8, 0, (pin_mode & 3) | ((lane_offset & 3) << 2), nrzi & 0xF]
        self.write_regs(0x20 * eng, regs)

    def run(self, eng, on=True):
        self.write_regs(0x20 * eng + 13, [1 if on else 0])

    def start(self, mask):
        """Start every engine whose bit is set in mask on the same clock (register 0x7E)."""
        self.write_regs(0x7E, [mask & 0xF])

    def stop_all(self):
        for e in range(NENG):
            self.run(e, False)

    def status(self, eng):
        s = self.read_regs(0x80 + 0x20 * eng, 10)
        return {"pc": s[0], "err_count": s[1], "valid": s[2],
                "err_latched": s[3] >> 7, "err_code": (s[3] >> 5) & 3, "err_lane": (s[3] >> 2) & 7,
                "halted": (s[3] >> 1) & 1, "rx_empty": s[3] & 1, "err_pc": s[4],
                "err_tick": s[5] | (s[6] << 8), "tx_full": (s[7] >> 1) & 1, "running": s[7] & 1,
                "rx_level": s[8], "tx_level": s[9]}   # levels read 0 on an older chip

    def rx_level(self, eng):
        """Bytes waiting in engine eng's RX FIFO (one register read)."""
        return self.read_regs(0x80 + 0x20 * eng + 8, 1)[0]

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
            room = self.fifo_depth - self.read_regs(0x80 + 0x20 * eng + 9, 1)[0]
            if room > 0:
                self.push(eng, data[:room])
                data = data[room:]

    # ---------------- bridge, edit rule, probe ----------------
    def bridge(self, mask, edit=False):
        """Bit e: bytes engine e receives go straight to engine (e+1) mod 4's TX FIFO.
        edit=True applies the edit rule to them. Also clears the edit count."""
        self.write_regs(0x7C, [(mask & 0xF) | (0x80 if edit else 0)])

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
    def load(self, prog, base=0):
        """Write an assembled program (an entry of programs.PROGRAMS) at row `base`.
        Jump targets are moved by `base`; counter immediates are not."""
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
