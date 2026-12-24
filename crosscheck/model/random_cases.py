# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Random programs for the comparison, built bit by bit from the table in ISA.md section 3.

Four kinds of case:
  program  an example program with random bytes and random bit times. This is what reaches
           deep into USB packets, CRCs and stuffing.
  ring     two UART talkers and two listeners; each listener's bytes cross the bridge into
           the next talker, so bytes go round and round, edited on the way.
  shared   the same program runs on a talker (A), a listener (B) and a checker (MON) that
           share wires, the way real programs are used. Any mix of rows, so the engines
           get out of step, raise errors and jump to their error vectors a lot.
  alone    up to four engines with their own roles, settings and pin modes, listening to
           random outside waveforms on the pads.
"""
import copy
import random

from chip import Config, OWN_NIBBLE, SHARED, SNIFF, LOOPBACK
from harness import Case
from scenarios import all_scenarios, config, load

EXAMPLES = all_scenarios()

FIELD = {"shift": (12, 1), "sync_lane": (13, 2), "sync_edge": (15, 2), "timing_owner": (17, 1),
         "period": (18, 2), "observe": (20, 2), "fifo": (22, 3), "soft": (25, 1), "frame": (26, 1),
         "ctl": (27, 4), "target": (31, 8), "no_watchdog": (39, 1), "readback": (40, 1),
         "crc": (41, 1), "crc_out": (42, 1), "crc_clear": (43, 1), "crc_check": (44, 1),
         "store_a": (45, 1)}


def encode(lanes, **fields):
    word = sum((op | owner << 2) << 3 * i for i, (op, owner) in enumerate(lanes))
    for name, value in fields.items():
        low, width = FIELD[name]
        assert 0 <= value < 1 << width, (name, value)
        word |= value << low
    return word


def random_row(rng, k, n, usb, a_bias):
    def chance(p):
        return int(rng.random() < p)
    lanes = [(rng.choice([0, 0, 0, 1, 2, 3, 3]), chance(1 - a_bias)) for _ in range(4)]
    ctl = rng.choice([0] * 8 + [1] * 2 + [2, 3] * 2 + [4, 5] * 2 + [6, 7] + [9, 10]
                     + [8] * chance(0.1))
    if k == n - 1:
        ctl = 1                                         # never run past the program
    target = rng.randrange(1, 9) if ctl in (4, 5) else rng.randrange(n)
    row = dict(shift=chance(0.45), period=rng.choice([0, 0, 1, 2, 3]),
               timing_owner=chance(1 - a_bias), observe=rng.randrange(4),
               sync_lane=rng.randrange(4), sync_edge=rng.choice([0, 0, 1, 2, 3, 3]),
               fifo=rng.choice([0] * 6 + [1, 2, 3, 3, 4, 4]), soft=chance(0.35),
               frame=chance(0.2), ctl=ctl, target=target, no_watchdog=chance(0.3),
               readback=chance(0.2))
    if usb:
        row.update(crc=chance(0.3), crc_out=chance(0.12), crc_clear=chance(0.08),
                   crc_check=chance(0.08), store_a=chance(0.15))
    return encode(lanes, **row)


def random_program(rng, usb, a_bias=0.75):
    n = rng.randrange(3, 15)
    return [random_row(rng, k, n, usb, a_bias) for k in range(n)]


def random_config(rng, role, program, usb, **more):
    n = len(program)
    small = [1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 17]
    return Config(role=role, periods=[rng.choice(small) for _ in range(3)],
                  open_drain=rng.choice([0, 0, rng.randrange(16)]),
                  invert=rng.choice([0, rng.randrange(16)]),
                  nrzi=rng.randrange(16) if usb else rng.choice([0, 0, rng.randrange(16)]),
                  stuffing=int(usb and rng.random() < 0.7), crc16=rng.randrange(2),
                  lsb_first=rng.randrange(2), errvec=rng.randrange(n), entry=rng.randrange(n),
                  watchdog=rng.choice([0, 5, 20, 60]), **more)


def random_bytes(rng, n):
    # plenty of 1s, so that bit stuffing happens
    return [rng.choice([0xFF, 0x7F, 0xFE, rng.randrange(256), rng.randrange(256)]) for _ in range(n)]


def shared_case(rng, number, clocks=500):
    usb = rng.random() < 0.5
    program = random_program(rng, usb)
    first = random_config(rng, 0, program, usb, pin_mode=LOOPBACK, lane_offset=rng.randrange(4))
    configs = []
    for role in (0, 1, 2):
        c = Config()
        c.__dict__.update(first.__dict__)
        c.role = role
        configs.append(c)
    return Case("shared%d" % number, program, configs,
                [random_bytes(rng, 16), random_bytes(rng, rng.choice([0, 3, 16])), []], clocks)


def random_waveform(rng, clocks):
    """Outside devices: every so often one pad changes."""
    uio, ui, out, t = [None] * 8, [1] * 8, {}, 1
    gap = rng.choice([3, 8, 20])
    while t < clocks:
        k = rng.randrange(12)
        if k < 8:
            uio[k] = rng.choice([0, None])
        else:
            ui[k - 4] ^= 1
        out[t] = (list(uio), list(ui))
        t += rng.randrange(1, 2 * gap)
    return out


def alone_case(rng, number, clocks=500):
    usb = rng.random() < 0.5
    program = random_program(rng, usb, a_bias=0.5)
    configs = [random_config(rng, rng.randrange(3), program, usb,
                             pin_mode=rng.choice([OWN_NIBBLE, SHARED, SNIFF, SNIFF, LOOPBACK]),
                             lane_offset=rng.randrange(4)) for _ in range(4)]
    tx = [random_bytes(rng, rng.choice([0, 2, 8, 16])) for _ in range(4)]
    push = {t: [(rng.randrange(4), rng.randrange(256))]
            for t in rng.sample(range(2, clocks), rng.choice([0, 0, 6]))}
    bridge = rng.choice([0, 0, rng.randrange(16)])
    edit = (rng.randrange(256), rng.choice([0, 1, 0x81, 0xFF]), rng.randrange(256)) \
        if bridge and rng.random() < 0.7 else None
    return Case("alone%d" % number, program, configs, tx, clocks, push,
                random_waveform(rng, clocks), bridge, edit, probe_pad=rng.randrange(16))


def program_case(rng, number, clocks):
    clocks *= 2
    s = copy.deepcopy(rng.choice(EXAMPLES))
    p = rng.choice([4, 5, 6, 7, 9, 13])
    for c in s.configs:
        if c:
            c.periods = (p, rng.choice([p, p + 3]), 1, 1) if c.periods[0] > 4 else c.periods
    keep = 1 if s.name in ("usb_ls", "usb_token") else 0          # the SYNC byte
    tx = [data[:keep] + random_bytes(rng, len(data) - keep) for data in s.tx]
    push = {t // 3: [(e, rng.randrange(256)) for e, _ in what] for t, what in s.push.items()}
    return Case("program%d_%s" % (number, s.name), s.image, s.configs, tx, clocks, push, s.outside,
                probe_pad=0)


def ring_case(rng, number, clocks):
    uart = rng.choice(["uart", "uart_full"])
    prog = load(uart)
    first = rng.randrange(2)                                 # which engines talk: 0, 2 or 1, 3
    configs = [None] * 4
    for k in range(4):
        e = (first + k) % 4
        configs[e] = config(prog, k % 2, periods=(rng.choice([6, 9]),) * 2 + (1,),
                            pin_mode=LOOPBACK if k < 2 else SHARED)
    tx = [random_bytes(rng, 5) if c.role == 0 else [] for c in configs]
    seen = [b for t in tx for b in t]
    push = {t: [(rng.randrange(4), rng.randrange(256))]
            for t in rng.sample(range(2, 2 * clocks), rng.choice([0, 200]))}
    bridge = 0b1010 if first == 0 else 0b0101
    return Case("ring%d" % number, prog.rows, configs, tx, 2 * clocks, push, {}, bridge,
                (rng.choice(seen), rng.choice([0x01, 0x81, 0x0F, 0xFF]), rng.randrange(256)))


def random_cases(seed, count, clocks=500, first=0):
    """Cases `first` to `first + count - 1`. Case n depends only on `seed` and n."""
    for n in range(first, first + count):
        rng = random.Random("%s-%d" % (seed, n))
        make = (shared_case, alone_case, program_case, shared_case, alone_case, ring_case)[n % 6]
        yield make(rng, n, clocks)
