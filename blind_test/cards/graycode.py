"""Gray code from an incremental rotary encoder (quadrature): one message is one whole movement of the shaft, 1 to 3 stretches in turn forwards and backwards, 2000 edges/s.

Documents: Broadcom/Avago HEDS-9000/9100 encoder datasheet (https://docs.broadcom.com/doc/AV02-1867EN): two channels a quarter period apart, A leads B in one direction and B
leads A in the other, each state 90 +- 40 electrical degrees wide. The speed is from general knowledge: a wheel with 100 lines gives 400 edges a turn, so 2000 edges/s is 300 turns a minute.

WIRES  d0 (channel A) and d1 (channel B), plain levels, both driven only by the encoder. The shaft stands in the state d0 = d1 = 0 at the start.
CODE   the 2-bit Gray code of the position. One step of the shaft changes exactly ONE wire. Forwards (position counts up) d0 leads:
           position mod 4    0   1   2   3   0 ...
           d0                0   1   1   0   0
           d1                0   0   1   1   0
       Backwards the same table is gone through from right to left: from 0 the first change is d1 going to 1.
MOVEMENT  a list of stretches, m["moves"], each a number of steps: positive = forwards, negative = backwards, the signs in turn. 2 to 60 steps a stretch. The position starts at 0
       and stays within -120 ... 120. There is no pause at a turning point: the first step back comes one interval after the last step on, and undoes it (the same wire changes back).
TIMING  one step every 500 us (allowed when talking: 250 to 750 us from one step to the next, whichever wires change; every level lasts one to three steps while the shaft moves).
       After the last step both wires keep their levels, whatever they are.
There is no other framing and no checksum.
Example: moves [3, -2]: (d0 d1) goes 00, 10, 11, 01, 11, 10. Positions 0 1 2 3 2 1.

m = {"moves": [n1, n2, n3]}, 1 to 3 of them. The first may go either way.
TALK    the chip is the encoder. It must have begun within 1 ms.
LISTEN  the chip is the counter on the encoder's wires (what a motor controller's encoder input does); it only listens. The movement is over when there is no step for 5 ms; the
        wires then stay quiet for 15 ms in all.
rx = the position at each turning point, in order, and the position at the end, each a signed byte (two's complement); so as many bytes as there are stretches. Encoder inputs of
        controllers have an event for a change of direction, so a real one knows these. Examples: [3, -2] -> 03 01. [-10, 60, -5] -> F6 32 2D. [37] -> 25.

sigrok prints at every step what was before it: the phase (position mod 4), the direction (+1 or -1) if this step's differs from the one before, and the position. Both wires at once would show as
a jump of half a turn. The position after the very last step isn't printed."""
ID, WIRES, IDLE = "graycode", ["d0", "d1"], {"d0": 0, "d1": 0}
STACK, SHOW = "graycode:d0={d0}:d1={d1}", "graycode=phase:increment:count"
STEP = 500_000
LIMITS = [("d0", None, STEP * .5, STEP * 4.5), ("d1", None, STEP * .5, STEP * 4.5)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    s = rng.choice([1, -1]); return dict(moves=[s * (-1) ** i * rng.randint(2, 60) for i in range(rng.randint(1, 3))])
def bits(m): return 8 * len(m["moves"])
def steps(m): return [1 if n > 0 else -1 for n in m["moves"] for _ in range(abs(n))]
def lines(m):
    out, pos, last = [], 0, None
    for d in steps(m):
        out.append(str(pos % 4))
        if last and d != last: out.append("%+d" % last)
        out.append(str(pos)); pos += d; last = d
    return out
def rx(m): return [sum(m["moves"][:i + 1]) & 255 for i in range(len(m["moves"]))]
def duration(m): return 2_000_000 + len(steps(m)) * STEP + 15_000_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, pos, out = 2_000_000, 0, []
    for d in steps(m): pos += d; g = pos % 4; out.append((t, {"d0": int(g in (1, 2)), "d1": int(g in (2, 3))})); t += STEP
    return out
