![](../../workflows/gds/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/formal/badge.svg) ![](../../workflows/docs/badge.svg)

# Wirepun

**A chip that speaks wire protocols from small programs, and can put two different messages on one wire at the same moment.**

I designed Wirepun for fun, as my entry for the Jane Street Protocol Emulator ASIC competition: 8x4 Tiny Tapeout tiles, IHP 130 nm CMOS5L, 60 MHz. It has four small engines. Each one runs a program of wide rows, and each row says what every wire does for one step of the protocol. UART, SPI, I2C, PS/2 and the low-speed USB line layer are all programs, loaded over SPI after the chip is made. One program can talk, listen or check, and a tool [fits two of them onto one wire](#two-messages-on-one-wire-at-the-same-moment). ***I first called it protoemu and renamed it because I didn't like that name. The code and the test records still use the old one.***

## The architecture changes

The build before this one had a single program memory for all four engines. Every row had to wait for its engine's turn at that memory, so short rows were mostly waiting. I made three changes:

* **Hybrid memory.** Two SRAMs, each shared by two engines, instead of one shared by all four. Half as many engines take turns, so the wait per row fell from 5 clocks to 3, and the shortest rows became about 29% faster.
* **Prefetch.** While a row runs, its engine already reads every row that can come next. That leaves 1 clock of waiting per row, for rows of 5 clocks or more.
* **Loop buffer.** Each engine keeps the last 4 rows it read. It saves little, because the prefetch already covers normal running: it only shortens the jump to a program's error row. It costs about 72,000 µm² of logic.

All three keep one rule: a row's length never depends on the data or on what the other engines do. (Only the jump to the error row can be shorter or longer, depending on what ran before.) Bit timing is counted in rows, so an ordinary cache, which is sometimes fast and sometimes slow, would put jitter on the wire.

| Build | A row set to P clocks lasts | Tiles used | Slow corner |
|---|---|---|---|
| One memory (`fallback-main`) | P + 5 | 39.8% | 64.0 MHz |
| Hybrid memory (commit 971188c) | P + 3 | 46.0% | 66.8 MHz |
| With prefetch (`backup-prefetch-only`) | P + 1 | 51.9% | 67.3 MHz |
| With the loop buffer: this chip | P + 1 | 64.9% | 76.2 MHz |

The slow-corner speed also moves from one layout run to the next (this same chip got 75.8 MHz the run before), so not all of that gain comes from the design.

## What the programs can do

**One program talks, listens and checks.** Here is the whole UART:

```
idle:  line=1@A ld.A ldc c0,8                                  ; A: idle high, wait for a byte
start: line=0@A sync=line:fall nowdt t=P0 obs=full             ; start bit; listeners line up on the edge
bit:   line=D@A shift t=P0 obs=track sync=line:any jnz c0,bit  ; 8 data bits
stop:  line=1@A t=P0 obs=half st.A frame jmp idle              ; stop bit; listeners store the byte
```

`@A` means "party A drives this wire here". An engine told it is **A** drives the line, so these four rows are a transmitter. An engine told it is **B** lets go of the line, checks the constants and captures the data, so the same four rows are a receiver. An engine told it is **MON** never drives and checks everything, so they are also a bus checker. One register picks the role.

On the chip's own RTL, one engine talks, a second listens and a third sniffs, all running the same stored program. For every byte value the listener stores exactly what was sent (UART, SPI in both directions, I2C write with ACKs). These proofs cover one full transaction at short bit times.

**It can name an unknown signal.** The chip runs up to four listener programs against the signal at once and scores them. If two explain the traffic equally well, the driver says "ambiguous" instead of picking. The chip half is proved: while its protocol is on the wire, the right listener never logs an error. The guesses are ordinary programs, so the list can grow after the chip is made.

**It can edit traffic in flight.** One engine listens, a match-and-replace rule edits the byte, and the next engine sends it on. UART works in both directions at once. The full UART path is proved for every byte and every rule.

None of these three is new on its own. [Prior work](#prior-work) says what they build on.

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

## Flexibility

I froze the chip and then gave it protocols it was never designed for. Only programs and settings changed. To keep it fair I took every protocol on [sigrok](https://sigrok.org)'s list that fits the chip, drew the order at random, and locked the rules and the judge by hash before the first judged try. Then I asked two other AIs to invent protocols, so that nobody could have planned for them. Those programs were locked before the checking code was opened.

| Test | Pass | Partial | Fail |
|---|---|---|---|
| Real wire signals: CAN, 1-Wire, SWD, JTAG, infrared and others | 41 of 46 | 5 | 0 |
| Message formats on top of another wire, many sharing one program | 46 of 47 | 1 | 0 |
| Ten protocols invented by Gemini | 4 of 10 | 6 | 0 |
| Ten protocols invented by DeepSeek | 9 of 10 | 1 | 0 |

The first two rows are the 93 of sigrok's 111 protocols that fit the chip. Each row shows the first score. DeepSeek's specs were clearer than Gemini's and the timing rules differed, so those two scores can't be compared.

What to know beside the scores:

* It is all simulation.
* The same AI wrote the programs, the test messages and most of the judging. ***To guard against that, sigrok read the 93, Gemini and DeepSeek wrote the rules and the correct signals of theirs, and the hash locks are there to check.***
* Each of the 93 was tried once, with one ordinary kind of message, 20 each way. That is not its whole standard. A few use a reader of my own or an adapted one, where sigrok misread a correct signal.
* Two of the six partials in the 93, LPC and AC'97, are too fast for the chip and ran slowed down. Three need extra bits from the host. The SD card over SPI got 18 of 20 when sending.
* The judge for the 93 was changed once, before the first judged try, because it recorded a false edge at start-up. Without that one protocol would have failed.
* When the chip has to answer, as in JTAG, the host had sometimes loaded the answer early. A live JTAG check got 0 of 20.
* I asked ChatGPT for ten protocols too. Its specs were faulty and cut off, so I dropped them before any program was written. The code that compares the chip with Gemini's and DeepSeek's signals was written on my side.
* Some of the specs were unclear. Gemini corrected four of its own. Three points of DeepSeek's were clarified on my side, and it hasn't confirmed them. All of that was before any program was written.

The rules, programs, results and remaining limits are in [`blind_test/`](blind_test/README.md) and [`invented_test/`](invented_test/RERUN.md), with the commands to rerun any test.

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

![Block diagram: the host talks SPI to the registers, program loader and byte FIFOs; two SRAMs feed two engines each; a bridge ring links the four engines; the engines use the pins, and an edge probe times one pin](docs/how_it_works.svg)

* **Engines.** Each has a row register, a timer, two shift registers (one per party), two loop counters, an error latch and two FIFOs. It drives, checks or captures up to four lanes per row.
* **Program memory.** Two IHP 256x48 SRAMs, each read by its two engines in fixed turns. A row ends only when every row that can follow it has arrived, so its length is the same whichever way a branch goes.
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
| Layout, 8x4 tiles | 64.9% used, no setup or hold violations at 60 MHz, slow corner good for 76.2 MHz |
| Tiny Tapeout precheck | pass |

The second model found two bugs in the CRC logic after the tests and the formal proofs had passed. Both are fixed, with a test for each ([docs/verification.md](docs/verification.md#bugs-the-checks-found)).

The test, proof, layout and precheck results are from the GitHub runs of commit 345da4c (Dec 24, 2026), the frozen chip. The badges at the top show the latest runs. The per-program checks take hours, so they were run by hand and are not in the GitHub workflows. `make selfcheck` runs on the final core, and again on a simpler one-memory setup of the same engine. [docs/verification.md](docs/verification.md) lists every feature with the test or proof that covers it.

## Known limits

* **USB is the line layer only.** The chip sends and checks low-speed packets. It is not a USB device: it does not answer the host's tokens.
* **No Ethernet program is included.**
* **The round-trip proofs are bounded:** one transaction, short bit times, no clock mismatch. The safety properties (no bus fights, FIFO order, clean reset) are unbounded.
* **Identify** covers UART 8N1 and 8E1, SPI with one byte per frame, and I2C up to 400 kHz, with one protocol on the pads and the lines in a set order.
* **Two messages on one wire** needs one chip to send both, costs speed, and is proved for one round at a time. Pulses can be as short as 0.4 µs, so long or slow wires would blur them.
* **The interposer** adds one frame of delay and has one edit rule. SPI works from controller to target only, and I2C is not supported.
* **Host link.** The host port is SPI at up to clock / 8 (7.5 Mbit/s), and FIFOs hold 16 bytes, so long streams depend on how fast the host reads.
* **One input register, not two.** An outside signal passes one register before an engine uses it, where two is the usual practice. At 60 MHz a pin that changes just as it is sampled still has spare time in the clock to settle (I estimate at least 3.4 ns). A second register would delay every sample by a clock.
* **Not run on a real board yet.** Short of that, I checked the hardware side every way I could: the pin tests also pass on the gate-level netlist after layout, timing holds at 60 MHz in the slow corner, the Tiny Tapeout precheck passes, and the rules on shared wires, resets and pin sharing are proved. The board driver was tested against the RTL only.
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
| `blind_test/` | the 93 outside protocols: rules, hash locks, programs, results and the judge |
| `invented_test/` | the twenty invented protocols: specs, hash locks, programs, scores and checkers |
| `docs/` | datasheet page, architecture, verification, driver guide |
| `synth/` | quick area estimate with yosys |
| `librelane_plugin_*.py`, `odb_stripes.py`, `trim_sram_lef.py` | power hookup for the SRAM macros, loaded by the layout flow from here |

## Prior work

* One description for both ends of a protocol is not new. Siegmund and Müller (2002) generated both controllers from one spec, and the ProtoLang work (Cornell, 2026) drives and monitors from one program. Running one program in every role, and picking the role at run time, has been done by others too.
* Proving both ends of one stored program against each other is not new either. Others have done it with no time limit, and earlier than I did. Mine are bounded to one transaction, and run on the four-engine core with its program memories. Before that, receivers were proved against transmitter models (ZipCPU's UART; Brown and Pike, 2006).
* Fixed on-chip protocol detectors exist (TI US 12,132,810, Nuvoton US 12,282,446), and other entries in this competition name signals too, some of them with loadable programs.
* One waveform that two protocols both accept is not new. [CANflict](https://doi.org/10.1145/3548606.3560618) (CCS 2022) makes a microcontroller's UART, SPI or I2C block send valid CAN frames, and [Fillory of PHY](https://www.usenix.org/conference/woot16/workshop-program/presentation/bratus) (WOOT 2016) does it for digital radio. CAN+ (2009) and Bosch's US 9,461,937 put extra data into the part of a CAN bit that receivers don't look at. What I have not found elsewhere is a tool that takes two ordinary programs, fits two independent messages on one wire, and refuses with a reason when it can't.
* Testing a frozen chip on protocols invented for the purpose is not new. Other entries here did it before me, and by their own count some have run more of sigrok's list.
* Interposers that edit traffic exist as tools (NCC Group's TPM Genie), and other entries here edit live traffic too. Checking each program before it runs is standard for PLCs (CERN's PLCverif).

## How AI was used

I worked with Claude (Anthropic) as the implementer. I set the plan and the constraints, proposed the architecture changes above, and decided which variants to build, keep or drop. The memory layout and the cache techniques came from topics in my Introduction to Scalable Systems course. The programs that run both ways, the several listeners at once and the interposer were in my design notes before the building started. Asking other AIs to invent protocols for the chip was my idea too.

From my design notes and strategy log, Claude drafted the RTL, the assembler, the programs, the testbenches, the proofs and this documentation. It also suggested ideas, and I chose which ones we went with. The biggest one I chose is putting two messages on one wire. Gemini and DeepSeek wrote the specs and the reference signals of the invented protocols.

Because an AI wrote most of the code, the checks don't take its word for it. The proofs run on the chip's RTL. The testbenches use separate reference devices and decoders. The reference model was written from `ISA.md` alone. Deliberately broken programs have to fail. This caught real mistakes: the proofs found two FIFO bugs in the first USB version, and a wrong I2C timing limit that came from a broken search script was rejected by the formal run.

## Credits and licence

Apache 2.0, see [LICENSE](LICENSE). Built from the Tiny Tapeout IHP template. The SRAM power steps come from Ken Pettit (Apache 2.0, with the source at the top of each file), the SRAM black box from Tiny Tapeout's CMOS5L SRAM example (Apache 2.0), `src/pdn_cfg.tcl` from LibreLane (Apache 2.0), and the SRAM simulation model from the IHP Open PDK (Apache 2.0). The protocol tests run [sigrok](https://sigrok.org) and [rtl_433](https://github.com/merbanan/rtl_433) as separate programs, and none of their code is in this repo. The symbol table for on-off keyed radio in `blind_test/` is the one RadioHead uses.
