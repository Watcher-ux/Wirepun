# Verification

Four layers, each checking something the others can't.

| Layer | Runs on | Where |
|---|---|---|
| **Pin tests** (cocotb): the chip as the demo board sees it | the final chip, RTL and gate level | `test/test.py`, `test/test_fit.py`, GitHub `test` and `gds` (`gl_test`) |
| **Self-check** (pure Verilog): engines against independent reference devices | the final core, then the same engine with one shared memory and no prefetch | `test/tb_selfcheck.v`, GitHub `test` |
| **Proofs** (SymbiYosys): properties for any input | the final engine, core and top | `formal/`, GitHub `formal` |
| **Per-program proofs**: each example program on the RTL | the final core | `formal/prove_program.py`, run by hand |

The self-check runs on two setups so that no result depends on one memory layout: rows last P + 1 clocks on the final core, and P + 5 with one shared memory.

## What covers each feature

PINS is `test/test.py`, PINS2 is `test/test_fit.py`, SELF is `make selfcheck`, P1 to P15 are the proofs in [formal/README.md](../formal/README.md), PROG is the per-program proof.

| Feature | Covered by |
|---|---|
| Host SPI, registers, ID | PINS `test_id_and_registers`; P3, P4 |
| UART 8N1 | PINS `test_uart_loopback_round_trip`; SELF; P1; PROG |
| UART 8E1 | SELF; PROG; parity rows also in PINS `test_ps2_both_directions_on_pins` |
| SPI modes 0-3, full duplex | PINS `test_spi_loopback_full_duplex`, `test_two_protocols_on_pins`; SELF (independent sniffer and controller); P10 (mode 0); PROG |
| I2C write | SELF; P11; PROG |
| I2C register read, target clock stretching | PINS `test_i2c_read_and_target_stretch_on_pins`; SELF; PROG |
| I2C clock stretching seen by the controller | SELF; PROG |
| Arbitration, readback | PINS `test_pad_collision_low_wins_readback`; SELF; P3, P8; PROG |
| PS/2, both directions | PINS `test_ps2_both_directions_on_pins`; SELF; PROG |
| NRZI pair | PINS `test_nrzi_usb_pair`; SELF; PROG |
| USB low speed: stuffing, CRC16, CRC5 | PINS `test_usb_ls_*`, `test_usb_token_crc5_on_chip`; SELF; P13; PROG |
| Tracking a clock mismatch (`obs=track`) | SELF (±4% on a 64-bit stream); PINS USB receiver at 3% |
| Program memories, write guard | PINS `test_shared_sram_high_rows_and_write_guard`; P6 |
| Row timing, watchdog | PINS random programs; P5 |
| FIFOs, 16 bytes | PINS `test_fifo_16_deep_with_levels`; P7 |
| Lane offset | PINS `test_lane_offset_one_binary_full_duplex`; P9 |
| Identify | PINS `test_identify_*`; P14 |
| Bridge and edit rule | PINS `test_interposer_*`; SELF; P12 |
| Two messages on one wire (`fit/`) | PINS2 `test_one_wire_two_baud_rates`, `test_uart_text_inside_i2c_writes`; P15; `fit/fit.py --table`, `fit/prove.py` and `fit/sigrok_check.py`, run by hand |
| Board driver, on-board assembler | PINS `test_driver_*`, `test_onboard_assembler_*` |
| `ISA.md` matches the chip | PINS `test_random_programs_match_isa_reference` |

## Results

GitHub, commit 04d437d, Dec 23, 2026. Only documents changed after it.

* `test`: self-check passes on both setups, 34 of 34 pin tests pass.
* `gds`: layout done, 64.9% used, LVS clean, routing DRC clean, no antenna violations, no setup or hold violations at 60 MHz, slow corner good for 75.8 MHz; precheck passes; 34 of 34 pin tests pass on the gate-level netlist.
* `formal`: 37 tasks. 18 must pass and do. 19 must fail and do: they show that a transfer really finishes inside the check, that a tie between two guesses is possible, or that a wrong talker speed is caught.

Warnings that remain in the layout: max-slew and max-capacitance violations. The power-grid warnings before the SRAM hookup step are expected, because the flow checks the grid before that step connects the macros.

## Checking a program before it runs

`python3 formal/prove_program.py asm/programs/uart.pasm` assembles the program and runs three checks of it on the chip's RTL, with one engine per role:

* **free:** every engine gets its own free pins and a free host. No engine ever drives a lane the program did not declare, and MON never drives.
* **pair:** A and B share a pulled-up bus with MON listening, and the host sends bytes of any value. No engine raises an error, B stores exactly A's bytes in order and A exactly B's, and every transfer has ended by a set cycle.
* **reach:** must fail, which shows the transfer really completes inside the check.

**The full-packet check.** For `usb_ls` and `usb_token` the solver takes hours to days, so their pair check ran a different way: the same harness, with the same assertions and the same number of clocks, was simulated for all 16,777,216 packets (3 free bytes). Registers without a reset value are carried as unknown, and an assertion that might be broken counts as broken. The simulator is a short program written for this, not a standard tool ([`crosscheck/usb_packets/`](../crosscheck/README.md#every-usb-packet)). What backs it: with a deadline that is too short, a lane set up wrong or a program row wiped, it reports failures, and on 512 packets it fails exactly the ones that Icarus Verilog fails. Neither way shows that the CRC check itself runs; the pin tests with damaged packets do.

A program sets what it needs (bytes per side, periods, USB settings) in a `; prove: ...` comment. The checks are bounded, one transfer at short bit times. A bit lasts P0 + 1 clocks.

All 22 programs pass on the chip with both bug fixes (run on commit 2664ffa, Dec 23, 2026, same chip code and program rows). Each of them passes free and pair, and fails reach as it must. The solver (SymbiYosys) did everything except the pair check of `usb_ls` and `usb_token`.

| Programs | Roles | Host bytes (A, B) | P0 | Result |
|---|---|---|---|---|
| uart, uart_8e1, uart_full, uart_l1 | A, B, MON | 1, 0 | 4-6 | pass |
| spi_mode0, spi_mode1 | A, B, MON | 1, 1 | 4-6 | pass |
| spi_mosi, spi_mosi1 | A, MON | 0, 0 | 4-6 | pass |
| stream, stream_full | A, B, MON | 2, 0 | 4-6 | pass |
| arb | A, B, MON | 1, 0 | 4-6 | pass |
| i2c_write | A, B, MON | 2, 0 | 4-5 | pass |
| i2c_read, i2c_read_cs, i2c_read_ts | A, B, MON | 3, 2 | 4 | pass |
| i2c_sniff, i2c_stretch | A, B, MON | 0, 0 | 4-6 | pass |
| ps2_rx | A, B, MON | 1, 0 | 4-5 | pass |
| ps2_tx | A, B, MON | 1, 0 | 20 | pass |
| usb_nrzi | A, B, MON | 3, 0 | 4 | pass |
| usb_token | A, B, MON | 4, 0 (first byte fixed, the sync) | 4 | pass, pair by the full-packet check |
| usb_ls | A, B, MON | 4, 0 (first byte fixed, the sync) | 4 | pass, pair by the full-packet check |

`ps2_tx` is checked at P0 = 20 because at 4 to 6 the device sampled the host's bit before the host had changed it (found on an earlier build). Real PS/2 runs far slower than either.

`cd formal && make bad-programs` runs four deliberately broken programs. Each fails at the check it should: a stray drive on an undeclared lane, 7 data bits instead of 8, a receiver that stores after every bit, and a receiver that waits for an edge that never comes.

## Bugs the checks found

* **The USB CRC guarded the wrong wire.** A USB pair has two wires. The stored byte came from one and the CRC from the other, so noise on a single wire could leave a wrong byte in a packet counted as good. Every test and proof had passed, because none put noise on only one wire. A second model of the engine, written from `ISA.md` and compared on random programs ([`crosscheck/model/`](../crosscheck/README.md#a-second-model-of-the-engine)), found it. Now both use the same wire, and `test_usb_ls_noise_on_one_wire` covers it.
* **The CRC ran one bit late on some rows.** When a listener sampled on the last clock of its row, the CRC took the bit of the row before. No example program had such a row. The same comparison found it, and `test_crc_when_the_sample_is_the_last_clock` covers it. With both fixes, 15,000 of 15,000 random programs match the model on every clock.
* **FIFO bookkeeping in the first USB version.** A row with a hard CRC error, and a row whose extra store overflowed the FIFO, changed the counts without moving the pointers. P7 caught both.
* **A lane that stayed high.** If the host made a lane open-drain while it was driven high, it stayed high until its next drive. P2 found it, and one gate per lane fixed it.
* **A wrong timing limit.** A search script reported that the I2C sniffer needs 4 clocks around a repeated START. The formal run rejected it; the real limit is 10.
* **Confident wrong answers in identify.** UART 8N1 and 8E1 both fit when every byte has an odd number of 1s. That case is now reported as ambiguous.
