# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Cut a failing case down to the smallest program that still shows the same mismatch."""
import copy

from harness import run_cases
from random_cases import FIELD
from rows import decode


def variants(case, difference):
    """Every one-step simplification of a case."""
    def changed(**new):
        c = copy.deepcopy(case)
        for k, v in new.items():
            setattr(c, k, v)
        return c
    if isinstance(difference.clock, int) and case.clocks > difference.clock + 1:
        yield changed(clocks=difference.clock + 1)
    for e, cfg in enumerate(case.configs):              # fewer engines
        if cfg and sum(c is not None for c in case.configs) > 1:
            yield changed(configs=case.configs[:e] + [None] + case.configs[e + 1:])
    if case.outside and not hasattr(case.outside, "step"):
        times = sorted(case.outside)
        yield changed(outside={})
        yield changed(outside={t: case.outside[t] for t in times[:len(times) // 2]})
        for t in times:
            yield changed(outside={k: v for k, v in case.outside.items() if k != t})
    if case.push:
        times = sorted(case.push)
        yield changed(push={})
        yield changed(push={t: case.push[t] for t in times[len(times) // 2:]})
        yield changed(push={t: case.push[t] for t in times[:len(times) // 2]})
        for t in times:
            yield changed(push={k: v for k, v in case.push.items() if k != t})
    if case.edit:
        yield changed(edit=None)
    if case.bridge:
        yield changed(bridge=0)
    for e, data in enumerate(case.tx):
        if data:
            yield changed(tx=case.tx[:e] + [[]] + case.tx[e + 1:])
            yield changed(tx=case.tx[:e] + [data[:len(data) // 2]] + case.tx[e + 1:])
    for e, cfg in enumerate(case.configs):              # plainer settings
        if cfg is None:
            continue
        for name in ("open_drain", "invert", "nrzi", "stuffing", "crc16", "lsb_first",
                     "watchdog", "lane_offset", "errvec", "entry"):
            if getattr(cfg, name):
                c = changed()
                setattr(c.configs[e], name, 0)
                yield c
                for bit in range(4):
                    if name in ("open_drain", "invert", "nrzi") and getattr(cfg, name) >> bit & 1:
                        c = changed()
                        setattr(c.configs[e], name, getattr(cfg, name) & ~(1 << bit))
                        yield c
        if cfg.periods != (4, 4, 4, 1):
            c = changed()
            c.configs[e].periods = (4, 4, 4, 1)
            yield c
    for k, word in enumerate(case.image):               # plainer rows
        simpler = [word & ~(((1 << w) - 1) << low) for low, w in FIELD.values()]
        simpler += [word & ~(7 << 3 * i) for i in range(4)] + [word & ~(4 << 3 * i) for i in range(4)]
        if k == len(case.image) - 1:
            simpler = [w for w in simpler if decode(w).ctl in (1, 8)]
        else:
            simpler.insert(0, 0)
        for w in simpler:
            if w != word:
                yield changed(image=case.image[:k] + [w] + case.image[k + 1:])
    for k in range(len(case.image) - 1):                # one row fewer
        image = []
        for w in case.image[:k] + case.image[k + 1:]:
            r = decode(w)
            if r.ctl in (1, 2, 3, 6, 7) and r.target > k:
                w -= 1 << 31
            image.append(w)
        c = changed(image=image)
        for cfg in c.configs:
            if cfg:
                cfg.errvec -= cfg.errvec > k
                cfg.entry -= cfg.entry > k
        yield c


def shrink(case, difference, vvp, batch=12):
    def first_smaller():
        tries = list(variants(case, difference))
        for k in range(0, len(tries), batch):
            for c, d in run_cases(tries[k:k + batch], vvp, tag="shrink"):
                if d and d.what == difference.what:
                    return c, d
    while True:
        smaller = first_smaller()
        if smaller is None:
            return case, difference
        case, difference = smaller


def describe(case):
    lines = []
    for k, w in enumerate(case.image):
        r = decode(w)
        lanes = " ".join("L%d=%s@%s" % (i, "-01D"[ln.op], "AB"[ln.owner])
                         for i, ln in enumerate(r.lanes) if ln.op)
        rest = " ".join("%s=%d" % (f, getattr(r, f)) for f in FIELD if getattr(r, f))
        lines.append("  row %d: %012x  %s | %s" % (k, w, lanes, rest))
    for e, c in enumerate(case.configs):
        if c:
            lines.append("  engine %d: %s" % (e, {k: v for k, v in c.__dict__.items() if v}))
    lines.append("  tx %s push %s outside %s bridge %s edit %s clocks %d"
                 % (case.tx, case.push, case.outside, case.bridge, case.edit, case.clocks))
    return "\n".join(lines)
