# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""UART with protoemu from the demo board's RP2350.

Copy driver/protoemu.py, driver/programs.py and this file to the board, then run
uart_demo.main() in the REPL. Two demos, both using the one uart.pasm image:

loopback(): no wiring. Engine 0 (role A) talks, engine 1 (role B) listens and engine 2
  (MON) checks, all on the chip's internal bus (pin mode 3, also on uo_out[7:4]).
  Bytes pushed into engine 0 come back out of engine 1.

uart_pins(): a real UART on the uio pads, e.g. to a USB-serial adapter.
  TX: engine 3 talks on uio[5] (own nibble uio[7:4], lane offset 1 moves lane 0 to pad 5).
  RX: engine 0 listens on uio[0] (own nibble uio[3:0]).
  Wire adapter RX to uio[5], adapter TX to uio[0], and GND. 8N1, LSB first.
  The chip's RX FIFO holds 16 bytes and read_all() empties it in two SPI transfers, so a
  burst of up to 16 bytes arrives safely at any baud; for a long, continuous stream the
  limit is the host. main() uses the PIO host path (PIOPins) and 115200 on the pins, or
  9600 if it has to bit-bang (estimates in docs/driver.md; not measured on a board yet).

Both functions take the clock the chip runs at, and a sleep_us function, so the same
code runs in the cocotb testbench (test/test.py) and on the board.
"""
from protoemu import ProtoEmu, PIN_LOOPBACK, PIN_OWN, period_for_baud
from programs import PROGRAMS


def _bit_us(baud):
    return 1000000 / baud


def loopback(pe, clock_hz, sleep_us, baud=115200, data=b"protoemu"):
    """Round trip through engines 0 -> 1 with a MON on the bus. Returns (bytes back, status)."""
    pe.stop_all()
    pe.check_id()
    uart = PROGRAMS["uart"]
    pe.load(uart, 0)
    p0 = period_for_baud(clock_hz, baud)
    pe.setup_engine(1, uart, 0, "B", p0, pin_mode=PIN_LOOPBACK, run=False)
    pe.setup_engine(2, uart, 0, "MON", p0, pin_mode=PIN_LOOPBACK, run=False)
    pe.setup_engine(0, uart, 0, "A", p0, pin_mode=PIN_LOOPBACK, run=False)
    pe.start(0b0111)                       # all three start on the same clock
    got, mon = [], []
    data = list(data)
    step = pe.fifo_depth                   # one FIFO's worth at a time (16 bytes)
    for i in range(0, len(data), step):
        chunk = data[i:i + step]
        pe.push(0, chunk)
        sleep_us(int(12 * len(chunk) * _bit_us(baud)) + 20)
        got += pe.read_all(1)
        mon += pe.read_all(2)
    st = [pe.status(e) for e in range(3)]
    pe.stop_all()
    return got, mon, st


def uart_pins(pe, clock_hz, sleep_us, baud=115200, send=b"hello", rx_wait_us=0):
    """Send `send` out of uio[5]; return what arrived on uio[0] while waiting."""
    pe.stop_all()
    pe.check_id()
    uart = PROGRAMS["uart"]
    pe.load(uart, 0)
    p0 = period_for_baud(clock_hz, baud)
    pe.setup_engine(3, uart, 0, "A", p0, pin_mode=PIN_OWN, lane_offset=1)   # TX on uio[5]
    pe.setup_engine(0, uart, 0, "B", p0, pin_mode=PIN_OWN)                  # RX on uio[0]
    send = list(send)
    step = pe.fifo_depth
    for i in range(0, len(send), step):
        chunk = send[i:i + step]
        pe.push(3, chunk)
        sleep_us(int(12 * len(chunk) * _bit_us(baud)) + 20)
    # poll the RX FIFO while waiting, well before it can fill (every depth - 2 byte times)
    got, waited, step = [], 0, int(10 * (pe.fifo_depth - 2) * _bit_us(baud)) + 1
    got += pe.read_all(0)
    while waited < rx_wait_us:
        sleep_us(step)
        waited += step
        got += pe.read_all(0)
    return got, pe.status(0), pe.status(3)


def main(clock_hz=50000000, baud=115200, pin_baud=None, fast=True):
    """On the demo board (TT SDK MicroPython). Untested on real hardware so far.
    fast=True drives the host SPI with a PIO state machine (PIOPins) and falls back to
    bit-banging (TTPins) if that can't start; pin_baud defaults to 115200 with PIO and
    9600 when bit-banging (see docs/driver.md: estimated sustained rates)."""
    import time
    from ttboard.demoboard import DemoBoard
    from protoemu import TTPins, PIOPins
    tt = DemoBoard.get()
    tt.shuttle.tt_um_watcher_protoemu_b.enable()
    tt.clock_project_PWM(clock_hz)
    clock_hz = getattr(tt, "auto_clocking_freq", clock_hz) or clock_hz   # what the PWM really gives
    tt.reset_project(True)
    time.sleep_ms(1)
    tt.reset_project(False)
    pins, how = None, "bit-banged"
    if fast:
        try:
            pins, how = PIOPins.from_ttboard(tt, clock_hz), "PIO"
        except Exception as e:                 # no rp2 module, or the SDK pins differ
            print("PIO host path unavailable (%s), bit-banging instead" % e)
    if pins is None:
        pins = TTPins(tt)
    if pin_baud is None:
        pin_baud = 115200 if how == "PIO" else 9600
    pe = ProtoEmu(pins)
    print("chip id 0x%02x, clock %d Hz, host SPI %s" % (pe.chip_id(), clock_hz, how))
    got, mon, st = loopback(pe, clock_hz, time.sleep_us, baud)
    print("loopback:", bytes(got), "MON saw", bytes(mon),
          "errors", [s["err_count"] for s in st])
    got, s0, s3 = uart_pins(pe, clock_hz, time.sleep_us, pin_baud, b"hello from protoemu\r\n",
                            rx_wait_us=5000000)
    print("sent on uio[5] at %d baud; received on uio[0] in 5 s:" % pin_baud, bytes(got),
          "errors", s0["err_count"])
