# Driving the chip from the demo board

`driver/protoemu.py` is a MicroPython driver for the RP2350 on the Tiny Tapeout demo board. It has been tested against the RTL and the gate-level netlist, with a pin object that drives the simulated pins. It has **not** been run on a real board yet: the TT SDK calls, the PIO timing and the wiring are untested.

## First run

Copy `driver/protoemu.py`, `driver/programs.py` and `driver/examples/uart_demo.py` to the board.

```
>>> import uart_demo
>>> uart_demo.main()          # project select, clock, reset, then two demos
```

* `loopback()` sends bytes from engine 0 to engine 1 on the internal bus, with engine 2 checking. No wiring.
* `uart_pins()` is a real UART: TX on `uio[5]`, RX on `uio[0]`. Connect a 3.3 V USB-serial adapter.

## The calls

| Call | What it does |
|---|---|
| `load(prog, base)` | writes a program at any start row and moves its jump targets |
| `setup_engine(eng, prog, base, role, p0, ...)` | role, periods, pin mode, lane offset, polarity, USB settings |
| `start(mask)` | starts several engines on the same clock |
| `push()`, `pop()`, `read_all()`, `write_all()` | move bytes through the FIFOs |
| `status(eng)` | row, counts, FIFO levels, and where the first error happened |
| `bridge()`, `edit_rule()`, `edit_count()` | the interposer |
| `probe()`, `probe_result()` | the edge probe |

A timed row lasts P + 1 clocks. For a UART, `period_for_baud(clock_hz, baud)` gives P0, for example 520 for 115,200 baud at 60 MHz.

## Writing a program on the board

`driver/programs.py` holds every example, already assembled. To write one on the board, copy `driver/pasm_mp.py` too. It is the same assembler, rewritten for MicroPython, and gives the same rows (`test_onboard_assembler_matches_pasm` checks every program and 2,000 random ones).

```
>>> import pasm_mp
>>> prog = pasm_mp.assemble_file("my_protocol.pasm")
>>> pe.load(prog, 0); pe.setup_engine(0, prog, 0, "A", 520)
```

## Host speed

Three pin objects plug into the same driver: `TTPins` bit-bangs through the SDK, `PIOPins` uses an RP2350 PIO state machine, and `SPIPins` uses a `machine.SPI` block. `uart_demo.main()` uses PIO and falls back to bit-banging. PIO and SPI run at up to clock / 8, the host port's limit.

Bursts of up to 16 bytes are safe at any baud, because the FIFO holds them. For long streams these are estimates, not measurements:

| Host path | 16 bytes read every | Sustained UART receive |
|---|---|---|
| `TTPins` | ~8.5 ms | ~19 kbaud, so the demo uses 9600 |
| `PIOPins` | ~0.4 ms | ~380 kbaud, so 115,200 has margin |

## Identify an unknown signal

Also copy `driver/identify.py` and `driver/examples/identify_demo.py`, and wire the unknown lines to `ui_in[4..7]`.

```
>>> import identify_demo
>>> identify_demo.main()
UART 8N1, about 115200 baud (measured 115385); line on ui_in[4]
23 clean frames, 0 errors; first bytes: 49 b7 a7 3c e1 8e 9c a2
confidence: high
```

1. **Survey.** The edge probe watches each pad in turn. The shortest gap between edges is one bit time (UART) or half a clock period (SPI, I2C).
2. **Listen.** Up to four guesses run at once, one per engine, as passive listeners: UART 8N1 and 8E1, SPI modes 0-3, and I2C. They only count clean frames and errors, so a slow host can't lose data. More guesses run in rounds.
3. **Decide.** A guess is clean when it has frames and no errors. Clean guesses are ranked by how many active lines they explain, then by frames. If another clean guess explains as many lines, the report says `ambiguous` and lists both.

Both SPI clock phases are always clean on the same traffic, so the phase comes from comparing their bytes. If the bytes fit both, the report says the phase is unknown.

### What it guarantees

The chip never reports a wrong guess as a clear winner, within this scope: one protocol on the pads, lines idle when the listeners start, and a measured bit time that is right. Two halves make this.

* **Proved on the RTL (P14):** the listener of the true protocol never logs an error, counts every frame, and is ready for the next one. The proof covers one frame from any ready state; the step to many frames is argued, not machine-checked.
* **Tested in Python (`test_identify_decide`):** given that, the decision rule never names another guess with high or medium confidence. This covers every UART case, 30,000 random ones, and the SPI phase rule on every byte pair.

It can still give no answer or an ambiguous one. Traffic without a single-bit pulse, such as only 00 bytes, gives a wrong bit time, and then the true guess is not among those run.

Limits: SPI with one byte per frame, MOSI only; UART 8N1 and 8E1; I2C up to 400 kHz. Lines must be in the order CS, SCK, MOSI or SCL, SDA on neighbouring pads.
