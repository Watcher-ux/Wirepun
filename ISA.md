# protoemu ISA, lab-b (v0.3: readback bit, lane offset, USB helpers)

Status: draft. The RTL (`src/protoemu_engine.v`) is the definition; `test/tb_selfcheck.v` checks it. Decisions that are yours are marked **OPEN**.

## 1. The idea in one paragraph

A program describes a protocol between two parties, **A** and **B**. Every lane action in every row says which party drives it. Each engine has a **role register**: A, B or MON. If the engine is the owner of a lane action, it drives the pin. If it isn't, it lets go of the pin and **checks** it instead: constants are compared, data bits are captured. MON owns nothing, so it never drives and checks everything. One program, unchanged, is a talker, a listener or a passive checker. That is strategies #1 and #2 in STRATEGIES.md.

## 2. Engine resources

| Resource | Size | Notes |
|---|---|---|
| Lanes | 4 logical (L0-L3) | per engine: pin mode picks the pad group, lane offset rotates lanes over its 4 pads (section 5b) |
| PC | 8 bits | 256 rows |
| Row register | 48 bits (46 used) | current row, held for the whole row |
| Timer / wait counter | 16 bits | row duration and watchdog |
| Period registers | P0, P1, P2: 16 bits each; P3 fixed at 1 | per engine, not per program (strategy #6) |
| Shift registers | SR_A, SR_B: 8 bits each | data belongs to the party that drives it |
| Loop counters | c0, c1: 8 bits | nested loops (bits x bytes) |
| Flag | 1 bit | result of the last `soft` compare |
| FIFOs | TX and RX, 16 x 8 bits each (flip-flops) | host side; depth is one parameter, `FIFO_AW` in `src/project.v` (depth = 2^FIFO_AW); levels readable |
| Score counters | err_count, valid_count: 8 bits, saturating | strategy #7 |
| Error latch | code(2), pc(8), tick(16), lane(3) | first error since clear (strategy #2) |
| Config | role(2), od(4), inv(4), nrzi(4), usb(2), lsb_first, errvec(8), entry(8), wdt(16) | host registers; `inv` = lane polarity (N15), `nrzi` = NRZI data lanes (N16), `usb` = bit stuffing + CRC16 (section 3b) |
| USB state | 1s counter (3), CRC (16), last observed bit | section 3b; reset by `run` low |

Why two shift registers: in SPI both parties shift at the same time, and a sniffer wants both directions. Rule: a D lane owned by A always uses SR_A. In role A, SR_A shifts out and SR_B captures; in role B the reverse; in MON both capture. No direction bits are needed in the row.

## 3. Row format (48 bits, one SRAM word)

| Bits | Field | Width | Meaning |
|---|---|---|---|
| 0-11 | lanes[4] | 4 x 3 | per lane: op(2) + owner(1) |
| 12 | shift | 1 | shift SR_A and/or SR_B (those with a D lane in this row) at row end |
| 13-14 | sync_lane | 2 | lane to watch for the edge |
| 15-16 | sync_edge | 2 | none / rise / fall / any |
| 17 | towner | 1 | timing owner: A or B |
| 18-19 | tsel | 2 | P0, P1, P2, or 3 = one cycle |
| 20-21 | omode | 2 | observer timing: edge / full / half / track |
| 22-24 | fifo | 3 | none, ld.A, ld.B, st.A, st.B (5-7 reserved) |
| 25 | soft | 1 | compares set the flag instead of raising an error |
| 26 | frame | 1 | count one valid frame |
| 27-30 | ctl | 4 | next, jmp, jnz c0, jnz c1, ldc c0, ldc c1, jf, jnf, halt, parodd, pareven (11-15 reserved) |
| 31-38 | target | 8 | branch target or counter immediate |
| 39 | nowdt | 1 | this row's edge wait never times out (frame-start waits) |
| 40 | rb | 1 | readback: the engine also checks the lanes it owns in this row (C0/C1 against the constant, D against the bit it sends) |
| 41 | crc | 1 | USB: this row's data bit goes into the CRC |
| 42 | crcout | 1 | USB: the D lanes carry the CRC (MSB of the register, inverted) instead of shift-register bits |
| 43 | crcclr | 1 | USB: the CRC register is set to all ones at row end |
| 44 | crcchk | 1 | USB: listeners check the CRC residual at the sample (hard error on lane 7, or the flag with `soft`) |
| 45 | sta | 1 | USB: also store SR_A to the RX FIFO at row end (roles other than A), so a row can load the next byte and store the last one |
| 46-47 | reserved | 2 | write 0 |

Lane ops: `-` (no change, no check), `0`, `1`, `D` (data bit from the owner's shift register).

**Readback (`rb`, bit 40, Dec 19).** Normally the owner of a lane drives it and never checks it. With `rb` the owner also samples its own lanes at the row's sample point, the same way an observer does: a `1` it released on an open-drain lane but that reads `0` is a mismatch (hard error, or the flag with `soft`). Uses: I2C arbitration (`arb.pasm`: the controller that reads back a 0 while sending a 1 has lost, lets go and halts), clock stretching seen by the controller on its own SCL (`i2c_stretch.pasm`, `i2c_read_ts.pasm`), PS/2 inhibit detection, and catching two engines driving one pad (section 5b). With `rb` = 0 a row behaves exactly as before; `formal/engine.sby` proves that an engine can't be faulted by its own lanes unless `rb` is set, and that with `rb` a released-high lane that reads low is always caught. Cost: about 180 µm² per engine (yosys, slow corner), no extra cycle.

## 3b. USB low-speed helpers (Dec 20, `asm/programs/usb_ls.pasm`)

Host register 15 bit 4 turns on bit stuffing and bit 5 picks CRC16 (else CRC5), per engine; bits 3:0 stay the NRZI lane mask. With both off a row behaves exactly as before.

* **Bit stuffing.** The engine counts data 1s on its NRZI lanes: on rows that shift or send CRC bits it counts the first D lane's bit (the one it sends, or the one it saw at its sample); a row that touches an NRZI lane with constants resets the count, and so does an error. After six 1s, the next row that touches an NRZI lane runs once as a **stuff slot**: the owner drives a transition on every NRZI lane of the row, observers check that they saw a transition (a hard error on that lane otherwise, or the flag with `soft`), and nothing else happens: no shift, FIFO operation, frame count, counter or branch. Then the same row runs again for real. Both ends do this on their own, so the program never sees the stuffed bits and a stuffed packet takes one extra bit time per stuffed bit.
* **CRC.** One 16-bit register per engine, MSB-first LFSR, all ones after `crcclr`. Rows with `crc` feed it the row's data bit (both ends), the same bit that stuffing counts. Rows with `crcout` send its MSB inverted on the D lanes and shift it (the sender) or keep feeding it (listeners), so after the last CRC bit a listener's register holds the USB residual: 0x800D for CRC16, 0b01100 for CRC5. `crcchk` compares at the sample; the timing owner (the sender) never checks. The order matches CRC-16/USB (the reflected form in the spec) because the bits go out LSB first; `test/test.py` checks it against an independent CRC-16/USB.
* **sta.** A store of SR_A that is not a FIFO op, so one row can load the sender's next byte (`ld.A`) and store the listener's finished byte at the same time; no gap between bytes.
* **A hard CRC error, an RX overflow from `sta`, or a stuff slot cancel the row's FIFO operations** (no load, no store), so FIFO counts and pointers stay consistent (`formal/engine.sby` P7 found both cases on Dec 20; property P13 proves the stuffing rule: the 1s count never passes six and a stuff slot always drives a transition and moves no FIFO byte).

Tests: `test_usb_token_crc5_on_chip` (CRC5: an IN token with a stuffed bit inside, line vs an independent CRC5, a flipped CRC5 bit caught), `test_usb_ls_stuffing_and_crc_on_chip` (the line, sampled once per bit, equals an independent encoder bit for bit: SYNC, PID, stuffed data, CRC16, EOP), `test_usb_ls_receiver_checks_crc_and_stuffing` (a receiver at 3% clock offset: good packet stored, flipped CRC bit and missing stuffed bit caught), `test_usb_ls_noise_on_one_wire` (noise on dp or dm alone never leaves a wrong byte in a packet counted as good), `test_crc_when_the_sample_is_the_last_clock` (the CRC on rows that sample on their last clock), and the Verilog selfcheck (an independent decoder for 4 engine-made packets; a reference talker at 29 and 31 cycles a bit with good, bad-CRC and unstuffed packets). Cost: about 3,400 µm² per engine (yosys, slow corner, 16-byte FIFOs), no extra cycle; placed 39.8% (was 37.7%) with no setup or hold violations at 60 MHz.

What this is not: a USB device stack. The engine does the line layer (SYNC, NRZI, stuffing, CRC, EOP) at low speed; the host still has to answer tokens with handshakes in time, which the bit-banged host can't do, so the demo is a sender and a sniffer/checker, not an enumerating device.

## 4. Execution semantics (exact, the RTL matches this)

Inputs go through a 2-flop synchronizer. Outputs are registered.

A row runs in three phases:

1. **FETCH**: on this fast test branch (prefetch, Dec 21) 1 cycle: the next row was read from memory while the current one ran (section 4, *Prefetch*). On the hybrid branch `fetch_latency` cycles (engines per memory + 1 = 3: two blocks of two engines, each block taking fixed turns on its own SRAM); 5 on main, where four engines share one SRAM.
2. **SYNC** (only if `sync_edge != none` and this engine is **not** the timing owner): wait for the edge on `sync_lane`. If the watchdog is on and the row isn't `nowdt`, a wait longer than `wdt` cycles raises `TIMEOUT`.
3. **EXEC**, lasting D cycles:
   * cycle 0: apply drives. Owner lanes drive; lanes owned by the other party are released. Open-drain lanes drive 0 or release, never drive 1.
   * **Polarity (N15).** A push-pull lane with its `inv` bit set is inverted at the pin in both directions: the program sees and drives logical levels, the pin carries the opposite. Open-drain lanes ignore `inv`. So SPI CPOL is a lane setting, not a program: modes 0-3 run from `spi_mode0` and `spi_mode1` (CPHA) plus the SCK polarity bit, and the same bit gives inverted UART or an active-high select from the unchanged programs. Host register 7 = {inv[3:0], od[3:0]}.
   * **NRZI (N16).** On a push-pull lane with its `nrzi` bit set (host register 15), a `D` op is line-coded by the USB rule in both directions: the owner sends a data 0 as a level change and a 1 as no change; an observer captures 1 when the level equals the one it saw at its previous sample of that lane, 0 when it changed. Constants `0`/`1` stay raw line states, so one program writes K (start), NRZI data and SE0 SE0 J (end of packet). With `inv` on the second lane of a pair, the same rows drive a differential pair (`asm/programs/usb_nrzi.pasm`). A bit row lasts P + fetch latency cycles, so a receiver set for a bit time T uses P = T - 1 on this fast branch (T - 3 on the hybrid, T - 5 on main). Bit stuffing and the CRC are in hardware too (section 3b, Dec 20).
   * sample instant: observed lanes (other party's `0`/`1`/`D`) are checked. Constants are compared; D lanes capture into the owner party's shift register when `shift` is set; if one party owns two D lanes (a USB pair), the lowest one is stored, the same lane the CRC and the stuffing count use.
   * at the end of the last cycle: shift, FIFO, frame count, counters, branch.

| Engine is... | D (duration) | Sample instant |
|---|---|---|
| timing owner | P | P/2 |
| observer, omode=full | P | P/2 (after the sync edge, if any) |
| observer, omode=half | P/2 + 1 | P/2, then ends at once (ready for the next edge) |
| observer, omode=edge, row has sync | 1 | right after the edge |
| observer, omode=edge, no sync | 1 | no sampling at all |
| observer, omode=track | P | P/2; never waits for `sync_edge`. Every matching edge on `sync_lane` during EXEC re-centres the row: before the sample instant the count restarts at 0 (as if the row began at the edge); after it, the row ends at once |

The last line matters: a listener only checks at a defined instant. Rows that are "the other side is setting up" (I2C data changing while SCL is low) are passed through without checks.

**Errors.** A hard mismatch, a watchdog timeout or an RX overflow increments `err_count`, latches (code, pc, tick, lane) if nothing is latched yet, aborts the row with no side effects, and jumps to the engine's `errvec`. The error vector is per engine: the I2C controller aborts with a clean STOP, while listeners resync by waiting for the next real STOP.

**FIFO stalls.** `ld.X` in role X with an empty TX FIFO holds the row end (outputs keep their values) until the host writes. `st.X` in any role other than X pushes SR_X to RX.

**Details pinned down by the random cross-check (Dec 20).** `test/isa_ref.py` is a model of the timing owner written from this file alone; `test_random_programs_match_isa_reference` runs random rows on the chip and compares the pins, the halt flag and the error flag on every cycle. This file did not say the following, and the chip does exactly this:

* Lane op `-` leaves the lane as it was (still driving the same level, or still released). A lane whose action belongs to the other party is released for the row. Before its first drive a lane is released.
* The owner drives SR bit 7 (MSB first) or bit 0 (`lsb_first`); `shift` moves the register one place at row end. `ld.X` loads the register (and clears its parity flop) at row end.
* `jnz` decrements the counter and jumps while the result is not 0 (`ldc c0,8` + `jnz c0` = 8 passes). `ldc` sets the counter at row end. `jf`/`jnf` test the flag of the last `soft` compare. `halt` stops the engine at the end of the row; the pins keep their levels.
* The parity flop takes each bit as it is shifted out; a parity row drives XOR of those bits (`pareven`) or its inverse (`parodd`) and does not shift.
* Drives are applied at EXEC cycle 0 and held through the next FETCH. The timing owner checks the other party's lanes at EXEC cycle P/2 and sees its own drives 2 cycles late (output register, then the synchronizer), so with P = 1 it still sees the previous row's levels. A check compares the logical level (pin XOR polarity on push-pull lanes).
* A hard error ends the row at the sample cycle; the next FETCH (of `errvec`) starts on the next cycle.

## 5. Assembler syntax (`asm/pasm.py`)

```
label: lane=op@party ... [shift] [sync=lane:edge] [by=A|B] [t=P0|P1|P2|1]
       [obs=edge|full|half|track] [ld.A|ld.B|st.A|st.B] [soft] [frame] [nowdt] [rb]
       [crc] [crcout] [crcclr] [crcchk] [sta]
       [jmp L | jnz c0,L | jnz c1,L | ldc c0,N | ldc c1,N | jf L | jnf L | halt | parodd | pareven]
.lanes cs sck mosi miso     .opendrain scl sda     .bitorder lsb|msb
.period P0 520              .errvec L              .errvec.A L
```

Example, the whole UART (4 rows; TX, RX and checker are the same 4 rows):

```
idle:  line=1@A ld.A ldc c0,8
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=full jnz c0,bit
stop:  line=1@A t=P0 obs=half st.A frame jmp idle
```

Example sizes: UART 4 rows, SPI mode 0 full duplex 8 rows, I2C write with ACK 21 rows (15 for the transaction, 6 for error recovery). All three together use 33 of 256 rows.

## 5b. lab-b specifics

* Fetch latency is NB + 1, where NB is the number of engines on one memory: 3 on this hybrid branch (engines 0-1 on one SRAM, engines 2-3 on another), 5 on main (four engines on one SRAM). The engines of a block take fixed turns on its memory (turn = cycle mod NB). Each engine samples its row NB + 1 cycles after its fetch starts, which always covers one full round, so timing never depends on the other engines. A row of period P lasts P + 3 clocks here, so the shortest row (P = 4) is 7 clocks instead of 9.
* **Prefetch and loop buffer (fast test branch `claude/test-hybrid-fast`, Dec 21).** While a row runs, the engine already asks its memory for the rows that can come next: the target of a `jmp`, else the next row; for a conditional row (`jnz`, `jf`, `jnf`) also the jump target, once the first is in. The memory still serves the engines of a block in fixed turns, so a row is in hand 2 cycles (NB) after its address has stood still. FETCH then takes 1 cycle. To keep timing fixed, a row may only end once both its successors are in hand: `need` = 2 cycles for a row with one successor (including a conditional that jumps to itself), 5 for a conditional with two. **A row lasts max(dur, need) + 1 clocks**, the same for every input and either branch direction: P + 1 for one-successor rows at P >= 2, P + 1 for conditional rows at P >= 5, and 6 clocks for a conditional row below that. So from P = 5 up every row is P + 1 (main: P + 5, hybrid: P + 3). Each engine also keeps its last 4 fetched rows (the loop buffer, round robin). Because a row never ends before `need`, the buffer only shortens a fetch the prefetch did not ask for: the jump to the error vector. That makes error recovery the one place where timing depends on what ran before; normal rows don't. `PF`/`LB` are parameters of `protoemu_engine`/`protoemu_cluster` (0 = the hybrid fetch, used by `tb_selfcheck`), on in `protoemu_hcore`. Proved for the engine (`formal/engine.sby`: a fetch ends within 2 NB + 1 cycles), checked cycle for cycle against `test/isa_ref.py` with random programs.
* **Optimizing assembler (fast test branch).** `asm/popt.py` merges rows that hold the same word and lead to equal rows (DFA minimisation by partition refinement), and turns a fall-through into `jmp` where the next row moved (same fetch wait, so the same time on the pins). It never merges a conditional self-jump with a jump elsewhere (their fetch wait differs) and keeps error-vector rows apart. `formal/equiv_program.py` checks each optimized image against its original on the chip RTL: two cores, the same free pins and host traffic, every lane and host-visible register equal on every clock up to a depth (translation validation, Pnueli et al. 1998, as a bounded model check). On the 22 example programs it saves 1 row of 339: they were written by hand with loops already, and the repeated rows in the I2C programs lead to different places (the ISA has no call/return to share them).
* The program memory is two IHP `RM_IHPSG13_1P_256x48` SRAMs on this hybrid branch, one per block of two engines (256 rows each, 46 of 48 bits used), each read in fixed turns: fetch latency NB + 1 = 3, the same as a flip-flop image, cycle for cycle (`src/protoemu_hcore.v` holds the two blocks; `formal/cluster.sby` proves the turns for one block). Register 0x7F bits 1:0 pick which memories a row write goes to; the reset value 3 writes both, so a host that loads one image runs it on all four engines. Rows are written only while every engine is stopped: command 0x01 takes 5 bytes per row (bits 40-47 written as 0, so every older program and host script works unchanged), command 0x06 takes 6 bytes per row (all 48 bits, needed for `rb` and the USB bits 41-45). The driver picks 0x06 only when a program uses a bit above 39.
* `run` low holds an engine in its reset state and loads `entry`. Register 0x7E starts several engines on the same cycle (bit e = engine e).
* Four engines: engine e's registers are at e*32 + 0..15 (address bits 6:5 pick the engine). FIFO commands take the engine in address bits 1:0. Pin mode 0 gives even engines `uio[3:0]` and odd engines `uio[7:4]`.
* **Lane offset (Dec 19).** Register 14 = {lane offset[3:2], pin mode[1:0]}. With offset k, the engine's lane i uses pad lane (i + k) mod 4 of the pad group its pin mode picks, for driving and for reading. So one program image runs on any lanes: `uart.pasm` (written on lane 0) talks on `uio[5]` with offset 1. Offset 0 is exactly the old mapping. It is a 4-way rotate per engine, not a full crossbar.
* **Two engines on one pad.** Pads are a wired-AND: a pad is driven low if any engine mapped to it pulls low, driven high only if one drives high and none pulls low, and released otherwise. Low wins and two engines never short each other (`formal/top.sby` proves this for every pin mode and offset, together with the input side of the rotation). An engine that drives a 1 which loses to another engine's 0 sees it with `rb` (`test_pad_collision_low_wins_readback`).
* **Bridge (N17, from lab-c).** Register 0x7C, bit e: every byte engine e stores in its RX FIFO moves into the TX FIFO of engine (e+1) mod 4, one per cycle, while the source has a byte and the sink has room. A host access to either FIFO takes that cycle and the bridge waits. On the hybrid branch 0 -> 1 and 2 -> 3 stay inside a block, and 1 -> 2 and 3 -> 0 cross between the two blocks (`src/protoemu_hcore.v`); a crossing byte also waits while the host writes into either engine of the sink's block, since the block shares one write port. Formal P12 (`formal/interposer.sby`, tasks bmc and x30) proves both crossings end to end with the edit rule.
* **Edit rule (idea 3).** Registers 0x78 (m), 0x79 (k), 0x7A (r); bit 7 of 0x7C turns it on. A bridged byte `d` with `(d & k) == (m & k)` goes on as `r`; any other byte passes unchanged. 0xFB reads the number of edited bytes (saturates at 255); a write to 0x7C clears it. No added cycle. Interposer set-ups (programs only): UART one way = 2 engines (listener in pin mode 2 -> talker); UART full duplex = all 4 engines (0 -> 1 and 2 -> 3; the second pair runs the same `uart.pasm` with lane offset 1, so `uart_l1.pasm` is no longer needed); SPI controller -> target = 2 engines (`spi_mosi.pasm` as MON -> `spi_mode0.pasm` as A). The one edit rule applies to every bridged byte.
* **Edge probe (idea 2).** Register 0x77 picks one of the 16 input pins (0-7 `uio_in`, 8-15 `ui_in`); a write also clears the probe. After a 3-flop synchronizer it counts edges (0xF8, saturates) and keeps the shortest gap between two edges in clock cycles (0xF9 low, 0xFA high, 0xFFFF before the second edge). For a UART that gap is one bit time. A write that changes the pad can count the old pad's level against the new one as an edge, so write the same pad a second time to clear it before measuring (`driver/identify.py` does). `driver/identify.py` uses the probe on `ui_in[4..7]`, then runs UART, SPI (modes 0-3: `spi_mosi.pasm`, `spi_mosi1.pasm`, CPOL from the polarity bit) and I2C (`i2c_sniff.pasm`, any transaction) guesses on all four engines in sniff mode and reads their counters. A tie between clean guesses is reported as ambiguous, never as a winner; formal P14 proves the true guess's listener never errs (README, "Never confidently wrong").

## 6. Multiple engines: pins and SRAM (as built)

The Dec 13 sketch here (a per-lane pin map to any pad, owner registers per pad) was not built in lab-b; lab-c has the pin map. What lab-b has is in section 5b: fixed pad groups per pin mode (own nibble, shared `uio[3:0]`, sniff `ui_in[7:4]`, internal loopback bus), a per-engine lane offset, and a wired-AND rule where two engines share a pad (`formal/top.sby`). The SRAM question is settled: single-port SRAMs read in fixed turns (deterministic, FL = engines per memory + 1, `formal/cluster.sby`); this hybrid branch uses two of them with two engines each. The loopback mux is pin mode 3.

## 7. Host interface (as built)

The host (an RP2350 on the TT board) is an SPI controller on `ui_in[0]` SCK, `ui_in[1]` CS_n, `ui_in[2]` MOSI, with MISO on `uo_out[0]` (mode 0). Each transfer is: command byte, address byte, data bytes.

| Command | Meaning |
|---|---|
| 0x01 | write program rows from row `addr`, 5 bytes per row, little-endian (bits 40-47 = 0) |
| 0x06 | write program rows from row `addr`, 6 bytes per row (all 48 bits) |
| 0x02 / 0x03 | write / read registers from `addr` (auto-increment) |
| 0x04 / 0x05 | push to / pop from engine `addr`'s TX / RX FIFO |

Registers: engine e at 0x20*e: 0 role, 1-2 P0, 3-4 P1, 5-6 P2, 7 {polarity mask, open-drain mask}, 8 lsb_first, 9 errvec, 10 entry, 11-12 watchdog, 13 run, 14 {lane offset[3:2], pin mode[1:0]}, 15 {CRC16[5], bit stuffing[4], NRZI lane mask[3:0]}. Status at 0x80 + 0x20*e: pc, err_count, valid_count, flags, err_pc, err_tick, {tx_full, run}, RX level, TX level (bytes). Global: 0x77 probe pad, 0x78-0x7A edit rule, 0x7C bridge mask + edit enable, 0x7E run mask, 0xF8-0xFA probe results, 0xFB edit count, 0xFC FIFO depth, 0xFF ID (0xB2). `src/project.v` has the full list.

Writing a program after fabrication is just writing rows: this is the post-fab programmability the rules ask for.

## 8. Sizing

* **One engine** (Dec 20, 16-byte FIFOs, USB helpers, no host logic): yosys maps it to about **50,600 µm²** of IHP SG13G2 standard cells at the slow corner (1.08 V, 125 °C), before placement; the USB helpers add about 3,400 µm² of it, parity about 790, readback about 180.
* **Program memory**: two IHP `RM_IHPSG13_1P_256x48` SRAM macros, 70,850 µm² each, one per block of two engines (hybrid branch).
* **Placed** (gds workflow, 8x4 tiles, 60 MHz): 46.3% utilization on the hybrid branch at 3270543 (two SRAMs, bridge across the blocks), no wiring errors, 70.8 MHz at the slow corner (main: 39.8%, 64.0 MHz).
* **Top speeds** (shortest row 7 clocks at 60 MHz, P = 4; main's rows are 9): UART about 8.6 Mbaud (one row a bit), SPI SCK about 4.3 MHz (two rows a period), I2C about 2.6 MHz. Each is about 29% above main.

## 9. Constraints found while testing

* A row that samples with no edge to sync on needs P >= 4 (output register plus the 2-flop synchronizer is 2 cycles, and the sample point is P/2). The exhaustive single-row lemma test checks this boundary.
* UART back-to-back frames need the listener's rows after the mid-stop sample to be few (they are: 1 row). At realistic periods (520 cycles per bit) the margin is huge; at tiny test periods it was not, which is how this was found.
* An I2C "setup" row where the other party's value isn't valid yet uses `soft`, so the early sample can't raise a false NACK. **OPEN:** a dedicated "drive, don't check" op would be cleaner, but costs an op encoding (there are only 4).
* With 16-deep RX FIFOs (Dec 19, was 4) a sniffer storing both SPI directions can hold 8 frames between host reads.

* **PS/2, a protocol the ISA was not designed for** (`ps2_rx.pasm`, `ps2_tx.pasm`). It first ran from the assembler alone (7a08fad): the device-made clock (listeners sync on CLK edges, and `by=B` hands timing to the device for host-to-device frames), open-drain CLK and DATA, request-to-send and the device's ACK all fit. Odd parity did not: there was no XOR across shifted bits, so host software had to make and check the bit. **Parity rows (Dec 18)** close that gap: each shift register has a parity flop that XORs in every bit it sends (owner) or captures (observer), cleared by an `ldc` row, a load into that register or an error. A row with ctl `parodd` (9) or `pareven` (10) makes every `D` lane carry the parity bit instead: the owner drives it, an observer checks it at the sample instant (a mismatch is an ordinary hard error, or sets the flag with `soft`). A parity row never shifts, so the bit can span several rows. Cost: 2 flops and a few gates per engine (yosys: +790 µm² per engine), no row-width change, no extra cycle. The same rows give UART 8E1/8O1 (`uart_8e1.pasm`). A device that must notice the host inhibiting CLK mid-frame can now do it with `rb` on its CLK rows.
* **I2C register read** (`i2c_read.pasm`, Dec 18, no RTL change): write-then-read with a repeated START, the target's data bits owned by party B (SR_B), the controller's ACK on every byte but the last and NACK on the last (`st.B jnz c1` picks the path). SCL low is 2 rows of P0 and high 1 row of P1, so the two halves are set apart: P0 = P1 = 45 gives 400 kHz (low 1.67 us, high 0.83 us), P0 = 175 and P1 = 235 give 100 kHz (low 6.0 us, high 4.0 us), both measured in the testbench against the I2C minimums.
* **Clock stretching, controller side** (`i2c_read_cs.pasm`): an edge wait can't do it, because the controller lets SCL go in one row and the rise reaches its synchronizer while it is still fetching the next row, so the edge is missed. Instead the controller polls the level: a row where SCL belongs to party B with `soft` and `jf` to itself checks SCL every FL+1 cycles until it is high (no watchdog on this wait). The high row then uses `obs=half` for listeners so a late poll can't miss the next fall. **Target side (Dec 19, needs `rb`):** `i2c_read_ts.pasm` lets an engine target hold SCL low itself (a row owned and timed by B) while it loads its next byte; with an empty TX FIFO the load stalls and SCL stays low until the host pushes the byte. The controller's wait rows read back its own SCL with `rb`. Tested at 400 kHz, 100 kHz and random timings with stretches of 2,800 to 3,400 cycles; the plain `i2c_read.pasm` fails the same late-data case.
* After a bad PS/2 frame, a listener resyncs at `idle` and reads the frame's leftover stop clock as a false start, so one bad frame counts 2 errors; the next frame is clean.
* Host-to-device PS/2 data changes after the CLK fall, so a constant on a fall row must be checked with `obs=half` (sample half a period after the edge), not right at the edge.

* **Re-arm time on the fast test branch (formal P14 re-derived for prefetch, Dec 21).** With FETCH at 1 cycle the UART and SPI listeners are ready again 2 clocks after a frame ends (G = 2, the smallest gap the check can state; G = 1 never reaches the check, so it would pass for nothing), so back-to-back UART frames at the top speed are caught. Still 1 cycle on the waiting row (W = 0 fails, the `MUT_W` bite check). For the I2C sniffer the repeated-START check is now stricter: besides no error and being back in time, the sniffer must pass through its repeated-START row (`saw_sr`); without that, a pulse too short to see at all also passed. With it, SCL high 10 clocks around the repeated START passes and 9 fails (the non-vacuity check fails as it must); the hybrid needed 16 with the older, weaker check.
* **Re-arm time after a frame (formal P14, re-derived for the hybrid's 3-cycle fetch, Dec 21).** A listener counts a frame and then needs a few rows to get back to the row that waits for the next one. With 7-9 clocks a bit the UART and SPI listeners are ready again after 8 idle clocks (7 fails; main, with 5-cycle fetch, needs 16), so back-to-back frames at the top UART speed are still missed, but by less (at ordinary baud rates half a stop bit is far longer than that). A listener is ready 1 cycle after it reaches its waiting row (0 fails). `i2c_sniff.pasm` needs SCL high 16 clocks around a repeated START (15 fails; main needs about 25; I2C asks 36 at 400 kHz and 16 at 1 MHz Fast-mode Plus, so on the hybrid Fast-mode Plus repeated STARTs are covered).

## 10. Open decisions for Ansh

1. Row width: decided, 48 (the IHP 256x48 SRAM); 46 bits used (40 + `rb` + 5 USB bits).
2. FIFO depth: decided, 16 per direction (Dec 19); one parameter to change.
3. Fixed-slot vs arbitrated SRAM fetch: decided, fixed turns (built, proved in `formal/cluster.sby`).
4. Clock stretching for I2C: done on both sides (`i2c_read_cs.pasm`, `i2c_read_ts.pasm`).
5. `readback` bit: done (row bit 40).
6. Number of engines: 4 built (an 8-engine test branch is on hold).
7. Whether MON should compare data against expected bytes in hardware, or leave data checking to the host.
8. The "either" party tag from strategy #1 (see STRATEGIES.md: I propose dropping it).
