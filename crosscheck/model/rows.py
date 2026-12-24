# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""One program row: 48 bits in, named fields out (ISA.md section 3).

Written from the bit table in ISA.md, on purpose without importing the assembler's
asm/isa.py, so that a wrong bit position in the assembler can't hide itself here.
"""
from collections import namedtuple

# Lane operations: leave alone, constant 0, constant 1, data bit
NOP, ZERO, ONE, DATA = 0, 1, 2, 3

# Parties, which are also the roles an engine can play. MON owns nothing.
A, B, MON = 0, 1, 2

# Edges a row can wait for
NO_EDGE, RISE, FALL, ANY = 0, 1, 2, 3

# How an observer times a row
EDGE, FULL, HALF, TRACK = 0, 1, 2, 3

# FIFO operations
LOAD_A, LOAD_B, STORE_A, STORE_B = 1, 2, 3, 4

# Control operations
(NEXT, JMP, JNZ0, JNZ1, LDC0, LDC1, JF, JNF, HALT, PARODD, PAREVEN) = range(11)

Lane = namedtuple("Lane", "op owner")

Row = namedtuple("Row", "lanes shift sync_lane sync_edge timing_owner period observe fifo "
                        "soft frame ctl target no_watchdog readback "
                        "crc crc_out crc_clear crc_check store_a")


def decode(word):
    def bits(low, width):
        return (word >> low) & ((1 << width) - 1)

    lanes = tuple(Lane(op=bits(3 * i, 2), owner=bits(3 * i + 2, 1)) for i in range(4))
    return Row(lanes=lanes,
               shift=bits(12, 1),
               sync_lane=bits(13, 2),
               sync_edge=bits(15, 2),
               timing_owner=bits(17, 1),
               period=bits(18, 2),          # 0..2 = P0..P2, 3 = one clock
               observe=bits(20, 2),
               fifo=bits(22, 3),
               soft=bits(25, 1),
               frame=bits(26, 1),
               ctl=bits(27, 4),
               target=bits(31, 8),
               no_watchdog=bits(39, 1),
               readback=bits(40, 1),
               crc=bits(41, 1),
               crc_out=bits(42, 1),
               crc_clear=bits(43, 1),
               crc_check=bits(44, 1),
               store_a=bits(45, 1))
