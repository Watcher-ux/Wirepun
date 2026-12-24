# Two more checks to rerun

Neither is part of the chip or of the GitHub workflows. I run them by hand, because they take minutes on every core. Both only read the repo and write to a temporary folder.

| | Command | What should come out |
|---|---|---|
| Model against chip | `python3 crosscheck/model/compare.py` | 22 example programs and 15,000 random ones, 0 mismatches |
| Can that fail? | `python3 crosscheck/model/faults.py` | 28 faults planted, 0 not caught |
| Every USB packet | `python3 crosscheck/usb_packets/check.py` | `usb_ls: PASS` and `usb_token: PASS`, 16,777,216 packets each |
| Can that fail? | `python3 crosscheck/usb_packets/check.py --controls` | all as they should be |

On four cores the first and the third take about 7 and 9 minutes, the other two about two and one. You need Python 3 and Icarus Verilog. The USB check also needs g++ and yosys (the OSS CAD Suite has yosys).

## A second model of the engine

`model/` is the engine again, in Python, written from [ISA.md](../ISA.md) and not from the Verilog. `compare.py` runs the same program on both and compares them after every clock: the pads, the loopback bus, the row number, the error and frame counts, the first-error record, the FIFO levels, and at the end every received byte.

It runs the example programs as talker, listener and checker, and then random programs: made-up rows, example programs with random bytes and bit times, bytes going round through the bridge, and engines listening to random signals. This is how the two CRC bugs in [docs/verification.md](../docs/verification.md#bugs-the-checks-found) were found, after every test and proof had passed.

It is a search, not a proof. It also has blind spots:

* **Where ISA.md left something open, the model follows the chip.** My first version guessed at the points below. After comparing, I looked at the Verilog and made the model do the same. On these points the model can't tell you that the chip is right, only what it does. The numbers match the `[gap N]` marks in the code.
* **The host's SPI port is bypassed.** Host bytes go straight onto the chip's internal bus. `test/test.py` tests the port.
* **No gate-level netlist, no pad delays.** `test/` runs on the netlist.

| Gap | What the chip does |
|---|---|
| 1 | A timeout comes on the `wdt`-th clock without an edge. |
| 2 | With `obs=track`, an edge on the row's first clock is ignored, and one on the sample clock restarts the row. |
| 3 | An NRZI 0 is a change from the last level this engine drove itself, which after a turnaround may not be the level on the wire. The example programs start a packet with constants. |
| 4 | A row with `st.A` or `st.B` ignores `sta`. |
| 5 | `crcchk` compares at the end of the row. With `soft`, it sets the flag after that row's own `jf` or `jnf` was decided. |
| 6 | A row with `crc` feeds the CRC only if it also has `shift`, or is a `crcout` row. |
| 7 | The count of 1s for bit stuffing starts over on any NRZI row that moves no data bit. |

Start reading at `engine.py`: `clock()`, then `clock_exec()`, `sample()` and `end_of_row()`. `rows.py` turns a 48-bit row into named fields, `fetch.py` is the program memory with its prefetch, `chip.py` puts four engines on shared wires, and `scenarios.py` sets up the example programs. `selftest.py` runs the model alone. The rest is the machinery that drives the Verilog and cuts a mismatch down to its smallest program.

## Every USB packet

`formal/prove_program.py` checks that both ends of a program agree for every byte value. For `usb_ls` and `usb_token` the solver takes hours to days, so `usb_packets/check.py` does that one check another way. It takes the same harness, with the same assertions and the same number of clocks, turns it and the chip's Verilog into a list of gates with yosys, and runs that list for every packet: 3 free bytes, 512 packets at a time.

* **What it changes in the harness:** the packet becomes an input, and the values that the harness assumes are filled in. It stops with an error if the harness no longer looks as expected.
* **Start-up:** registers without a reset value are carried as "unknown". An assertion that might be broken counts as broken, so a pass holds whatever they start as.
* **What backs it:** `allpackets.cc` is a small program written for this, not a standard tool. `--controls` breaks the harness on purpose in five ways and runs 512 packets of each in Icarus Verilog too. Both must fail exactly the same packets.
* **What it doesn't cover:** the other two checks of `prove_program.py` (`free` and `reach`) still use the solver. This one looks at stored bytes and raised errors, so it would not notice if the CRC check never ran. The pin tests with damaged packets cover that.
