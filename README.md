![](../../workflows/gds/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/formal/badge.svg) ![](../../workflows/docs/badge.svg)

# protoemu

**A chip that speaks wire protocols from small programs, and can use the same program to talk, to listen, or to check.**

protoemu is my entry for the Jane Street Protocol Emulator ASIC competition: 8x4 Tiny Tapeout tiles, IHP 130 nm CMOS5L, 60 MHz. It has four small engines. Each one runs a program of wide rows, and each row says what every wire does for one step of the protocol. UART, SPI, I2C, PS/2 and the low-speed USB line layer are all programs, loaded over SPI after the chip is made.

Here is the whole UART:

```
idle:  line=1@A ld.A ldc c0,8                                  ; A: idle high, wait for a byte
start: line=0@A sync=line:fall nowdt t=P0 obs=full             ; start bit; listeners line up on the edge
bit:   line=D@A shift t=P0 obs=track sync=line:any jnz c0,bit  ; 8 data bits
stop:  line=1@A t=P0 obs=half st.A frame jmp idle              ; stop bit; listeners store the byte
```

`@A` means "party A drives this wire here". An engine told it is **A** drives the line, so these four rows are a transmitter. An engine told it is **B** lets go of the line, checks the constants and captures the data, so the same four rows are a receiver. An engine told it is **MON** never drives and checks everything, so they are also a bus checker. One register picks the role.

## Two messages on one wire at the same moment

![One wire, read as "Hi" at 115200 baud and as "5" at 57600 baud](docs/one_wire_hi_5.svg)

*The short version: two letters and one digit, with every moment at which a receiver looks.*

This is one wire. A receiver set to 115200 baud reads "Hi" from it. A receiver set to 57600 baud, on the same wire at the same time, reads "5". Both are ordinary receivers.

The same plan carries longer texts. Here the 115200 baud receiver reads "JaneStreet", and the 57600 baud receiver reads "TinyTapeout". The faster one gets two characters for every one of the slower, so it reads its word twice.

![One wire, read as JaneStreet at 115200 baud and as TinyTapeout at 57600 baud](docs/one_wire.svg)

*Two whole names on one wire. [`test/test_fit.py`](test/test_fit.py) sends these two through the chip's pins, and reads both back.*

I give [`fit/fit.py`](fit/README.md) two protocol programs and it works out how both can talk on one wire at the same moment, or tells me why they can't. A listener only looks at the wire at certain moments, and the rows of a program already say when. The tool slides the two messages past each other until neither needs the wire while the other's listener is looking. Then it writes the two talker programs. The listeners run the programs they always run. The chip can do this because every row lasts an exact number of clocks and engines can share a pad.

* **What fits:** 33 of the 55 pairs of my example programs, among them UART text on the data wire of I2C or SPI. 6 pairs clash, and the tool names the two rows. 16 need more than the four wires that all engines can share.
* **How I checked it:** 20 of the 33 pairs are proved on the chip's Verilog for every byte value (the other 13 use a listener that follows every edge, and the solver has not finished those). All 33 pass random rounds, and [sigrok](https://sigrok.org), a separate decoder, reads both messages from one recording of each.
* **A use:** debug text from a board with no spare pin. The I2C or SPI device sees its usual messages, and a USB-serial adapter clipped to the same data wire reads the text.
* **A new protocol** needs only its program and the name of the wire to share.

```sh
python3 fit/fit.py uart_full:line i2c_write:sda --rate 115200 --hold 2
```

It has limits. One chip has to send both messages. It costs speed, so it is not extra bandwidth. A proof covers one round of a few bytes, and it has only run in simulation so far. The closest earlier work I found is CANflict (2022), which sends a UART, SPI or I2C waveform that is also a valid CAN frame. I have not found an earlier tool that does this for ordinary wired protocols. [fit/README.md](fit/README.md) has the full table, the limits and the earlier work.

## What else the programs make possible

* **It can name an unknown signal.** The chip runs up to four listener programs against the signal at once and scores them. If two explain the traffic equally well, the driver says "ambiguous" instead of picking. The chip half is proved: while its protocol is on the wire, the right listener never logs an error. The guesses are ordinary programs, so the list can grow after the chip is made.
* **It can rewrite traffic in flight.** Two engines make an interposer: one listens, a match-and-replace rule edits the byte, the next one sends it on. UART works in both directions at once. The full UART path is proved for every byte and every rule.
* **It learned a protocol it wasn't designed for.** PS/2 first ran in both directions from the assembler alone, with no hardware change. Parity rows were added afterwards so the chip could check the parity bit itself.
* **Its two ends agree.** On the chip's own RTL, one engine talks, a second listens and a third sniffs, all running the same stored program, and for every byte value the listener stores exactly what was sent (UART, SPI in both directions, I2C write with ACKs). The proofs are bounded to one full transaction at short bit times. Janus, another entry, proves this kind of agreement without a time limit (see [Prior work](#prior-work)).

[Prior work](#prior-work) says what this builds on and which parts others have done too.

## Quick start

You need Python 3.11+, Icarus Verilog and the packages in `test/requirements.txt`.

```sh
pip install -r test/requirements.txt
cd test
make                # the chip through its pins only: 34 cocotb tests
make selfcheck      # the engine in pure Verilog, against independent reference devices
```

Write a program, look at its rows, and prove it (the last step needs the OSS CAD Suite):

```sh
python3 asm/pasm.py asm/programs/uart.pasm
python3 formal/prove_program.py asm/programs/uart.pasm
```

On the Tiny Tapeout demo board, copy `driver/protoemu.py`, `driver/programs.py` and `driver/examples/uart_demo.py` to the RP2350 and run:

```
>>> import uart_demo
>>> uart_demo.main()
```

[docs/driver.md](docs/driver.md) covers the driver, the on-board assembler and the identify helper.

## Protocols and roles

| Protocol | Programs | Talk | Listen | Check |
|---|---|---|---|---|
| UART 8N1, 8E1 | `uart`, `uart_8e1` | yes | yes | yes |
| SPI modes 0-3, full duplex | `spi_mode0`, `spi_mode1` + a clock polarity bit | controller | target | yes |
| I2C write | `i2c_write` | controller | target | yes |
| I2C register read, clock stretching on both sides | `i2c_read`, `i2c_read_cs`, `i2c_read_ts` | controller | target | yes |
| I2C arbitration | `arb` | yes | yes | yes |
| I2C sniffer, any transaction | `i2c_sniff` | | | yes |
| PS/2, both directions, with odd parity | `ps2_rx`, `ps2_tx` | device or host | host or device | yes |
| USB low speed, line layer: NRZI, bit stuffing, CRC5, CRC16 | `usb_ls`, `usb_token`, `usb_nrzi` | yes | yes | yes |
| Continuous NRZ stream | `stream` | yes | yes | yes |

Engines are independent: a UART and an SPI link can run at the same time on different pins. Top speeds at 60 MHz, computed from row counts: UART about 12 Mbaud, SPI about 5.5 MHz, I2C about 3.4 MHz.

## How it works

```mermaid
flowchart LR
  HOST["Host SPI<br/>ui_in 0-2, uo_out 0"] --> REG["Registers, program loader,<br/>byte FIFOs (16 deep)"]
  REG --> M0["SRAM 0<br/>256 rows x 48"]
  REG --> M1["SRAM 1<br/>256 rows x 48"]
  M0 --> E0["Engine 0"] & E1["Engine 1"]
  M1 --> E2["Engine 2"] & E3["Engine 3"]
  E0 & E1 & E2 & E3 <--> PADS["Pin modes and lane offset<br/>8 uio pads, 4 sniff inputs, loopback bus"]
  E0 -. "bridge + edit rule" .-> E1 -.-> E2 -.-> E3 -.-> E0
  PROBE["Edge probe"] --- PADS
```

* **Engines.** Each has a row register, a timer, two shift registers (one per party), two loop counters, an error latch and two FIFOs. It drives, checks or captures up to four lanes per row.
* **Program memory.** Two IHP 256x48 SRAMs, each shared by two engines in fixed turns. While a row runs, the engine reads the rows that can come next, and a row waits until all of them have arrived. So a row lasts its period plus one clock (from a period of 5), whichever way a branch goes and whatever the other engines do.
* **Listeners follow the talker's clock.** With `obs=track` a listener re-centres on every data edge, so a clock mismatch doesn't add up over a long stream.
* **Pads never fight.** Engines that share a pad combine as a wired-AND. That is proved for any program and any host traffic.

[docs/architecture.md](docs/architecture.md) explains the choices behind this. [ISA.md](ISA.md) is the instruction set: row format, exact timing, assembler syntax and register map.

## How it is verified

| What | Result |
|---|---|
| Tests through the pins (cocotb), on the RTL | 34 of 34 pass |
| The same tests on the gate-level netlist after layout | 34 of 34 pass |
| Formal proofs (SymbiYosys, 15 properties, 37 tasks) | 18 pass, and 19 that must fail do fail (they show the checks aren't empty) |
| Each of the 22 example programs checked on the RTL, for every byte value | 22 of 22 pass. The check that both ends agree: 20 programs by a solver (SymbiYosys), `usb_ls` and `usb_token` by running all 16.7 million packets through a [small simulator](crosscheck/README.md#every-usb-packet) written for this |
| Two messages on one wire, 33 pairs of programs | 20 proved on the RTL for every byte value, all 33 read correctly by sigrok |
| Four deliberately broken programs | each fails at the check it should |
| Random programs against a [second model](crosscheck/README.md#a-second-model-of-the-engine) of the engine in Python, written from `ISA.md` (run by hand) | 15,000 of 15,000 match on every clock, and so do the 22 examples |
| Layout, 8x4 tiles | 64.9% used, no setup or hold violations at 60 MHz, slow corner good for 75.8 MHz |
| Tiny Tapeout precheck | pass |

The second model found two bugs in the CRC logic after the tests and the formal proofs had passed. Both are fixed, with a test for each ([docs/verification.md](docs/verification.md#bugs-the-checks-found)).

The test, proof, layout and precheck results are from the GitHub runs of commit 04d437d (Dec 23, 2026), which has the same chip, tests and proofs. The badges at the top show the latest runs. The per-program checks take hours, so they were run by hand and are not in the GitHub workflows. `make selfcheck` runs on the final core, and again on a simpler one-memory setup of the same engine. [docs/verification.md](docs/verification.md) lists every feature with the test or proof that covers it.

## Known limits

* **USB is the line layer only.** The chip sends and checks low-speed packets. It is not a USB device: it does not answer the host's tokens.
* **No Ethernet program is included.**
* **The round-trip proofs are bounded:** one transaction, short bit times, no clock mismatch. The safety properties (no bus fights, FIFO order, clean reset) are unbounded.
* **Identify** covers UART 8N1 and 8E1, SPI with one byte per frame, and I2C up to 400 kHz, with one protocol on the pads and the lines in a set order.
* **Two messages on one wire** needs one chip to send both, costs speed, and is proved for one round at a time. Pulses can be as short as 0.4 µs, so long or slow wires would blur them.
* **The interposer** adds one frame of delay and has one edit rule. SPI works from controller to target only, and I2C is not supported.
* **Host link.** The host port is SPI at up to clock / 8 (7.5 Mbit/s), and FIFOs hold 16 bytes, so long streams depend on how fast the host reads.
* **One input register, not two.** An outside signal passes one register before an engine uses it, where two is the usual practice. At 60 MHz a pin that changes just as it is sampled still has spare time in the clock to settle (I estimate at least 3.4 ns). A second register would delay every sample by a clock.
* **Not run on hardware yet.** The board driver was tested against the RTL, not on a real board.
* **Layout warnings that remain:** max-slew and max-capacitance warnings. The SRAM power hookup follows Tiny Tapeout's CMOS5L example, which has not been proven in silicon.

## What's in the repo

| Path | What |
|---|---|
| `src/project.v` | chip top: registers, program loader, pin modes |
| `src/protoemu_hcore.v`, `src/protoemu_cluster.v` | two blocks of two engines, memory turns, bridge and edit rule |
| `src/protoemu_engine.v` | one engine |
| `src/protoemu_probe.v`, `src/protoemu_spi.v`, `src/sram_bb.v` | edge probe, host SPI port, SRAM black box |
| `asm/` | assembler (`pasm.py`), optimizer (`popt.py`), 22 example programs |
| `fit/` | the tool that puts two messages on one wire, its checks, and three ready program sets |
| `driver/` | MicroPython driver for the demo board, on-board assembler, identify helper, two demos |
| `test/` | cocotb tests, pure-Verilog self-check, reference model of the instruction set |
| `formal/` | proofs, the per-program checker, deliberately broken programs |
| `crosscheck/` | two more checks to rerun: a second model of the engine in Python, and every USB packet through the proof harness |
| `docs/` | datasheet page, architecture, verification, driver guide |
| `synth/` | quick area estimate with yosys |
| `librelane_plugin_*.py`, `odb_stripes.py`, `trim_sram_lef.py` | power hookup for the SRAM macros, loaded by the layout flow from here |

## Prior work

* One description for both ends of a protocol is not new. Siegmund and Müller (2002) generated both controllers from one spec, and the ProtoLang work (Cornell, 2026) drives and monitors from one program. At least three other entries in this competition, Janus, RelWire and JS-ASIC, also run one program in every role and pick the role at run time.
* Proving both ends of one stored program against each other is not new either. [Janus](https://github.com/duydat291007/Janus) has induction proofs of it for nine protocols, with no time limit, and its UART proof is older than mine. Mine are bounded to one transaction; they run on the four-engine core with its program memories. JS-ASIC has a bounded UART proof as well. Before that, receivers were proved against transmitter models (ZipCPU's UART; Brown and Pike, 2006).
* Fixed on-chip protocol detectors exist (TI US 12,132,810, Nuvoton US 12,282,446), and other entries here name signals too. I have not found one whose guesses are loadable programs, or that comes with a proof like the one here.
* One waveform that two protocols both accept is not new. [CANflict](https://doi.org/10.1145/3548606.3560618) (CCS 2022) makes a microcontroller's UART, SPI or I2C block send valid CAN frames, and [Fillory of PHY](https://www.usenix.org/conference/woot16/workshop-program/presentation/bratus) (WOOT 2016) does it for digital radio. CAN+ (2009) and Bosch's US 9,461,937 put extra data into the part of a CAN bit that receivers don't look at. What I have not found elsewhere is a tool that takes two ordinary programs, fits two independent messages on one wire, and refuses with a reason when it can't.
* Interposers that edit traffic exist as tools (NCC Group's TPM Genie). Checking each program before it runs is standard for PLCs (CERN's PLCverif).

## How AI was used

The three core ideas are mine: programs that run both ways, several listeners at once to identify a signal, and the interposer. I also came up with the memory layout, two memories with two engines each, and later with adding cache optimisation techniques: the prefetch and the loop buffer. I set the plan and the constraints, and I decided which variants to build, keep or drop. I worked with Claude (Anthropic) as the implementer. From my design notes and strategy log it drafted the RTL, the assembler, the programs, the testbenches, the proofs and this documentation, and it suggested further ideas that I accepted or rejected. Two messages on one wire is one that I accepted.

Because an AI wrote most of the code, the checks don't take its word for it. The proofs run on the chip's RTL. The testbenches use separate reference devices and decoders. The reference model was written from `ISA.md` alone. Deliberately broken programs have to fail. This caught real mistakes: the proofs found two FIFO bugs in the first USB version, and a wrong I2C timing limit that came from a broken search script was rejected by the formal run.

## Credits and licence

Apache 2.0, see [LICENSE](LICENSE). Built from the Tiny Tapeout IHP template. The SRAM power steps come from Ken Pettit's [PRISM](https://github.com/kdp1965/ihp-um-janestreet-prism) entry (Apache 2.0), the SRAM black box from Tiny Tapeout's CMOS5L SRAM example (Apache 2.0), `src/pdn_cfg.tcl` from LibreLane (Apache 2.0), and the SRAM simulation model from the IHP Open PDK (Apache 2.0).
