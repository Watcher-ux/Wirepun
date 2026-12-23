# Formal proofs (SymbiYosys)

The assertions sit in the RTL inside
`ifdef FORMAL_ENGINE`, `ifdef FORMAL_CLUSTER` and `ifdef FORMAL` blocks, so the chip
itself is unchanged: synthesis, the testbenches and the TT flow never define those macros.
Run everything with `cd formal && make` (needs sby, yosys, yices, bitwuzla and abc, for
example from the OSS CAD Suite). CI runs the same in `.github/workflows/formal.yaml`.

| # | Property | File | Kind |
|---|---|---|---|
| P1 | **Round trip.** On the chip's 4-engine core with its two program memories and prefetch, engine 0 runs `asm/programs/uart.pasm` as talker and engine 1 as listener. For every byte value (0-255) and P0 = 4 to 8, the listener stores exactly the byte sent and neither engine raises an error. | `roundtrip.sby`, `fv_roundtrip.v` | bounded, 160 cycles |
| P2 | **No bus fights.** Once a row is driven, every lane the other party owns in that row is released; a MON engine never drives; an open-drain lane never drives high. | `engine.sby`, engine block | unbounded (k-induction), any program |
| P3 | **One driver per pad.** Each uio pad is driven only when an engine mapped to it drives that lane; sniff and loopback engines never move a pad; engines sharing a pad combine as a wired-AND (any engine pulling low wins, the pad is driven high only when none pulls low), so no two engines can short each other. | `top.sby`, top block | unbounded, any host traffic, any program |
| P4 | **Clean reset and stop.** During reset and whenever no engine ran last cycle, every pad is released; registers come out of reset with every engine stopped; a stopped engine has its lanes released, state FETCH and nothing latched. | `top.sby`, `engine.sby` | unbounded |
| P5 | **Row timing and watchdog.** A fetch waits at most for a conditional row's second successor (under 2 FL - 1 = 5 cycles), an EXEC never runs past its duration, and a SYNC wait never outlives the watchdog. | `engine.sby` | unbounded |
| P6 | **Shared-memory fetch turns.** The turn counter only names real engines, and an engine whose address held still for one full round of turns (NENG + 1 = 3 cycles with 2 engines per memory) sees exactly the row stored there, whatever the other engine does. Here the engines are replaced by free outputs (`engine_free.v`), so it holds for any address sequence. With a window one cycle shorter the proof fails. | `cluster.sby`, cluster block | unbounded |
| P7 | **FIFO order.** A byte written to a TX or RX slot stays unchanged until it is popped, writes into a full FIFO change nothing, and a slot is live exactly when it lies between the read and write pointers. Counts never exceed the depth (16 bytes, the chip's `FIFO_AW = 4`; every harness uses the chip's depth). | `engine.sby` | unbounded |
| P8 | **Readback only when asked.** With row bit 40 (`rb`) clear, a row whose lanes are all the engine's own (or unused) can never fault it, whatever the pins do: the pre-readback behaviour. With `rb` set, an owned lane released high that reads low is always flagged. | `engine.sby`, engine block | unbounded, any program |
| P9 | **Lane offset.** With offset k, an engine's lane i reads pad lane (i + k) mod 4 of its pin mode's group (every mode), and P3 above is stated with the same rotation, so the wired-AND rule holds for every offset. | `top.sby`, top block | unbounded |
| P10 | **SPI round trip, both directions.** The 4-engine core runs `spi_mode0.pasm`: engine 0 controller, engine 1 peripheral, engine 2 sniffer, on one bus. For every pair of bytes (controller sends a, peripheral sends b: all 65,536 pairs) and every period P0 = 4 to 6, no engine raises an error, the controller stores b, the peripheral stores a and the sniffer's first byte is a. | `spi.sby`, `fv_spi.v` | bounded, 250 cycles |
| P11 | **I2C round trip.** `i2c_write.pasm` on open-drain SCL and SDA: engine 0 controller, engine 1 target, engine 2 sniffer. For any address byte x and data byte y and P0 = 4 or 5: START, both bytes, each ACKed by the target, STOP, with no engine raising an error (the controller and the sniffer check every ACK and the framing); the target and the sniffer each store exactly x then y and nothing else; the controller counts one frame. | `i2c.sby`, `fv_i2c.v` | bounded, 680 cycles |
| P12 | **Interposer round trip (idea 3).** All four engines run the one `uart.pasm` image: engine 0 talks to engine 1 on one line, the bridge passes engine 1's byte through the edit rule to engine 2, which talks to engine 3 on a second line. For every byte d, every edit rule (match, mask, replacement, on or off) and P0 = 4 to 6, no engine raises an error and engine 3 receives exactly the rule's output (the replacement if the rule is on and the byte matches under the mask, else d), with the edit count 1 or 0 to match. Checked for both crossings between the two blocks (1 -> 2, and 3 -> 0 in the `x30` tasks). | `interposer.sby`, `fv_interposer.v` | bounded, 280 cycles |
| P13 | **USB bit stuffing.** With stuffing on (register 15 bit 4), the engine's count of data 1s never passes six; in a stuff slot the owner drives a transition on every NRZI lane of the row; a stuff slot moves no FIFO byte. | `engine.sby`, engine block | unbounded, any program |
| P14 | **Identify is never confidently wrong: the chip half.** The core runs the exact image `driver/identify.py` loads for scoring (`identify.mem`, written from the driver by `gen_identify_mem.py`; `make` checks it is current), with the true listener set up as identify sets it up (role MON). "Ready" means the listener has sat on the row that waits for a frame. A free source sends one frame of the true protocol, any data, starting on any of the 4 cycles from readiness on. The true listener never raises an error and never drives, it has counted the frame by the end, and it is ready again in time for the next one. The step from one frame to many is argued, not machine-checked. UART 8N1 and 8E1 at P0 = 5 to 7 (6 to 8 clocks a bit), any byte, 2 idle cycles after each stop bit; SPI in all four modes, any byte; I2C in four chained segments (START and a byte, a byte, a repeated START and a byte, STOP), any bytes, ACK or NACK, SCL low 40 and high 20 cycles, 10 around a repeated START, 60 cycles bus free after a STOP. Tie witnesses (must FAIL, and do): the listener of the other UART framing decodes a frame cleanly, and both SPI clock phases decode the same frame cleanly, so the host cannot pick by error counts alone. | `identify.sby`, `fv_identify.v` | bounded, one frame or segment from any ready state (UART 190, SPI 250, I2C up to 740 cycles) |
| P15 | **Two messages on one wire.** Two talkers written by `fit/fit.py` send at the same moment on one shared wire, and two listeners run the ordinary example programs. For every byte value, each listener stores exactly the bytes sent to it, no engine raises an error, and by the end everything has arrived. Three pairs: two UARTs at a speed ratio of 2:1 on a single wire, UART beside an I2C write with ACKs, UART beside SPI in both directions. The harness and the images are written by `fit/prove.py --formal`; `make` checks they are current. | `onewire.sby`, `fv_onewire_*.v` | bounded, one round (up to 3,314 cycles) |

`make` runs 37 tasks. 18 must PASS. 19 must FAIL: the `*_reach` tasks show that the transfer
really finishes inside the depth, the `*_tie` tasks are the witnesses described in P14, and the
`*_slow` tasks run the second talker of P15 25% slow.

## Do the proofs bite?

Changes made on purpose, by hand, while the proofs were written. Each one made the proof fail:

* P1, P10, P11: the expected byte changed; an engine sending bit 6 in place of bit 7.
* P2: the gate `~(od & lv)` on the drive enable removed.
* P6: a mutated hold register, a wrong expected row, a window one cycle short.
* P8: an owner made to check its own lanes without `rb`. P9: the input rotation turned the wrong way.
* P12: the bridge skipping the edit rule.
* P14: a listener period one cycle too long; a frame allowed to start before the listener is ready.

## What they found

* **P7, two FIFO bugs in the first USB version.** A row with a hard CRC error, and a row whose extra
  `sta` store overflowed the RX FIFO while it also loaded a byte, changed the FIFO counts without
  moving the pointers. A hard CRC error, an overflow and a stuff slot now cancel the row's FIFO
  operations.
* **P2, a lane that stayed high.** An open-drain mask written while a lane was driven high kept the
  lane high until its next drive. The engine now gates its drive enable with `~(od & lv)`.
* **P14, the sniffer's real limit.** `i2c_sniff.pasm` needs SCL high for 10 cycles around a repeated
  START; at 9 the check fails. The check also asserts that the sniffer passes through its
  repeated-START row, because a pulse too short to see at all would otherwise pass.

## The host half of identify

P14 says the true listener never errs. `decide()` in `driver/identify.py` names a guess with high or
medium confidence only if no other clean guess explains as many active pads, and reports a tie as
ambiguous. Together: a wrong guess is never named confidently when the true guess was among those run
and saw a frame. `test_identify_decide` checks the rule on every UART case and 30,000 random ones.

## Per-program checks

`prove_program.py` is not part of `make` or the GitHub workflow, because the longest programs take
hours. For one program it runs `free`, `pair` and `reach` on the core with that program in memory.
`make programs` runs every example, and `make bad-programs` runs `bad_programs/*.pasm`, which must each
fail. [docs/verification.md](../docs/verification.md) has the method and the results.
`equiv_program.py` checks an optimized program (`asm/popt.py`) against its original.

## Assumptions

Host registers (role, periods, polarity masks, watchdog) stay constant while
an engine runs, as the register map intends. The open-drain mask is left free every cycle.
