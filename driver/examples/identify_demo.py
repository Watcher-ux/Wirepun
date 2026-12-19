# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Identify an unknown signal with protoemu lab-b from the demo board's RP2350.

Copy driver/protoemu.py, driver/programs.py, driver/identify.py and this file to the
board, wire the unknown lines to ui_in[4..7] (and GND), then run identify_demo.main().

Wiring for the multi-line protocols, starting at any of the four pads:
  UART: the line on any pad
  SPI:  CS, SCK, MOSI on three pads in a row (for example ui_in[4], [5], [6])
  I2C:  SCL, SDA on two pads in a row (for example ui_in[4], [5]); the sniff pads only
        listen, so the bus keeps its own pull-ups
The RP2350 must not drive ui_in[4..7] itself: leave those pins as inputs in the TT SDK
and the demo board's DIP switches for them off. ProtoEmu only writes ui_in[0..2].

The chip does the work: its edge probe measures each line, then all four engines listen
at once as passive checkers with different guesses (UART 8N1/8E1 at the measured baud,
SPI mode 0, I2C) and count clean frames and errors. The board only reads the counters.
Untested on real hardware so far.
"""
from identify import identify, format_report


def run(pe, clock_hz, sleep_us, survey_us=20000):
    """One identification; returns the report dict and prints it."""
    rep = identify(pe, clock_hz, sleep_us, survey_us=survey_us)
    print(format_report(rep))
    return rep


def main(clock_hz=50000000):
    import time
    from ttboard.demoboard import DemoBoard
    from protoemu import ProtoEmu, TTPins
    tt = DemoBoard.get()
    tt.shuttle.tt_um_watcher_protoemu_b.enable()
    tt.clock_project_PWM(clock_hz)
    clock_hz = getattr(tt, "auto_clocking_freq", clock_hz) or clock_hz   # what the PWM really gives
    tt.reset_project(True)
    time.sleep_ms(1)
    tt.reset_project(False)
    pe = ProtoEmu(TTPins(tt))
    pe.check_id()
    print("chip id ok, clock %d Hz; listening on ui_in[4..7]" % clock_hz)
    return run(pe, clock_hz, time.sleep_us)
