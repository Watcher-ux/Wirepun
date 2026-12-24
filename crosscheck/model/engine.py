# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Model of one protoemu engine, one clock at a time, in every role.

Written from ISA.md, not from the Verilog. Where ISA.md says nothing, or says something the
chip doesn't do, the line is marked [gap N]; ../README.md lists what each one means.

How to read it: `Engine.clock()` is one tick of the chip's clock. An engine is always in
one of these phases, and each has its own method:

    FETCH  waiting for the next row out of the program memory
    SYNC   a listener waiting for the other side's edge
    EXEC   the row itself: drive on its first clock, look at the wires once at the
           sample point, do the bookkeeping on its last clock
    HELD   the row is over but needs a byte the host hasn't written yet
    HALTED nothing more happens

The one idea behind the chip: every lane action names the party (A or B) that drives it.
If that is this engine's role, it drives the wire; if not, it lets go and checks.
"""
from rows import (decode, NOP, ONE, DATA, A, B, NO_EDGE, RISE, FALL, ANY, FULL, HALF, TRACK,
                  LOAD_A, LOAD_B, STORE_A, STORE_B,
                  JMP, JNZ0, JNZ1, LDC0, LDC1, JF, JNF, HALT, PARODD, PAREVEN)
from fetch import PrefetchFetch

FIFO_DEPTH = 16
MISMATCH, TIMEOUT, OVERFLOW = 1, 2, 3        # error codes
NO_LANE = 7                                  # reported for CRC errors and overflows


class Config:
    """The host registers of one engine (ISA.md section 7)."""

    def __init__(self, role=A, periods=(1, 1, 1), open_drain=0, invert=0, nrzi=0,
                 stuffing=0, crc16=0, lsb_first=0, errvec=0, entry=0, watchdog=0,
                 pin_mode=3, lane_offset=0):
        self.role = role
        self.periods = tuple(periods) + (1,)          # period select 3 is one clock
        self.open_drain, self.invert, self.nrzi = open_drain, invert, nrzi
        self.stuffing, self.crc16 = stuffing, crc16
        self.lsb_first = lsb_first
        self.errvec, self.entry, self.watchdog = errvec, entry, watchdog
        self.pin_mode, self.lane_offset = pin_mode, lane_offset


class Engine:
    def __init__(self, program, config):
        self.cfg = config
        self.program = list(program) + [0] * (256 - len(program))
        self.fetch = PrefetchFetch(self.program, config.entry)
        self.pc = config.entry
        self.phase = "FETCH"
        self.row = None
        self.time = 0                    # clocks since the engine was started

        # Data the program works on
        self.shift = [0, 0]              # shift registers SR_A, SR_B
        self.parity = [0, 0]             # one parity bit per shift register
        self.counter = [0, 0]            # loop counters c0, c1
        self.flag = 0                    # result of the last soft compare
        self.tx, self.rx = [], []        # FIFOs to and from the host

        # The wires. A drive is None (let go), 0 or 1, as the program sees it.
        self.drive = [None] * 4
        self.line = [1] * 4              # NRZI: last level sent or seen on each lane
        self.sent = [1] * 4              # NRZI: last level this engine itself sent
        self.before = [1] * 4            # what each lane showed one clock ago
        self.seen_bit = 0                # last data bit observed (USB helpers)

        # USB helpers
        self.ones = 0                    # data 1s in a row on the NRZI lanes
        self.crc = self.crc_ones()

        # What the host can read back
        self.errors = 0
        self.valid = 0
        self.first_error = None          # (code, row, time, lane)

        # Set when the program does something nobody has defined: from then on this
        # model's answers mean nothing (see end_of_row)
        self.undefined = None

    # ------------------------------------------------------------------ small helpers
    @property
    def halted(self):
        return self.phase == "HALTED"

    def bit_of(self, mask, lane):
        return mask >> lane & 1

    def push_pull(self, lane):
        return not self.bit_of(self.cfg.open_drain, lane)

    def is_inverted(self, lane):
        return self.push_pull(lane) and self.bit_of(self.cfg.invert, lane)

    def is_nrzi(self, lane):
        return self.push_pull(lane) and self.bit_of(self.cfg.nrzi, lane)

    def pin(self, lane):
        """What this engine does to the wire of `lane`: 0, 1 or None (let go)."""
        level = self.drive[lane]
        if level is None:
            return None
        if not self.push_pull(lane):
            return 0 if level == 0 else None            # open drain never drives a 1
        return level ^ 1 if self.is_inverted(lane) else level

    def times_the_row(self):
        return self.row.timing_owner == self.cfg.role

    def mine(self, lane):
        return lane.owner == self.cfg.role

    def lanes_in_use(self):
        return [(i, lane) for i, lane in enumerate(self.row.lanes) if lane.op != NOP]

    def is_parity_row(self):
        return self.row.ctl in (PARODD, PAREVEN)

    # ------------------------------------------------------------------ one clock
    def clock(self, wires):
        """`wires`: the level of this engine's four lanes as its inputs show them now
        (what was on the wires 2 clocks ago)."""
        self.now = [w ^ 1 if self.is_inverted(i) else w for i, w in enumerate(wires)]
        if self.phase == "FETCH":
            self.clock_fetch()
        elif self.phase in ("SYNC", "EXEC", "HELD"):
            self.fetch.running()
            {"SYNC": self.clock_sync, "EXEC": self.clock_exec, "HELD": self.end_of_row}[self.phase]()
        self.before = self.now
        self.time += 1

    def edge_now(self):
        """The edge this row watches for shows on this clock."""
        lane, kind = self.row.sync_lane, self.row.sync_edge
        old, new = self.before[lane], self.now[lane]
        return old != new and kind in (RISE if new else FALL, ANY)

    # ------------------------------------------------------------------ FETCH
    def clock_fetch(self):
        if not self.fetch.fetching(self.pc):
            return
        self.row = row = decode(self.fetch.word)
        self.stuff_slot = bool(self.cfg.stuffing and self.ones == 6 and
                               any(self.is_nrzi(i) for i, _ in self.lanes_in_use()))
        self.plan_timing()
        self.tick = 0                    # clocks spent in the current phase
        self.sampled = False
        self.captured = [None, None]     # bits seen for SR_A, SR_B in this row
        waits = row.sync_edge != NO_EDGE and not self.times_the_row() and row.observe != TRACK
        self.phase = "SYNC" if waits else "EXEC"

    def plan_timing(self):
        """The table in ISA.md section 4: how long the row runs and when it samples."""
        row, period = self.row, self.cfg.periods[self.row.period]
        if self.times_the_row() or row.observe in (FULL, TRACK):
            self.duration, self.sample_at = period, period // 2
        elif row.observe == HALF:
            self.duration, self.sample_at = period // 2 + 1, period // 2
        elif row.sync_edge != NO_EDGE:   # observe == EDGE: right after the edge
            self.duration, self.sample_at = 1, 0
        else:                            # EDGE without an edge: pass through, no check
            self.duration, self.sample_at = 1, None
        self.duration = max(self.duration, 1)           # period 0 acts as 1

    # ------------------------------------------------------------------ SYNC
    def clock_sync(self):
        if self.edge_now():
            self.phase, self.tick = "EXEC", 0           # this very clock is EXEC clock 0
            self.clock_exec()
            return
        self.tick += 1
        limit = self.cfg.watchdog
        if limit and not self.row.no_watchdog and self.tick >= limit:       # [gap 1]
            self.fail(TIMEOUT, self.row.sync_lane)

    # ------------------------------------------------------------------ EXEC
    def clock_exec(self):
        """self.tick counts the row's clocks: 0 on its first."""
        track_edge = (self.row.observe == TRACK and not self.times_the_row()
                      and self.tick > 0 and self.edge_now())                # [gap 2]
        if track_edge and self.tick > self.sample_at:
            self.end_of_row()                           # an edge after the sample ends the row
            return
        if track_edge:
            self.tick = 0                               # as if the row began at this edge
        self.sent_before = list(self.sent)
        if self.tick == 0:
            self.apply_drives()
        if self.tick == self.sample_at and not self.sample():
            return                                      # hard error, row aborted
        self.tick += 1
        if self.tick >= self.duration:
            self.end_of_row()

    def next_bit(self, party):
        return self.shift[party] & 1 if self.cfg.lsb_first else self.shift[party] >> 7

    def data_bit(self, party):
        """The bit a D lane of `party` carries in this row, before line coding."""
        if self.is_parity_row():
            return self.parity[party] ^ (self.row.ctl == PARODD)
        if self.row.crc_out:
            return self.crc_msb() ^ 1
        return self.next_bit(party)

    def apply_drives(self):
        for i, lane in self.lanes_in_use():
            if not self.mine(lane):
                self.drive[i] = None                    # the other party's lane: let go
                continue
            if self.stuff_slot and self.is_nrzi(i):
                level = self.sent[i] ^ 1                # a stuffed 0 is a level change
            elif lane.op != DATA:
                level = int(lane.op == ONE)
            elif self.is_nrzi(i):                       # NRZI: 0 = change, 1 = no change
                level = self.sent[i] ^ self.data_bit(lane.owner) ^ 1        # [gap 3]
            else:
                level = self.data_bit(lane.owner)
            self.drive[i] = level
            if self.push_pull(i):
                self.sent[i] = self.line[i] = level

    def sample(self):
        """Look at the wires once. Returns False if the row was aborted."""
        bad, bad_parity = [], []                        # lanes that didn't show what they should
        first_data = self.first_data_lane()
        for i, lane in self.lanes_in_use():
            level = self.now[i]
            changed = level != self.line[i]             # since this lane's last sample or drive
            seen = int(not changed) if self.is_nrzi(i) else level
            slot = self.stuff_slot and self.is_nrzi(i)
            if self.mine(lane):
                if self.row.readback and not slot and level != self.expected_own(i, lane):
                    bad.append(i)
                continue
            self.line[i] = level
            if slot:
                if not changed:                         # a stuffed bit must be a transition
                    bad.append(i)
            elif lane.op != DATA:
                if level != (lane.op == ONE):
                    bad.append(i)
            elif self.is_parity_row():
                if seen != self.data_bit(lane.owner) and not self.stuff_slot:
                    bad_parity.append(i)
            elif self.row.shift and not self.stuff_slot:
                if self.captured[lane.owner] is None:
                    self.captured[lane.owner] = seen    # the party's first D lane counts
            if (i, lane) == first_data:
                self.seen_bit = seen                    # for the CRC and the 1s count
        self.sampled = True
        if self.row.soft:
            self.flag = int(bool(bad or bad_parity))
        elif bad or bad_parity:
            self.fail(MISMATCH, (bad_parity or bad)[0])
            return False
        return True

    def expected_own(self, i, lane):
        """Readback: the level this engine should see on a lane it drives itself."""
        if lane.op != DATA:
            return int(lane.op == ONE)
        if self.is_nrzi(i):
            return self.sent_before[i]
        return self.data_bit(lane.owner)

    def fail(self, code, lane):
        """A hard error: count it, remember the first one, restart at the error vector."""
        self.errors = min(self.errors + 1, 255)
        if self.first_error is None:
            self.first_error = (code, self.pc, self.time & 0xFFFF, lane)
        self.parity = [0, 0]
        self.ones = 0
        self.pc = self.cfg.errvec
        self.phase = "FETCH"

    # ------------------------------------------------------------------ end of the row
    def end_of_row(self):
        """The row's last clock: all its side effects, or none of them."""
        row, role = self.row, self.cfg.role
        if self.stuff_slot:                             # run the same row again, for real
            self.ones = 0
            self.phase = "FETCH"
            return

        load = (row.fifo == LOAD_A and role == A) or (row.fifo == LOAD_B and role == B)
        if load and not self.tx:
            self.phase = "HELD"                         # until the host writes a byte
            return
        store = None
        if row.fifo in (STORE_A, STORE_B):              # [gap 4] a store here hides store_a
            store = row.fifo - STORE_A if role != row.fifo - STORE_A else None
        elif row.store_a and role != A:
            store = A
        bad_crc = row.crc_check and not self.times_the_row() and self.crc != self.crc_residual()
        if bad_crc and not row.soft:                    # [gap 5] checked here, not at the sample
            self.fail(MISMATCH, NO_LANE)
            return
        if store is not None and len(self.rx) >= FIFO_DEPTH:
            self.fail(OVERFLOW, NO_LANE)
            return

        if self.moves_data() and not self.sampled and not all(
                self.mine(lane) for _, lane in self.lanes_in_use() if lane.op == DATA):
            self.undefined = "row %d takes in a data bit it never sampled" % self.pc

        bit = self.row_bit()                            # before the registers move
        if row.shift and not self.is_parity_row():
            for party in (A, B):
                self.shift_register(party)
        if load:
            self.shift[role] = self.tx.pop(0)
            self.parity[role] = 0
        if store is not None:
            self.rx.append(self.shift[store])
        next_row = self.next_row()
        self.update_crc(bit)
        self.count_ones(bit)
        if row.crc_check and row.soft:
            self.flag = int(bad_crc)                    # [gap 5] after the branch was decided
        if row.frame:
            self.valid = min(self.valid + 1, 255)
        if row.ctl == HALT:
            self.phase = "HALTED"                       # the host keeps seeing the halt row
        else:
            self.pc, self.phase = next_row, "FETCH"

    def first_data_lane(self):
        for i, lane in self.lanes_in_use():
            if lane.op == DATA:
                return i, lane
        return None, None

    def row_bit(self):
        """The row's data bit: the one sent, or the one seen at the last sample."""
        _, lane = self.first_data_lane()
        if lane is not None and self.mine(lane):
            return self.data_bit(lane.owner)
        return self.seen_bit

    def shift_register(self, party):
        if not any(lane.op == DATA and lane.owner == party for lane in self.row.lanes):
            return
        if party == self.cfg.role:
            out, into = self.next_bit(party), 0         # sending: zeros move in
        else:
            out = into = self.captured[party] or 0
        self.parity[party] ^= out
        value = self.shift[party]
        self.shift[party] = (value >> 1 | into << 7) if self.cfg.lsb_first else \
                            (value << 1 & 0xFF | into)

    def next_row(self):
        ctl, target = self.row.ctl, self.row.target
        if ctl == JMP:
            return target
        if ctl in (JNZ0, JNZ1):
            n = ctl - JNZ0
            self.counter[n] = (self.counter[n] - 1) & 0xFF
            if self.counter[n]:
                return target
        elif ctl in (LDC0, LDC1):
            self.counter[ctl - LDC0] = target
            self.parity = [0, 0]
        elif (ctl == JF and self.flag) or (ctl == JNF and not self.flag):
            return target
        return (self.pc + 1) & 0xFF

    # ------------------------------------------------------------------ USB helpers (3b)
    def crc_width(self):
        return 16 if self.cfg.crc16 else 5

    def crc_ones(self):
        return (1 << self.crc_width()) - 1

    def crc_msb(self):
        return self.crc >> (self.crc_width() - 1)

    def crc_residual(self):
        return 0x800D if self.cfg.crc16 else 0b01100

    def crc_feed(self, bit):
        feedback = self.crc_msb() ^ bit
        self.crc = self.crc << 1 & self.crc_ones()
        if feedback:
            self.crc ^= 0x8005 if self.cfg.crc16 else 0b00101

    def moves_data(self):
        """The row has a data bit that counts: it is shifted, or it is a CRC bit."""
        return (self.first_data_lane()[1] is not None and not self.is_parity_row()
                and (self.row.shift or self.row.crc_out))

    def update_crc(self, bit):
        if self.moves_data():                                               # [gap 6]
            if self.row.crc_out and self.mine(self.first_data_lane()[1]):
                self.crc = self.crc << 1 & self.crc_ones()  # sending it: just move along
            elif self.row.crc_out or self.row.crc:
                self.crc_feed(bit)
        if self.row.crc_clear:
            self.crc = self.crc_ones()

    def count_ones(self, bit):
        """Data 1s in a row, for bit stuffing. Any other row on an NRZI lane starts over."""
        if not any(self.is_nrzi(i) for i, _ in self.lanes_in_use()):
            return
        if self.moves_data() and self.is_nrzi(self.first_data_lane()[0]) and bit:   # [gap 7]
            self.ones = min(self.ones + 1, 7)
        else:
            self.ones = 0
