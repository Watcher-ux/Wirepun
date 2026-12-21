# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Reference model of one engine as the timing owner (role A), written from ISA.md only.

This is a test checker, not part of the chip: test_random_programs_match_isa_reference
runs random programs on the RTL and compares the pins, cycle by cycle, with what this
model says ISA.md promises. It reads rows by the bit table of ISA.md section 3 (it does
not use asm/isa.py) and follows section 4 (row phases, drives, end-of-row actions),
section 2 (shift registers, counters, parity flop) and the FIFO stall rule.

Where ISA.md does not say what happens, the model makes the natural choice and the
choice is listed in ASSUMED below; a mismatch on one of those is a gap in ISA.md, a
mismatch elsewhere is an RTL bug or a wrong sentence in ISA.md.

Scope: role A with towner = A, so the engine never waits for an edge (section 4: SYNC
only for an engine that is not the timing owner), alone on the loopback bus. What it
covers: lane drives (push-pull, open drain, polarity, NRZI), D bits from SR_A, shift and
bit order, ld.A and the empty-FIFO stall, parity rows and their clears, ldc / jnz / jmp /
jf / jnf / halt, frame counts, row durations for P0, P1, P2 and t=1, the fetch latency,
and the checks role A makes on lanes owned by B (section 1: the engine that isn't the
owner lets go and checks): hard errors (count, abort, jump to errvec) and soft compares
(the flag). Lanes owned by B carry only constants here (no SR_B captures).
Not covered: the USB helpers (ISA.md 3b: row bits 41-45, register 15 bits 4-5); random
programs leave them 0, and test_usb_ls_* check them against an independent encoder.
"""

FL = 3                       # section 5b: engines per SRAM + 1 (hybrid: 2 + 1)
NBW = FL - 1                 # cycles an address is held before the memory shows its row
LB = 0                       # prefetch-only branch: no loop buffer (the fast branch has 4)

ASSUMED = (
    "lane op '-' keeps the lane as it was (driving the same value, or released)",
    "a lane whose action is owned by B is released by role A for the row",
    "a released lane, or an open-drain 1, reads 1 on the loopback bus (pull-up)",
    "before its first drive a lane is released",
    "the owner drives SR_A bit 7 (MSB first) or bit 0 (lsb_first)",
    "shift moves SR_A one place, filling with 0 (role A captures nothing into SR_A)",
    "jnz decrements the counter and jumps while the result is not 0 (UART example: 8 bits)",
    "ldc sets the counter at row end; a row has one ctl, so ldc rows never jump",
    "the parity flop takes each bit when it is shifted out",
    "a parity row's D lane carries XOR of the shifted bits (pareven) or its inverse (parodd)",
    "NRZI: at the start of a row a data 0 toggles the lane, a 1 keeps it",
    "drives are applied at EXEC cycle 0 and held through the next FETCH",
    "halt: the engine stops at the end of the row and the pins keep their values",
    "the timing owner checks at EXEC cycle P/2 (section 4 table), seeing the pins through "
    "the output register and the 2-flop synchronizer: the level it drove 2 cycles earlier",
    "a hard error ends the row at the sample cycle; the next FETCH starts on the next cycle",
    "a check compares the logical level: pin XOR polarity (push-pull lanes only)",
    "uo_out[1] (error latch) and uo_out[3] (halted) are flags set at the end of the sample "
    "cycle and of the halt row, while lane pins pass one more output register",
)
LAT = 2                      # cycles from a drive to the engine seeing it (see ASSUMED)


def field(w, lsb, width):
    return (w >> lsb) & ((1 << width) - 1)


def decode(w):
    """ISA.md section 3."""
    lanes = []
    for i in range(4):
        x = field(w, 3 * i, 3)
        lanes.append((x & 3, x >> 2))         # op(2): - 0 1 D, owner(1): A=0, B=1
    return {"lanes": lanes, "shift": field(w, 12, 1), "tsel": field(w, 18, 2),
            "towner": field(w, 17, 1), "fifo": field(w, 22, 3), "frame": field(w, 26, 1),
            "ctl": field(w, 27, 4), "target": field(w, 31, 8), "rb": field(w, 40, 1)}


NOP, C0, C1, DAT = 0, 1, 2, 3
NEXT, JMP, JNZ0, JNZ1, LDC0, LDC1, JF, JNF, HALT, PARODD, PAREVEN = range(11)


class Engine:
    def __init__(self, rows, p=(1, 1, 1), od=0, inv=0, nrzi=0, lsb_first=0, entry=0, tx=(),
                 errvec=0):
        self.rows = list(rows) + [0] * (256 - len(rows))
        self.p = (p[0], p[1], p[2], 1)        # tsel 3 = one cycle
        self.od, self.inv, self.nrzi, self.lsb = od, inv, nrzi, lsb_first
        self.pc = entry
        self.tx = list(tx)
        self.sr = 0
        self.par = 0
        self.c = [0, 0]
        self.flag = 0
        self.drive = [None] * 4               # None = released, else logical level
        self.level = [1] * 4                  # NRZI: line level this engine last set
        self.valid = 0
        self.errors = 0
        self.errvec = errvec
        self.halted = False
        self.stalled = False
        # fetch state (ISA.md section 4, fetch with prefetch, fast test branch)
        self.f_ma, self.f_stab, self.f_age = entry, 0, 0
        self.f_bs = self.f_bt = None
        self.f_rv, self.f_rpc, self.f_row = False, 0, 0
        self.f_lb, self.f_lbp = [None] * LB, 0

    def _succ(self):
        """The current row's prefetch addresses: first, second (or None), and need."""
        w, rpc = self.f_row, self.f_rpc
        ctl, tgt = field(w, 27, 4), field(w, 31, 8)
        pa0 = tgt if ctl == JMP else (rpc + 1) & 0xFF
        pa1 = tgt if (ctl in (JNZ0, JNZ1, JF, JNF) and tgt != rpc) else None
        return pa0, pa1, (2 * NBW + 1) if pa1 is not None else NBW

    def _f_hold(self, ma):
        self.f_stab = 1 if ma != self.f_ma else min(self.f_stab + 1, NBW)
        self.f_ma = ma
        self.f_age = min(self.f_age + 1, 15)

    def _f_row_tick(self):
        """One cycle while a row runs: ask for the next row(s); catch them when valid."""
        pa0, pa1, _ = self._succ()
        ma = pa1 if (self.f_bs is not None and pa1 is not None) else pa0
        if self.f_stab >= NBW:
            if self.f_bs is None and self.f_ma == pa0:
                self.f_bs = pa0
            elif self.f_bs is not None and pa1 is not None and self.f_bt is None \
                    and self.f_ma == pa1:
                self.f_bt = pa1
        self._f_hold(ma)

    def _f_fetch_tick(self):
        """One FETCH cycle at self.pc; True when the row is taken in this cycle."""
        _, _, need = self._succ()
        pc = self.pc
        f_self = self.f_rv and pc == self.f_rpc
        f_lb = LB > 0 and pc in self.f_lb
        f_buf = pc in (self.f_bs, self.f_bt)
        f_mem = self.f_stab >= NBW and self.f_ma == pc
        take = self.f_age >= need and (f_self or f_lb or f_buf or f_mem)
        self._f_hold(pc)
        if take:
            if LB > 0 and not f_self and not f_lb:
                self.f_lb[self.f_lbp] = pc
                self.f_lbp = (self.f_lbp + 1) % LB
            self.f_bs = self.f_bt = None
            self.f_rv, self.f_rpc, self.f_row, self.f_age = True, pc, self.rows[pc], 0
        return take

    def pins(self):
        """Loopback levels of lanes 0-3 (logical drive -> pin: polarity, open drain)."""
        out = []
        for i in range(4):
            d = self.drive[i]
            if d is None:
                out.append(1)
            elif self.od >> i & 1:
                out.append(0 if d == 0 else 1)          # open drain: 0 or let go
            else:
                out.append(d ^ (self.inv >> i & 1))     # push-pull, polarity at the pin
        return out

    def _dbit(self):
        return (self.sr & 1) if self.lsb else (self.sr >> 7 & 1)

    def run(self, cycles):
        """Pins at each cycle, counted from the cycle the engine starts (its first FETCH)."""
        trace = []
        self.halt_trace = []
        t = 0

        self.err_trace = []

        def tick(fetch=False):
            if not fetch and not self.halted:
                self._f_row_tick()
            trace.append(self.pins())
            self.halt_trace.append(self.halted)
            self.err_trace.append(self.errors > 0)
        while t < cycles:
            if self.halted or self.stalled:
                tick()
                t += 1
                continue
            r = decode(self.rows[self.pc])
            while True:                                 # FETCH: pins hold
                took = self._f_fetch_tick()
                tick(fetch=True)
                t += 1
                if took:
                    break
            # EXEC cycle 0: drives
            par_row = r["ctl"] in (PARODD, PAREVEN)
            for i, (op, own) in enumerate(r["lanes"]):
                if op == NOP:
                    continue
                if own != 0:
                    self.drive[i] = None
                    continue
                if op == DAT:
                    bit = self._dbit()
                    if par_row:
                        bit = self.par ^ (1 if r["ctl"] == PARODD else 0)
                    if (self.nrzi >> i & 1) and not (self.od >> i & 1):
                        lvl = self.level[i] if bit else self.level[i] ^ 1
                        self.level[i] = lvl
                        self.drive[i] = lvl
                    else:
                        self.drive[i] = bit
                else:
                    v = 1 if op == C1 else 0
                    self.drive[i] = v
                    self.level[i] = v
            d = self.p[r["tsel"]]
            at = d >> 1                                  # timing owner: sample at P/2
            hard = False
            soft_mm = 0
            for k in range(d):
                tick()
                t += 1
                if k == at:
                    seen = trace[t - 1 - LAT] if t - 1 - LAT >= 0 else [1, 1, 1, 1]
                    for i, (op, own) in enumerate(r["lanes"]):
                        if own == 1 and op in (C0, C1):
                            pol = (self.inv >> i & 1) and not (self.od >> i & 1)
                            if (seen[i] ^ pol) != (1 if op == C1 else 0):
                                if field(self.rows[self.pc], 25, 1):     # soft
                                    soft_mm = 1
                                else:
                                    hard = True
                    if field(self.rows[self.pc], 25, 1):
                        self.flag = soft_mm
                    if hard:
                        break
            if hard:                                     # abort: no side effects
                self.errors = min(255, self.errors + 1)
                self.err_trace[-1] = True                # the latch is set at the sample cycle
                self.par = 0
                self.pc = self.errvec
                continue
            # end of row
            if r["fifo"] == 1:                          # ld.A, role A
                if not self.tx:
                    self.stalled = True                 # holds the row end
                    continue
                self.sr = self.tx.pop(0)
                self.par = 0
            elif r["shift"] and any(op == DAT and own == 0 for op, own in r["lanes"]) \
                    and not par_row:
                self.par ^= self._dbit()
                self.sr = (self.sr >> 1) if self.lsb else ((self.sr << 1) & 0xFF)
            if r["frame"] and self.valid < 255:
                self.valid += 1
            ctl, tgt = r["ctl"], r["target"]
            nxt = (self.pc + 1) & 0xFF
            if ctl == JMP:
                nxt = tgt
            elif ctl in (JNZ0, JNZ1):
                k = ctl - JNZ0
                self.c[k] = (self.c[k] - 1) & 0xFF
                if self.c[k]:
                    nxt = tgt
            elif ctl in (LDC0, LDC1):
                self.c[ctl - LDC0] = tgt
                self.par = 0
            elif ctl == JF and self.flag:
                nxt = tgt
            elif ctl == JNF and not self.flag:
                nxt = tgt
            elif ctl == HALT:
                self.halted = True
                self.halt_trace[-1] = True               # set at the row's last cycle
            self.pc = nxt
        del self.halt_trace[cycles:]
        del self.err_trace[cycles:]
        return trace[:cycles]
