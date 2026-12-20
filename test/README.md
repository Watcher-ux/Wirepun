# Tests for protoemu lab-b

Two testbenches, both run in CI (`.github/workflows/test.yaml`):

* **`tb_selfcheck.v`**, pure Verilog and self-checking: `make selfcheck`. Round trips for every
  example program with independent reference devices written in Verilog (UART, SPI modes 0-3,
  I2C targets and controllers, PS/2, NRZI and USB low-speed decoders), broken waveforms, the
  single-row lemmas, ideas 2 and 3, and the SRAM build checked against a flip-flop twin on
  every clock edge. It stops at the first wrong byte and prints `SELFCHECK PASS` at the end.
* **`test.py`** (cocotb, with `tb.v`): `make`. Everything through the chip's pins only, as the
  demo board would see it: the host SPI, the MicroPython driver and examples running
  unchanged against the RTL, the identify helper, the interposer, the USB helpers, and random
  programs compared cycle by cycle with `isa_ref.py` (`RANDOM_PROGRAMS=n make`, default 10).
  The gds workflow runs the same tests on the gate-level netlist (`gl_test`).

Waveforms: `gtkwave tb.fst tb.gtkw` after `make`.
