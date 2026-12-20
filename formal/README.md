# Formal proofs (SymbiYosys)

Plan step B8 ("formal + gate-level"). The assertions sit in the RTL inside
`ifdef FORMAL_ENGINE`, `ifdef FORMAL_CLUSTER` and `ifdef FORMAL` blocks, so the chip
itself is unchanged: synthesis, the testbenches and the TT flow never define those macros.
Run everything with `cd formal && make` (needs sby, yosys, yices, bitwuzla and abc, for
example from the OSS CAD Suite). CI runs the same in `.github/workflows/formal.yaml`.

| # | Property | File | Kind |
|---|---|---|---|
| P1 | **Round trip.** On the chip's 4-engine cluster with its shared program memory (fixed turns, FL = 5), engine 0 runs `asm/programs/uart.pasm` as talker and engine 1 as listener. For every byte value (0-255) and every bit time from 9 to 13 cycles (P0 = 4 to 8), the listener stores exactly the byte sent and neither engine raises an error. | `roundtrip.sby`, `fv_roundtrip.v` | bounded, 160 cycles (one full frame at the slowest bit time) |
| P2 | **No bus fights.** Once a row is driven, every lane the other party owns in that row is released; a MON engine never drives; an open-drain lane never drives high. | `engine.sby`, engine block | unbounded (k-induction), any program |
| P3 | **One driver per pad.** Each uio pad is driven only when an engine mapped to it drives that lane; sniff and loopback engines never move a pad; engines sharing a pad combine as a wired-AND (any engine pulling low wins, the pad is driven high only when none pulls low), so no two engines can short each other. | `top.sby`, top block | unbounded, any host traffic, any program |
| P4 | **Clean reset and stop.** During reset and whenever no engine ran last cycle, every pad is released; registers come out of reset with every engine stopped; a stopped engine has its lanes released, state FETCH and nothing latched. | `top.sby`, `engine.sby` | unbounded |
| P5 | **Row timing and watchdog.** A fetch takes exactly FL cycles, an EXEC never runs past its duration, and a SYNC wait never outlives the watchdog. | `engine.sby` | unbounded |
| P6 | **Shared-memory fetch turns.** The turn counter only names real engines, and an engine whose pc held still for NENG + 1 cycles (one fetch) sees exactly the row stored at its pc, whatever the other engines do. Here the engines are replaced by free outputs (`engine_free.v`), so it holds for any pc sequence. With a window one cycle shorter the proof fails, so FL = NENG + 1 is exactly what is needed. | `cluster.sby`, cluster block | unbounded |
| P7 | **FIFO order.** A byte written to a TX or RX slot stays unchanged until it is popped, writes into a full FIFO change nothing, and a slot is live exactly when it lies between the read and write pointers. Counts never exceed the depth (16 bytes, the chip's `FIFO_AW = 4`; every harness uses the chip's depth). | `engine.sby` | unbounded |
| P8 | **Readback only when asked.** With row bit 40 (`rb`) clear, a row whose lanes are all the engine's own (or unused) can never fault it, whatever the pins do: the pre-readback behaviour. With `rb` set, an owned lane released high that reads low is always flagged. | `engine.sby`, engine block | unbounded, any program |
| P9 | **Lane offset.** With offset k, an engine's lane i reads pad lane (i + k) mod 4 of its pin mode's group (every mode), and P3 above is stated with the same rotation, so the wired-AND rule holds for every offset. | `top.sby`, top block | unbounded |
| P10 | **SPI round trip, both directions.** The 4-engine cluster runs `spi_mode0.pasm`: engine 0 controller, engine 1 peripheral, engine 2 sniffer, on one bus. For every pair of bytes (controller sends a, peripheral sends b: all 65,536 pairs) and every period P0 = 4 to 6 (SCK 3.3 to 2.7 MHz at 60 MHz), no engine raises an error, the controller stores b, the peripheral stores a and the sniffer's first byte is a. | `spi.sby`, `fv_spi.v` | bounded, 250 cycles (the slowest case finishes at cycle 225) |
| P11 | **I2C round trip.** `i2c_write.pasm` on open-drain SCL and SDA: engine 0 controller, engine 1 target, engine 2 sniffer. For any address byte x and data byte y and P0 = 4 or 5: START, both bytes, each ACKed by the target, STOP, with no engine raising an error (the controller and the sniffer check every ACK and the framing); the target and the sniffer each store exactly x then y and nothing else; the controller counts one frame. | `i2c.sby`, `fv_i2c.v` | bounded, 680 cycles (slowest case finishes at cycle 623) |
| P12 | **Interposer round trip (idea 3).** All four engines run the one `uart.pasm` image: engine 0 talks to engine 1 on one line, the bridge passes engine 1's byte through the edit rule to engine 2, which talks to engine 3 on a second line. For every byte d, every edit rule (match, mask, replacement, on or off) and P0 = 4 to 6, no engine raises an error and engine 3 receives exactly the rule's output (the replacement if the rule is on and the byte matches under the mask, else d), with the edit count 1 or 0 to match. | `interposer.sby`, `fv_interposer.v` | bounded, 280 cycles (slowest case finishes at cycle 230) |
| P13 | **USB bit stuffing (Dec 20).** With stuffing on (register 15 bit 4), the engine's count of data 1s never passes six; in a stuff slot the owner drives a transition on every NRZI lane of the row; a stuff slot moves no FIFO byte. | `engine.sby`, engine block | unbounded, any program |
| P14 | **Identify is never confidently wrong: the chip half (Dec 20).** The cluster runs the exact image `driver/identify.py` loads for scoring (`identify.mem`, written from the driver by `gen_identify_mem.py`; `make` checks it is current), the true listener set up as identify sets it up (role MON). "Ready" means the listener has sat on the row that waits for a frame to begin for at least 6 cycles. A free source sends one frame of the true protocol, any data, starting on any of the 4 cycles from readiness on (one per phase of the fetch turns; waiting longer changes nothing that matters, as the waiting row only counts toward a watchdog that is off there). During the frame the true listener never raises an error and never drives; by the end it has counted the frame; and it is ready again in time for the next one. That is the induction step for any number of frames (the step from one frame to many is argued, not machine-checked). UART 8N1 and 8E1 at bit times 9-11 cycles (P0 = 4-6), any byte, with at least 16 idle cycles after each stop bit; SPI in all four modes, SCK half period 10-12 cycles, any byte, CS high at least the half period plus 16 cycles; I2C in four chained segments (START and a byte, a byte, a repeated START and a byte, STOP), any bytes, ACK or NACK, SCL low 40 and high 20 cycles, 36 around a repeated START, 60 cycles bus free after a STOP. Tie witnesses (must FAIL, and do): the listener of the other UART framing (8N1 against 8E1) decodes a frame cleanly, and both SPI clock phases decode the same frame cleanly, so the host cannot pick by error counts alone. | `identify.sby`, `fv_identify.v` | bounded, one frame or segment from any ready state (UART 190, SPI 250, I2C up to 740 cycles); any number of frames by induction |

Checks that the proofs bite (run by hand, Dec 18): a deliberately false assertion fails in
each file; the round trip fails when the expected byte is changed; P6 fails with a
mutated hold register, with a wrong expected row, and with a window one cycle short;
`roundtrip_reach` is expected to FAIL, which shows the byte does arrive inside the depth.
Dec 19: P8 fails when an owner is made to check its own lanes without `rb`; P9 fails when
the input rotation is turned the wrong way.
P10 and P11 fail when an engine sends bit 6 in place of bit 7; P12 fails when the bridge
skips the edit rule. Each of P10-P12 has a `reach` task that must FAIL: it shows the bytes
really arrive inside the depth, in the slowest case.

Dec 20: P7 found two real bugs in the first USB version: a row with a hard CRC error, and a
row whose extra `sta` store overflowed the RX FIFO while it also loaded a byte, changed the
FIFO counts without moving the pointers. A hard CRC error, an overflow and a stuff slot now
cancel the row's FIFO operations, and P7 passes. P8 now leaves out NRZI lanes in a stuff
slot (the lane carries the stuffed transition there, not its constant). A cover for a stuff
slot is past the cover depth (six bit rows first); `test_usb_ls_*` and the selfcheck reach it.

Dec 20, P14 (identify): the host half of "never confidently wrong" is the decision rule in
`driver/identify.py` (`decide()`): it names a guess with high or medium confidence only if
no other clean guess explains as many active pads, and reports a tie as ambiguous. With P14
(the true listener never errs) that means a wrong guess is never named confidently when the
true guess was among those run and saw a frame. `test_identify_decide` checks the rule and
the early stop of the rounds on every UART case and 30,000 random ones. P14 bites: giving
the true UART listener a period one cycle too long, or letting a frame start before the
listener is ready (W = 0), makes the UART task fail (the frame is not counted). What P14
found: at these top speeds the UART listener needs about 11-16 idle cycles after a stop
bit before it can catch the next start bit (back-to-back frames at 9-11 cycles a bit are
missed); the SPI listener needs CS high a little longer than half an SCK period; and
`i2c_sniff.pasm` takes a repeated START for a data bit if SCL stays high less than about
25 cycles after SDA falls (I2C asks 36 at 400 kHz, so 400 kHz is fine, 1 MHz Fast-mode
Plus is not). The first P14 version proved two whole frames per run and took hours; the
one-frame form with the readiness check is the same claim for any number of frames and
runs in minutes per task.

Per-program checks (Dec 20, `prove_program.py`, not part of `make` or CI): for one pasm
program, three bounded checks on the cluster with that program in memory: `free` (any
pins and host: only declared lanes are driven, MON never drives), `pair` (A, B and MON on
one bus: no error, round trip both ways, nothing extra stored, every transfer ends by a
set cycle) and `reach` (must fail: the transfer completes). `make programs` runs every
example; `make bad-programs` runs `bad_programs/*.pasm`, which must each fail. See
"Checking a program before it runs" in the top README for results.

Assumptions: host registers (role, periods, polarity masks, watchdog) stay constant while
an engine runs, as the register map intends. The open-drain mask is left free every cycle:
the first proof run with it free found that a mask written while a lane was driven high kept
the lane high until its next drive. The engine now gates its drive enable with
`~(od & lv)` (one gate per lane), and P2 passes with the mask free. Removing that gate makes
`engine_prove` fail again at the open-drain assertion (checked Dec 18).
