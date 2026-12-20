![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# protoemu lab-b: shared image, edge tracking

Variant **B** of Ansh Choubey's entry for the Jane Street Protocol Emulator ASIC
competition (Tiny Tapeout, IHP, 8x4 tiles). The plans live in `protoemu-lab-a`;
lab-b and lab-c build two different versions of the same idea so they can be
compared on area, timing and what they can express.

## The idea (shared by both variants)

A program describes a protocol between two parties, **A** and **B**. Every lane
action in every row says which party drives it. An engine's role register (A, B
or MON) decides what it does with each row: the owner drives, the other side
checks constants and captures data at a defined instant, MON never drives. So
the same rows are a transmitter, a receiver and a protocol checker. See
`ISA.md` for the row format and timing rules.

## What lab-b chooses

| | lab-b (this repo) | lab-c |
|---|---|---|
| Row width | 48-bit SRAM word: 40 bits + readback bit (Dec 19) + 5 USB bits (Dec 20), 4 lanes | 48 bits, 6 lanes + readback bit |
| Engines | 4 | 4 |
| Program memory | **one shared image**: one IHP 256x48 SRAM (46 bits used), fixed turns | one IHP 256x48 SRAM per engine |
| Fetch | fixed turns, always NENG + 1 = 5 cycles per row with 4 engines | private port, always 2 cycles |
| Listener timing | **`obs=track`: re-centre on every edge (N14)** | same (ported to lab-c Dec 17) |
| Lane polarity | **per-lane polarity bit (N15): CPOL, inverted UART, active-high selects without new programs** | same (N15 in both) |
| Line coding | **NRZI data lanes (N16): USB-shaped packets on a differential pair, both ways** | same (ported to lab-c Dec 17) |
| Readback, arbitration, clock stretching | yes since Dec 19: row bit 40 (`rb`, a spare SRAM bit); arbitration (`arb`), clock stretching on both sides (`i2c_read_cs`, `i2c_read_ts`: an engine target holds SCL until the host gives it data) | yes |
| Engine-to-engine bridge (N17) + edit rule (idea 3) | yes (bridge ported from lab-c Dec 17) | yes |
| Edge probe (idea 2) | on any of the 16 input pins | on any of the 32 pads, internal nets too |
| Pins | fixed nibbles + modes (own, shared, sniff, loopback) + a per-engine lane offset (rotate 0-3, Dec 19): one program on any lane | per-lane pin map to any pad or internal net |
| Best at | one program serving talker and listener; long or drifting streams; least area | wide buses, I2C arbitration and clock stretching, unrelated programs per engine |

Why share: in a round trip, a self-test or a sniffer, both engines run the
same rows. One copy halves the program memory, which is the biggest block on
the die. Fixed turns keep every fetch at exactly NENG + 1 cycles, so timing is
deterministic.

Why track: a listener that only aligns on the frame start drifts by the clock
mismatch on every bit. Re-centring on each data edge removes the drift
whenever the data has edges. On a continuous 64-bit stream
(`asm/programs/stream.pasm`) the listener survives **±5.0%** clock mismatch with
`obs=track` against **±0.5%** with fixed timing (`test/tb_selfcheck.v`, ±4% check). UART is
no worse (start-bit alignment already limits a frame to 10 bits).

## Ansh's three ideas (Dec 17, minimum working versions)

1. **Programs that run both ways (talk, listen, check).** Every program is one
   shared image that all four engines run as talker, listener or checker. lab-b
   has `obs=track` (N14) and NRZI lanes (N16). Since Dec 19 a spare SRAM bit is a
   readback bit (`rb`): arbitration (`arb.pasm`), clock stretching seen by the
   controller (`i2c_stretch.pasm`), and an engine I2C target that stretches SCL until
   the host gives it data (`i2c_read_ts.pasm`).
2. **Several listeners at once to identify unknown signals.** Four engines
   listen to one pin together, each with its own guess (a baud rate, or UART vs
   SPI vs I2C). The edge probe (registers 0x77, 0xF8-0xFA) measures the
   shortest gap between edges on any input pin, which is one bit time. The guess
   with zero errors and full frames wins; the probe has to agree. Tests: a UART
   at a bit time the chip isn't told (41, 59, 92 cycles in `make selfcheck`, 47
   in `test_identify_unknown_baud`), and a UART, SPI or I2C stream told apart by
   three listeners at once (`make selfcheck`). From the board, one call does all of
   it: `driver/identify.py` surveys the four sniff pads with the probe, runs UART
   8N1/8E1, SPI and I2C guesses on all four engines at once and names the winner
   with its rate, lines and first bytes. `test_identify_{uart,spi,i2c}_through_host_pins`
   run it through the host pins only against a device the chip is told nothing about
   (SPI in all four modes, I2C with mixed writes and register reads).
3. **The interposer that tampers with traffic in flight.** The engine-to-engine
   bridge (register 0x7C, ported from lab-c) plus one edit rule: a bridged byte
   `d` with `(d & k) == (m & k)` leaves as `r` (registers 0x78 m, 0x79 k, 0x7A r,
   bit 7 of 0x7C on; 0xFB counts edits). Tests: 'A' becomes 'Z' between a UART
   in and a UART out, and a masked rule (any 0x3? becomes '#'), checked byte by
   byte (`make selfcheck`, `test_interposer_edit_rule` decodes the output pin).
   Dec 19, from programs only (no hardware change): UART both directions at once
   (bridges 0 -> 1 and 2 -> 3, all four engines; `uart_l1.pasm` puts the second pair on
   lane 1 so both pairs share the pads; `test_interposer_full_duplex_uart` and the
   selfcheck duplex test; since Dec 19 the lane offset does the same with one
   `uart.pasm` image, `test_lane_offset_one_binary_full_duplex`), and SPI controller -> target (`spi_mosi.pasm` listener ->
   bridge -> `spi_mode0.pasm` controller; `test_interposer_spi_one_way`). Limits: one
   edit rule for every bridge; whole-byte match/mask/replace; each byte goes out one
   frame later; a bridge only feeds the next engine (e -> e+1); SPI only controller to
   target (MISO can't return in the same frame); no I2C (the ACK and clock stretching
   would have to cross the chip inside one bit). With the bridge mask at 0 every engine
   behaves exactly as without it.

## Plan mapping (protoemu plan.mmd and CHECKLIST.md)

Every piece of this repo maps to a step of the protoemu plan (the same plan as the 3D model).

| Plan step | Here | Checklist |
|---|---|---|
| B1 ISA spec | `ISA.md` (48-bit rows with readback, role tags, `obs=track`, lane offset) | 2, 7 |
| B2 Listen semantics | engine roles; `obs=track` re-centres listeners on every edge (N14) | 2 |
| B3 Reference model | replaced by the Verilog testbench (`test/tb_selfcheck.v`); since Dec 20 also `test/isa_ref.py`, a checker written from `ISA.md` alone and compared cycle by cycle with the chip on random programs (not part of the chip) | 8 |
| B4 Assembler / toolchain | `asm/pasm.py`, `asm/isa.py`, `asm/gen_mem.py`; board side: `driver/protoemu.py` (RP2350 MicroPython driver, Dec 19), checked against the RTL in `test/test.py` | 7 |
| B5 Engine RTL | `src/protoemu_engine.v`, `src/protoemu_cluster.v` (fixed turns), one shared IHP `RM_IHPSG13_1P_256x48` SRAM in `src/project.v` (`src/sram_bb.v`, power step from the Tiny Tapeout CMOS5L SRAM example), `src/protoemu_spi.v` loader, pin modes | 2, 6 |
| D1 Fits 8x4, 60 MHz? | `synth/`, gds workflow at 60 MHz (`CLOCK_PERIOD` 16.667 ns) with the SRAM macro | 6 |
| B6 Programs | UART, SPI modes 0-3 (two programs + the SCK polarity bit, N15), I2C write, I2C register read (`i2c_read`: repeated START, controller ACK/NACK; 100 kHz and 400 kHz measured in the testbench; `i2c_read_cs` waits out clock stretching), NRZ stream in `asm/programs/`; PS/2 both directions (`ps2_rx`, `ps2_tx`: device-made clock, 11-bit frames, request-to-send and ACK) written in the assembler only, no RTL change, odd parity made and checked on chip by parity rows (`parodd`/`pareven`, Dec 18), which also give UART 8E1/8O1 (`uart_8e1`) | 1, 5, 7 |
| B7 Round-trip tests | `test/tb_selfcheck.v` (`make selfcheck`), `test/test.py` | 8 |
| B8 Formal + gate-level | gate-level: gds workflow `gl_test`; single-row lemma checked exhaustively in the testbench; SymbiYosys proofs in `formal/` (Dec 18-19): UART, SPI (both directions) and I2C round trips, an interposer round trip through the edit rule, no bus fights, one driver per pad, clean reset, row timing and watchdog, shared-memory fetch turns, FIFO order, readback, lane offset, USB bit stuffing (P13, Dec 20), identify never confidently wrong (P14, Dec 20); CI `formal` job | 8 |
| C1 Engines share the pins | 4 engines, pin modes, UART and SPI at once in `test/test.py`; bridge (register 0x7C) | 5 |
| C2 Identify unknown signals | idea 2: `src/protoemu_probe.v` edge probe; three listeners at three guesses from one image; unknown baud and UART/SPI/I2C tests in `make selfcheck` and `test_identify_unknown_baud`; one-call `driver/identify.py` (probe survey + 4 guesses at once) tested through the host pins on UART, SPI and I2C | 4 |
| C3 USB helpers | N16 NRZI data lanes (register 15) + N14 clock tracking + N15 polarity = USB-shaped packets on a differential pair (`asm/programs/usb_nrzi.pasm`, `make selfcheck`, `test_nrzi_usb_pair`); since Dec 20 bit stuffing and CRC5/CRC16 in the engine too (register 15 bits 4-5, row bits 41-45, `asm/programs/usb_ls.pasm`, CRC5 tokens in `usb_token.pasm`, `test_usb_ls_*`, `test_usb_token_crc5_on_chip`, selfcheck, formal P13; ISA.md 3b) | 3 |
| C4 A protocol never designed for | `stream.pasm` (continuous NRZ stream) | 2 |
| C5 Interposer (maybe) | idea 3: edit rule on the bridge in `src/protoemu_cluster.v`; UART one way and full duplex, SPI controller -> target (Dec 19, programs only); `make selfcheck`, `test_interposer_edit_rule`, `test_interposer_full_duplex_uart`, `test_interposer_spi_one_way` | 4 |
| E1/E3 Docs, GDS, precheck, GL | `ISA.md`, `docs/info.md`, gds workflow | 6, 9 |

## What's in the repo

The layout is protoemu's, from the TT IHP template: `src/project.v` is the top, modules in `src/*.v`, `test/` with cocotb and the Makefile, `info.yaml` at 8x4, `docs/info.md`.

| Path | What |
|---|---|
| `src/project.v` | top `tt_um_watcher_protoemu_b`: registers, program loader, pin modes |
| `src/protoemu_engine.v` | one engine (role-tagged rows, `obs=track`, async `rst_n`) |
| `src/protoemu_cluster.v` | NENG = 4 engines + one shared program memory, fixed turns; bridge and edit rule |
| `src/protoemu_probe.v` | edge probe: counts edges and the shortest gap between them on one pin |
| `src/protoemu_spi.v` | host SPI target (mode 0) |
| `test/tb_selfcheck.v` | **pure-Verilog self-checking testbench** (`make selfcheck`): round trips, broken waveforms, watchdog, detector, single-row lemma, N14, N15 (SPI modes 0-3 vs an independent pin sniffer and reference controller), N16 (NRZI pair round trip at +-4%, independent NRZI talker, NRZ control, broken end of packet), USB low speed (engine stuffing + CRC16 vs an independent decoder and reference talker), ideas 2 and 3, PS/2, I2C read and stretching, arbitration, 8E1, the single-row lemmas |
| `test/test.py`, `test/tb.v`, `test/Makefile` | template cocotb tests through the pins only (also run on the gate-level netlist) |
| `test/isa_ref.py` | a checker, not part of the chip: the timing owner modelled from `ISA.md` alone, compared cycle by cycle with the chip on random programs (`RANDOM_PROGRAMS=n`) |
| `asm/pasm.py`, `asm/isa.py`, `asm/programs/` | assembler and row encoding; UART (8N1, 8E1), SPI modes 0/1, I2C write and register read (+ clock stretching), NRZ stream, USB NRZI, USB low-speed packet with engine stuffing + CRC16 (`usb_ls`) and a CRC5 token (`usb_token`), PS/2 rx/tx |
| `asm/gen_mem.py` → `test/programs/` | assembled programs as `.mem` files for the Verilog testbench |
| `driver/protoemu.py`, `driver/programs.py`, `driver/examples/uart_demo.py` | MicroPython driver for the demo board's RP2350, the programs it loads, and a UART example (see below) |
| `driver/identify.py`, `driver/examples/identify_demo.py` | idea 2 from the board: what is on `ui_in[4..7]`? (see below) |
| `driver/pasm_mp.py` | the assembler again, for the board: `.pasm` text to rows on the RP2350, identical output to `asm/pasm.py` |
| `synth/` | yosys area estimate against the IHP SG13G2 liberty |
| `ISA.md`, `NOTES.md`, `docs/info.md` | row format and timing; walkthrough and plan mapping; datasheet |

## Numbers

* Placed and routed (gds workflow, 8x4 tiles, 60 MHz, `CLOCK_PERIOD` 16.667 ns): 39.8%
  utilization with the USB helpers (Dec 20, ff3ef16), 37.7% before them with 16-byte FIFOs;
  no setup or hold violations in any corner.
* One engine (yosys, slow corner, before placement, Dec 20): about 50,600 µm², of which the
  USB helpers are about 3,400 µm². The SRAM macro is 70,850 µm². 8x4 tiles are about
  1,000,000 µm².
* History: Dec 13, 2 engines and a flop image, about 300,300 µm²; Dec 17, the SRAM and four
  engines, 29.2% placed; Dec 19, 30.3%; Dec 20, 16-byte FIFOs, 37.7%; USB helpers, 39.8%.

## Status and open decisions

* **Program memory (Dec 17): one IHP `RM_IHPSG13_1P_256x48_c2_bm_bist` SRAM shared by the
  engines** (256 rows, 46 of 48 bits used since Dec 20, 70,850 µm²), hooked up the way the Tiny Tapeout
  example `TinyTapeout/ttihp-cmos5l-sram-example` does it: `src/sram_bb.v` black box, `MACROS`
  and `PDN_MACRO_CONNECTIONS` in `src/config.json`, `src/pdn_cfg.tcl`, and the
  `Project.ExtendPowerStripes` step (`librelane_plugin_sram_pdn.py`, `odb_stripes.py`).
  Same fixed turns as the flop version: each edge the SRAM reads the row of the engine whose
  turn it is. Its output register holds that row for one cycle; the engine sees it directly in
  that cycle and from a small hold register after it, so a row fetch takes NENG + 1 cycles,
  the same as the flop version: 3 with two engines, 5 with the four engines of Dec 17. The per-cycle work inside a row (drive or
  compare on every lane, shifts, counters, FIFO moves) never touches the memory, so it runs
  at the full 60 MHz. Rows are written only while every engine is stopped; a row write while
  any runs is ignored.
* `test/tb_selfcheck.v` runs the old flip-flop build as a twin in lockstep and compares every
  output on every clock edge of every test (about 1.39 million running cycles, 4 engines, Dec 20):
  the SRAM build behaves identically, cycle for cycle.
* Clock: 60 MHz (`CLOCK_PERIOD` 16.667 ns), the board's clock.
* Formal proofs (Dec 18-20): `formal/README.md`. Fourteen properties, all passing; nine are
  unbounded (k-induction); the UART, SPI, I2C and interposer round trips are bounded to one
  full transaction for every byte value at short bit times (P0 4 to 8), and P14 (identify's
  true listener never errs) to one frame from any ready state. Finding, fixed: if the host changed a lane's
  open-drain bit while that lane was driven high, it stayed driven high until the lane's
  next drive. A one-gate fix on the drive enable closes it; the proof now leaves the
  open-drain mask free every cycle.
* USB low speed: bit stuffing and CRC5/CRC16 are done by the engine (Dec 20, ISA.md section 3b). It is the line layer only: a sender and a sniffer/checker, not an enumerating USB device (the host can't answer tokens in time).

## Run it

```
cd test && make selfcheck            # pure Verilog, self-checking (Icarus)
cd test && make                      # template cocotb tests, through the pins
python3 asm/gen_mem.py               # after editing a program
python3 driver/export_programs.py    # ... and for the board driver
sh synth/synth.sh                    # area
```

## Driving it from the demo board (RP2350)

`driver/protoemu.py` is a MicroPython driver for the RP2350 on the Tiny Tapeout demo board
(TT SDK firmware). It bit-bangs the host SPI on `ui_in[0..2]` / `uo_out[0]` and covers the
whole host interface: `load()` writes a program (command 0x01, or 0x06 when a row uses
readback) and moves its jump targets to any start row; `setup_engine()` sets role, periods,
open-drain mask, error row, pin mode and lane offset; `start()` starts several engines on one
clock; `push()` / `pop()` / `read_all()` move bytes; `status()` decodes pc, counts and the error
latch; `bridge()`, `edit_rule()` and `probe()` cover the interposer and the edge probe. The
board has no assembler, so `driver/programs.py` holds every program in `asm/programs`,
assembled (regenerate it with `python3 driver/export_programs.py`).
To write or change a program on the board itself, copy `driver/pasm_mp.py` too: it is the
same assembler, rewritten for MicroPython, and gives the same rows as `asm/pasm.py`
(`test_onboard_assembler_matches_pasm` checks every program plus 2,000 random ones):

```
>>> import pasm_mp
>>> prog = pasm_mp.assemble_file("my_protocol.pasm")   # or pasm_mp.assemble(text)
>>> pe.load(prog, 0); pe.setup_engine(0, prog, 0, "A", 516)
```

```
# copy driver/protoemu.py, driver/programs.py, driver/examples/uart_demo.py to the board
>>> import uart_demo
>>> uart_demo.main()          # project select, clock, reset, then the two demos
```

`uart_demo.loopback()` sends bytes from engine 0 to engine 1 on the internal bus with a
MON checking, no wiring. `uart_demo.uart_pins()` is a real UART: TX on `uio[5]` (engine 3,
lane offset 1), RX on `uio[0]` (engine 0); connect a 3.3 V USB-serial adapter. A UART bit
lasts P0 + 5 clocks, so `period_for_baud(clock_hz, baud)` gives P0 (516 for 115200 at 60 MHz).

Tested: `test/test.py` runs the same driver and example code, unchanged, against the RTL (and
the gate-level netlist in CI), with a pin object that drives the simulated pins, so every SPI
bit the driver sends is checked by the real host logic. Not tested yet (needs a board): the
TT SDK calls in `TTPins` and `main()` (project select, PWM clock, reset), real pin timing, and
the USB-serial wiring. Each RX FIFO holds 16 bytes (since Dec 19; one parameter, `FIFO_AW` in `src/project.v`)
and status register 8 gives its level, so `read_all()` empties it in two SPI transfers: a
burst of up to 16 bytes arrives safely at any baud. How fast a long continuous stream can be
read depends on how fast MicroPython bit-bangs SPI, which needs a board to measure; the demo
uses 9600 baud on the pins as a safe default.

### Faster host SPI: PIOPins and SPIPins

`TTPins` bit-bangs the host SPI through the TT SDK: about six Python pin calls per bit.
`PIOPins` runs the same SPI mode 0 in an RP2350 PIO state machine on the same pins
(`ui_in[0..2]`, `uo_out[0]`; any GPIOs work, they need not be adjacent) at SCK = chip clock / 8,
the host port's limit, so a transfer costs one `put` and one `get` per byte. `SPIPins` does the
same with a `machine.SPI` block, for wiring that puts the pins on one. Both plug into the
same `ProtoEmu` (it calls the pin object's `xfer()` when there is one), and
`uart_demo.main()` uses PIO by default, falling back to bit-banging.

```
>>> pe = ProtoEmu(PIOPins.from_ttboard(tt, 60_000_000))
```

What long continuous streams can sustain, estimated (not measured: needs a board). Reading
16 bytes takes two transfers, 21 bytes on the wire (level read 3, pop 2 + 16):

| Host path | Cost per byte on the wire (assumed) | 16 bytes read every | Sustained UART RX |
|---|---|---|---|
| `TTPins` (bit-bang) | ~50 µs a bit through the SDK, ~400 µs a byte | ~8.5 ms | ~19 kbaud, so 9600 is the safe default |
| `PIOPins` | ~15 µs (two Python calls; the bits take 1.1 µs at 7.5 MHz SCK) | ~0.4 ms | ~380 kbaud, so 115200 has margin |

Bursts of up to 16 bytes are safe at any baud either way (the RX FIFO). Tested: both paths run
the unchanged driver and the UART loopback example against the RTL in cocotb
(`test_driver_fast_host_paths`), with stand-ins for the `rp2` module and `machine.SPI` that turn
every PIO word into the SPI bits the hardware would send. Not tested: real PIO timing, the TT
SDK pin objects (`tt.pins.ui_in0` and friends) and their output mode.

### Identify an unknown signal

```
# also copy driver/identify.py and driver/examples/identify_demo.py
>>> import identify_demo
>>> identify_demo.main()      # wire the unknown lines to ui_in[4..7] first
# the report looks like this (a 115200-baud UART on ui_in[4]):
ui_in[4]: 34 edges, shortest gap 520 clocks
...
UART 8N1, about 115200 baud (measured 115385); line on ui_in[4]
23 clean frames, 0 errors; first bytes: 49 b7 a7 3c e1 8e 9c a2
confidence: high
```

`identify(pe, clock_hz, sleep_us)` works in three steps, and the chip does the listening:

1. **Survey.** The edge probe watches each sniff pad in turn. Pads with edges are the active
   lines; the shortest gap is the bit time (UART) or half the clock period (SPI SCK, I2C SCL).
2. **Listen.** Up to four guesses run at once, one per engine, as passive listeners (role MON,
   pin mode 2, never drive): UART 8N1 and 8E1 at the measured bit time on each active pad,
   SPI modes 0-3 (CS, SCK, MOSI on three pads in a row), I2C (SCL, SDA on two pads in a
   row). CPOL is the SCK lane's polarity bit, so `spi_mosi.pasm` (CPHA 0) and
   `spi_mosi1.pasm` (CPHA 1) cover the four SPI modes; `i2c_sniff.pasm` follows any I2C
   transaction: writes of any length, repeated START, register reads ending in NACK.
   They run copies of the normal programs without RX stores, so they only count frames and
   errors and a slow host can't make a FIFO overflow. More guesses than engines run in rounds.
3. **Decide.** A guess is clean when it has frames and no error after settling (one late
   resync error is forgiven once). Clean guesses are ranked by how many active lines they
   explain (a UART listener on an SPI CS line can decode clean bytes, but SPI explains CS
   and SCK), then by frames. If another clean guess explains as many lines, the report says
   `confidence: ambiguous` and lists it (`also fits: ...`) instead of picking one. That
   covers other protocols, UART 8N1 against 8E1 (a byte with an odd number of 1s fits
   both) and SPI on other lines. Both SPI phases are always clean on the same traffic, so
   the clock phase comes from their bytes: each listener samples a few clocks after its
   edge, so on CPHA 1 traffic (data changes on the leading edge) both capture the same
   bytes, while on CPHA 0 traffic the trailing-edge listener gets every byte shifted left
   by one bit. At one alignment both relations fit only if every byte is 00 or ff, so the
   phase is named only when the bytes fit one relation and not the other; otherwise the
   report says the phase is unknown. The winner runs once more with stores to capture its
   first bytes. Confidence is high when no other protocol was clean, medium when a guess
   with fewer lines was (UART on an I2C SCL line), low with fewer than 8 frames or an
   unknown phase, ambiguous with a tie.

**Never confidently wrong.** For the guesses identify runs, the chip never reports a wrong
guess (protocol, framing or lines) as a clear winner: a wrong guess either logs errors or ties with the true
one, and a tie is reported as ambiguous. Two halves make this: formal property P14
(`formal/identify.sby`) proves on the RTL, running identify's own program image, that the
listener of the true protocol never logs an error, counts every frame and is ready for the
next one at once; `test_identify_decide` checks that the host rule then never names another
guess with high or medium confidence (every UART case, 30,000 random ones, and the SPI
phase rule on every byte pair). Scope, stated plainly: one protocol on the sniff pads, the
listeners start while its lines are idle (identify waits before it counts; UART idles
high, SPI CS high, I2C bus free), and the probe measured one bit time (UART) or the clock
(SPI, I2C) in whole chip clocks. Traffic without a single-bit pulse (only 00 bytes, say)
gives a wrong bit time, and then the true guess is not among those run. P14 is bounded to
one frame from any ready state at fast rates (UART 9-11 clocks a bit, SPI near its top
speed, I2C at 400 kHz timing), and the step to many frames is argued from that. The proof
also found timing limits, now stated with it: at 9-11 clocks a bit the UART listener needs
about 16 idle clocks after a stop bit (back-to-back frames at the top UART speed are
missed), SPI needs CS high a little longer than half an SCK period between frames, and the
I2C sniffer reads a repeated START correctly at 400 kHz timing but not at 1 MHz. Not "never wrong": an
idle line, or a line that fits two guesses, gives no answer or an ambiguous one. The SPI
phase rule rests on how the two listeners sample, which the cocotb tests check, not P14.
Closest work we found: Brown and Pike (TACAS 2006) prove that 8N1 and biphase-mark
receivers decode correctly under timing drift, the opposite direction. We have not found
an identification or auto-baud scheme with a correctness proof of this kind.

Limits: SPI with one byte per CS frame (MOSI only), UART 8N1/8E1 only, I2C up to 400 kHz
(the sniffer watches SCL-high in rows of P0 + 5 clocks), and the lines in the pad order
above. The SPI phase step needs bytes other than 00 and ff; if every byte is one of those
(or the bytes fit both phases) the report says the phase is unknown and gives low confidence. The probe needs a few frames during its survey time
(`survey_us`, 20 ms by default). After switching the probe to another pad, the driver
clears it a second time, because the change from the old pad's level can count as an edge.
Tested through the host pins in cocotb (UART; SPI in all four modes; I2C with random writes
of 1-4 bytes and register reads; each named correctly, and the captured bytes match what the
device sent); the driver code also
runs in MicroPython (WebAssembly build). Not tested on a board yet.

## Checking a program before it runs

`python3 formal/prove_program.py asm/programs/uart.pasm` (or `cd formal && make programs`
for every example) assembles the program and runs three SymbiYosys checks of it on the
chip's own RTL: the 4-engine cluster with its shared program memory, the program in it,
one engine per role.

* **free:** each engine (role A, role B and a MON listener) gets its own free pins and a
  free host (FIFO writes and reads at any time). For every input, no engine drives a lane
  the program did not declare with `.lanes`, and the MON engine never drives.
* **pair:** A and B share a pulled-up bus with MON listening; the host preloads bytes of
  any value and empties the RX FIFOs. No engine raises an error (the roles agree on the
  wire; no watchdog timeout; no RX overflow), B stores exactly A's bytes in order and A
  exactly B's, nothing more (so a host that empties its FIFO once per transfer never sees
  it overrun), and every transfer has ended by a set cycle, for every byte value and
  period in range (no stall). A TX FIFO can't underrun: `ld` waits for the host.
* **reach:** must fail, which shows the transfer really completes inside the check.

Settings that a program needs (bytes per side, periods, register 15 for USB) go in a
comment line of the program, `; prove: ...`, so its rows don't change. The checks are
bounded (one or two bytes per side at short bit times), not proofs for every period.
`make bad-programs` runs four deliberately broken programs in `formal/bad_programs/`,
and each fails at the check it should: a stray drive on an undeclared lane (free and
pair), 7 data bits on both sides (round trip), a receiver that stores after every bit
(more bytes stored than sent), and a receiver that waits for an edge that never comes
(no stall). Closest work we found: PLCverif (CERN), which model-checks PLC programs, and
CoVerIf, which checks FPGA interface code; this is the same idea for a programmable
protocol engine's own programs.

All 22 example programs pass (`make programs`; free and pair pass, reach fails as it
must). P0 is the period the check lets vary, so a bit lasts P0 + 5 clocks. They are
not part of CI: the longest (the I2C reads, 2000 cycles deep) take 40-60 minutes each.

| Programs | Roles | Host bytes (A, B) | P0 | Result |
|---|---|---|---|---|
| uart, uart_8e1, uart_full, uart_l1 | A, B, MON | 1, 0 | 4-6 | pass |
| spi_mode0, spi_mode1 | A, B, MON | 1, 1 | 4-6 | pass |
| spi_mosi, spi_mosi1 | A, MON | 0, 0 | 4-6 | pass |
| stream, stream_full | A, B, MON | 2, 0 (B may store more after A stops) | 4-6 | pass |
| arb | A, B, MON | 1, 0 | 4-6 | pass |
| i2c_write | A, B, MON | 2, 0 | 4-5 | pass |
| i2c_read, i2c_read_cs, i2c_read_ts | A, B, MON | 3, 2 | 4 | pass |
| i2c_sniff, i2c_stretch | A, B, MON | 0, 0 | 4-6 | pass |
| ps2_rx | A, B, MON | 1, 0 | 4-5 | pass |
| ps2_tx | A, B, MON | 1, 0 | 20 | pass |
| usb_nrzi | A, B, MON | 3, 0 | 4 | pass |
| usb_token, usb_ls | A, B, MON | 4, 0 (first byte fixed 0x80, the sync) | 4 | pass |

Two things the checks showed. ps2_tx fails at P0 = 4-6: the device's row samples the
host's bit at P/2, before the host has changed it, so the pair disagrees at very short
bit times. Real PS/2 runs at 10-16.7 kHz (P0 in the thousands at 60 MHz), so it is
checked at P0 = 20. And i2c_read_cs passes with an engine as the target at P0 = 4,
although its header suggests i2c_read for that case; at that period the check found no
disagreement.

## AI use

Drafted with Claude (Anthropic) from Ansh's design notes and strategy log: RTL,
assembler, programs, testbenches and this README. Ansh reviews and decides.
