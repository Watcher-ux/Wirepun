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
| Row width | 40 bits, 4 lanes | 48 bits, 6 lanes + readback bit |
| Program memory | **one shared image**, 64 x 40 | one private image per engine, 32 x 48 each |
| Fetch | fixed turns, always 3 cycles | private port, always 2 cycles |
| Listener timing | **`obs=track`: re-centre on every edge (N14)** | fixed timing from the sync edge |
| Pins | fixed nibbles + modes (own, shared, sniff, loopback) | per-lane pin map to any pad or internal net |
| Best at | one program serving talker and listener; long or drifting streams | wide buses, I2C arbitration and clock stretching, unrelated programs per engine |

Why share: in a round trip, a self-test or a sniffer, both engines run the
same rows. One copy halves the program memory, which is the biggest block on
the die. Fixed turns keep every fetch at exactly NENG + 1 cycles, so timing is
deterministic and the RTL stays cycle-exact with the model.

Why track: a listener that only aligns on the frame start drifts by the clock
mismatch on every bit. Re-centring on each data edge removes the drift
whenever the data has edges. On a continuous 64-bit stream
(`asm/programs/stream.pasm`) the listener survives **±5.0%** clock mismatch with
`obs=track` against **±0.5%** with fixed timing (`tests/test_n14.py`). UART is
no worse (start-bit alignment already limits a frame to 10 bits).

## What's in the repo

| Path | What |
|---|---|
| `src/protoemu_engine.v` | one engine (role-tagged rows, `obs=track`, async `rst_n`) |
| `src/protoemu_cluster.v` | NENG engines + one shared program memory, fixed turns |
| `src/protoemu_spi.v` | host SPI target (mode 0) |
| `src/project.v` | `tt_um_watcher_protoemu_b`: registers, program loader, pin modes |
| `model/protoemu.py` | cycle-accurate Python reference model |
| `asm/pasm.py`, `asm/programs/` | assembler; UART, SPI mode 0, I2C write, NRZ stream |
| `tests/` | model tests (pytest + hypothesis): round trips, broken waveforms, N14 |
| `test/engine/` | RTL vs model, cycle for cycle (3 engines, 450 random programs per seed) |
| `test/test.py` | top-level tests through the pins only (also run on the gate-level netlist) |
| `synth/` | yosys area estimate against the IHP SG13G2 liberty |

## Numbers (Dec 13 2026, yosys + abc, typical corner, before placement)

* One engine: 1,675 cells, about 27,300 µm².
* Whole top (2 engines, 64 x 40 flop image, SPI host, registers): 12,794 cells, about 300,300 µm².
* 8x4 tiles are about 1,000,000 µm², so this is about 30% before placement and routing.

## Status and open decisions

* **Program memory is flip-flops (64 rows) for now.** The IHP SRAM macro choice
  is still open; with a macro the image grows to 256 rows and FL may change.
* Clock: `src/config.json` still has the template's 20 ns (50 MHz). The board runs
  at 60 MHz; tighten to 16.6 ns once a hardened run shows the slack.
* The GDS viewer job is skipped while the repo is private (GitHub Pages isn't
  available); it runs again once the repo is public.
* Not yet here: formal proofs, USB helpers, the multi-engine identifier.

## Run it

```
pip install -r test/requirements.txt hypothesis
python -m pytest -q tests            # model
python test/engine/run.py            # RTL vs model
cd test && make selfcheck            # pure Verilog: UART, SPI, I2C round trips (self-checking)
cd test && make                      # top level, through the pins (cocotb)
sh synth/synth.sh                    # area
```

## AI use

Drafted with Claude (Anthropic) from Ansh's design notes and strategy log: RTL,
model, assembler, programs, tests and this README. Ansh reviews and decides.
