# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Four model engines on shared wires, plus the small parts around them.

    wires     pads and the internal loopback bus are a wired-AND with pull-ups:
              any 0 wins, a wire nobody drives reads 1 (or what an outside device puts there)
    inputs    every engine sees the wires as they were 2 clocks ago (synchronizer)
    bridge    moves an engine's received bytes into the next engine's send FIFO, and can
              edit them on the way (ISA.md section 5b)
    probe     counts edges on one pad and keeps the shortest gap (ISA.md section 5b)
"""
from engine import Engine, Config, FIFO_DEPTH    # noqa: F401  (Config: for callers)

OWN_NIBBLE, SHARED, SNIFF, LOOPBACK = 0, 1, 2, 3       # pin modes
INPUT_DELAY = 2


class Chip:
    def __init__(self, program, configs, bridge=0, edit=None, probe_pad=None):
        """configs: up to four Config, or None for an engine that is stopped (it drives
        nothing, but its FIFOs still work).
        edit: (match, mask, replacement) or None."""
        configs = list(configs) + [None] * (4 - len(configs))
        self.running = [c is not None for c in configs]
        self.engines = [Engine(program, c or Config()) for c in configs]
        self.bridge, self.edit, self.edits = bridge, edit, 0
        self.time = 0
        self.probe = probe_pad is not None and Probe(probe_pad)
        self.outside_uio = [None] * 8                   # what outside devices drive
        self.outside_ui = [1] * 8
        self.settle()
        self.history = [self.wires] * INPUT_DELAY

    def lane_wire(self, engine, lane):
        """(group, index) of the wire a lane sits on."""
        cfg = self.engines[engine].cfg
        k = (lane + cfg.lane_offset) % 4
        if cfg.pin_mode == OWN_NIBBLE:
            return "uio", k + 4 * (engine % 2)
        if cfg.pin_mode == SHARED:
            return "uio", k
        if cfg.pin_mode == SNIFF:
            return "ui", k + 4
        return "loop", k

    def settle(self):
        """Work out every wire from who drives it. `driven` is the chip's own part."""
        pulls = {"uio": [[] for _ in range(8)], "loop": [[] for _ in range(4)]}
        for e, engine in enumerate(self.engines):
            for lane in range(4):
                group, k = self.lane_wire(e, lane)
                level = engine.pin(lane)
                if level is not None and group != "ui":
                    pulls[group][k].append(level)
        self.driven = {g: [min(p) if p else None for p in w] for g, w in pulls.items()}
        uio = []
        for own, outside in zip(self.driven["uio"], self.outside_uio):
            levels = [v for v in (own, outside) if v is not None]
            uio.append(min(levels) if levels else 1)
        self.wires = {"uio": uio, "ui": list(self.outside_ui),
                      "loop": [1 if d is None else d for d in self.driven["loop"]]}

    def clock(self, uio=None, ui=None, push=()):
        """One clock. uio/ui: new levels from outside devices, if they change now.
        push: (engine, byte) pairs the host writes on this clock (lost if the FIFO is full
        when the clock starts)."""
        moves = self.bridge_moves([e for e, _ in push])
        push = [(e, byte) for e, byte in push if len(self.engines[e].tx) < FIFO_DEPTH]
        seen = self.history[-INPUT_DELAY]
        for e, engine in enumerate(self.engines):
            if not self.running[e]:
                continue
            groups = [self.lane_wire(e, lane) for lane in range(4)]
            engine.clock([seen[g][k] for g, k in groups])
        for source, sink in moves:
            self.engines[sink].tx.append(self.edited(self.engines[source].rx.pop(0)))
        for e, byte in push:
            self.engines[e].tx.append(byte)
        if uio is not None:
            self.outside_uio = list(uio)
        if ui is not None:
            self.outside_ui = list(ui)
        self.settle()
        self.history = self.history[1:] + [self.wires]
        if self.probe:
            self.probe.clock(self.wires)
        self.time += 1

    # ------------------------------------------------------------------ bridge
    def bridge_moves(self, host_writes):
        """Decided on the FIFO levels at the start of the clock. The host goes first: while
        it writes to the sink, or (where the bridge crosses between two memory blocks) to
        any engine of the sink's block, the byte waits."""
        moves = []
        for e in range(4):
            sink = (e + 1) % 4
            block = [sink]
            if e // 2 != sink // 2:
                block = [sink, sink ^ 1]
            if any(b in host_writes for b in block):
                continue
            if (self.bridge >> e & 1 and self.engines[e].rx
                    and len(self.engines[sink].tx) < FIFO_DEPTH):
                moves.append((e, sink))
        return moves

    def edited(self, byte):
        if self.edit:
            match, mask, replacement = self.edit
            if byte & mask == match & mask:
                self.edits = min(self.edits + 1, 255)
                return replacement
        return byte


class Probe:
    """Edges on one input pin (0-7 uio, 8-15 ui) and the shortest gap between two, in clocks.
    It looks through its own synchronizer, so it is a few clocks behind the pin."""

    DELAY = 3

    def __init__(self, pad):
        self.group, self.k = ("uio", pad) if pad < 8 else ("ui", pad - 8)
        self.past = None
        self.edges, self.gap, self.shortest = 0, 0, 0xFFFF

    def clock(self, wires):
        level = wires[self.group][self.k]
        if self.past is None:
            self.past = [level] * (self.DELAY + 1)
        self.gap = min(self.gap + 1, 0xFFFF)
        if self.past[0] != self.past[1]:
            if self.edges:
                self.shortest = min(self.shortest, self.gap)
            self.edges = min(self.edges + 1, 255)
            self.gap = 0
        self.past = self.past[1:] + [level]
