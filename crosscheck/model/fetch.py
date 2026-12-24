# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""How long it takes to get the next row out of the program memory (ISA.md section 4).

    fetching(pc)  one clock spent waiting for row `pc`; returns True on the last one
    running()     one clock spent running the current row
    word          the row fetched last
"""
from rows import decode, JMP, JNZ0, JNZ1, JF, JNF

ENGINES_PER_MEMORY = 2
LOOP_BUFFER = 4               # rows


class PrefetchFetch:
    """The rows that can come next are read while the current row runs.

    The memory gives a row once its address has stood still for `n` clocks (n = engines
    per memory). One address is asked for at a time: first the plain successor, then, for
    a conditional row, the jump target. A fetch then takes 1 clock, but never before the
    current row has run for `need` clocks, so its length doesn't depend on the data.

    `loop_buffer` rows are also kept (round robin). They only ever help a jump
    that wasn't asked for in advance: the jump to the error vector.
    """

    def __init__(self, program, entry):
        self.program = program
        self.n = ENGINES_PER_MEMORY
        self.word = 0
        self.row_pc = None            # address of the current row, None before the first
        self.asked = entry            # address on the memory port
        self.still = 0                # clocks it has stood still
        self.age = 0                  # clocks since the current row was taken
        self.in_hand = set()          # prefetched addresses
        self.kept = [None] * LOOP_BUFFER
        self.next_slot = 0

    def _successors(self):
        """(plain successor, second possible successor or None)"""
        row = decode(self.word)
        here = self.row_pc if self.row_pc is not None else 0
        if row.ctl == JMP:
            return row.target, None
        after = (here + 1) & 0xFF
        if row.ctl in (JNZ0, JNZ1, JF, JNF) and row.target != here:
            return after, row.target
        return after, None

    def _need(self):
        return self.n if self._successors()[1] is None else 2 * self.n + 1

    def _hold_address(self, address):
        self.still = min(self.still + 1, self.n) if address == self.asked else 1
        self.asked = address
        self.age += 1

    def _arrived(self, address):
        return self.asked == address and self.still >= self.n

    def running(self):
        first, second = self._successors()
        want_second = first in self.in_hand and second is not None
        for address in ((second,) if want_second else (first,)):
            if self._arrived(address):
                self.in_hand.add(address)
        self._hold_address(second if want_second else first)

    def fetching(self, pc):
        same_row = pc == self.row_pc
        ready = same_row or pc in self.kept or pc in self.in_hand or self._arrived(pc)
        done = ready and self.age >= self._need()
        self._hold_address(pc)
        if not done:
            return False
        if not same_row and pc not in self.kept:
            self.kept[self.next_slot] = pc
            self.next_slot = (self.next_slot + 1) % len(self.kept)
        self.in_hand = set()
        self.word, self.row_pc, self.age = self.program[pc], pc, 0
        return True
