"""Step/direction interface of a stepper motor drive: one message is one whole move, 2 to 200 steps one way at a steady 200 to 500 steps/s.

Documents: TI DRV8825 datasheet, table 7.6 and pin table (https://ti.com/lit/gpn/DRV8825), a common stepper driver; the LinuxCNC table of
step timings for other drives (https://linuxcnc.org/docs/html/integrator/stepper-timing.html). There is no standard beyond such datasheets.
Speed range and move lengths rest on general knowledge: 200 full steps per turn, so 60 to 150 turns a minute, slow enough to start without a ramp.

Wires, both driven by the motion controller only:
    step   rests 0. Every RISING edge moves the motor by one step.
    dir    the direction: 1 = forwards (position counts up), 0 = backwards (down). Rests 0.
One move:
    1. dir takes its level at least 650 ns before the first rising edge of step (the card's own signal: 10 us) and keeps it until
       at least 650 ns after the last one. After the move dir may stay or go back to 0.
    2. `steps` pulses on step. From rising edge to rising edge is period_us, the same all through the move.
       Each pulse is high for 5 us (allowed 1.9 to 10 us) and low for the rest of the period.
There is no other framing: the move is over when no more steps come. No checksum.
Timing: the interval between steps must be right to 0.05 % (1 us in 2000 us), because the reader prints the speed as a whole number.
The upper limit of 10 us for the pulse is this card's: drives have none, but the reader's time resolution is a tenth of the shortest pulse.

Message: m = {"dir": 0 or 1, "steps": 2..200, "speed": 200..500 steps/s, "period_us": round(1000000 / speed)}, so 2000 to 5000 us. Speed and period
say the same thing; use whichever suits. Example: speed 300 -> period_us 3333.

Talk: the chip is the motion controller. Listen: the chip is the drive (or a position counter): it counts the steps and notes the direction.
The move is over when no step has come for 10 ms (twice the longest interval); the line then stays quiet for 30 ms in all.
Bytes (rx), once per move, after its end: direction, then number of steps. Example: 37 steps backwards -> 00 25; 200 steps forwards -> 01 C8.
The speed is not handed over: a drive follows the pulses as they come and has no use for the number.

sigrok prints at every step from the second on: the speed since the last step, and the position after the last step (it starts at 0).
So the last step itself shows only as one more line pair, and the direction during the last step isn't shown."""
ID, WIRES, IDLE = "stepper_motor", ["step", "dir"], {"step": 0, "dir": 0}
STACK, SHOW = "stepper_motor:step={step}:dir={dir}", "stepper_motor=speed:position"
LIMITS = [("step", 1, 1900, 10_000), ("step", 0, 1900, 5_050_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    v = rng.randrange(200, 501); return dict(dir=rng.randrange(2), steps=rng.randrange(2, 201), speed=v, period_us=round(1e6 / v))
def bits(m): return 32                                    # direction 8, steps 8, speed 16
def lines(m): return [x for i in range(1, m["steps"]) for x in ("%d steps/s" % m["speed"], "%d steps" % (i if m["dir"] else -i))]
def rx(m): return [m["dir"], m["steps"]]
def duration(m): return 1_000_000 + (m["steps"] - 1) * m["period_us"] * 1000 + 30_000_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 1_000_000, []
    out.append((t - 10_000, {"dir": m["dir"]}))
    for i in range(m["steps"]): out += [(t, {"step": 1}), (t + 5000, {"step": 0})]; t += m["period_us"] * 1000
    return out
