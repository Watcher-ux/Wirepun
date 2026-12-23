# Architecture

How protoemu is built, and why. [ISA.md](../ISA.md) has the exact rules; this page has the reasons.

## A row is one step of a protocol

A program is a list of 48-bit rows, and a row lasts one step, such as one UART bit or half an SPI clock. It says, for each of four lanes, what happens (`0`, `1`, a data bit, or nothing) and **which party does it**. It also holds one shift, one FIFO move, one counter or branch action, and how listeners line up in time.

Naming the owner in the row is what lets one program serve every role. The engine compares the owner with its role register:

| The engine is | On its own lanes | On the other party's lanes |
|---|---|---|
| A or B | drives | releases the wire, checks constants, captures data |
| MON | has none | checks and captures everything |

Direction comes from ownership, so there are no direction registers, and a sniffer can never drive by mistake.

## Walkthrough

1. **Write.** `asm/programs/uart.pasm` is four rows. `python3 asm/pasm.py` turns it into 48-bit words.
2. **Load.** The host writes the rows over SPI. By default both memories get the same image.
3. **Give roles.** Engine 0 is A, engine 1 is B, engine 2 is MON. They run the same rows.
4. **Run.** The owner drives at the start of the row. Everyone else samples in the middle. The host pushes bytes into engine 0 and reads them out of engine 1.
5. **Check.** A mismatch stops the row, adds to the error count, saves where it happened, and jumps to the program's error row.

## Choices and reasons

* **Two memories, two engines each.** Engines take fixed turns on their memory. Halving the engines per memory halves the wait, and a second SRAM macro still fits.
* **Every row has a fixed length.** Bit timing is counted in rows, so a row that could take a different time on different runs would put jitter on the wire. That rules out an ordinary cache, where a hit or a miss depends on what ran before.
* **Prefetch that waits for both ways.** While a row runs, the engine reads every row that could come next, and the row can't end before they have all arrived. Letting it end as soon as the taken one arrived would be faster for very short rows, but the length would then depend on the data.
* **A four-row loop buffer.** Under fixed timing it only shortens the jump to the error row. It costs about 72,000 µm².
* **Speed matters only at the top.** At 115,200 baud a bit is 521 clocks and the fetch is one of them. A faster fetch raises the highest bit rates, and nothing else.
* **Listeners re-centre on every edge** (`obs=track`). A listener that lines up only on the start of a frame drifts by the clock mismatch on every bit.
* **One input flop before the logic.** The usual two would delay every sample by a clock. A pin that changes just as it is sampled has the rest of that clock to settle before the result is used.
* **NRZI, polarity and parity are lane settings or row flags.** They apply to whoever runs the row, so the talker, the listener and the checker always agree on the coding.
* **Shared pads are a wired-AND.** Low wins, so two engines on one pad can't short each other, and I2C-style arbitration works between engines.
* **The optimizer can't pack rows.** Every row is a time step on the pins, so only rows that are truly equal can be merged. On the hand-written examples that saves 1 row of 339.

## Size

Layout before the two bug fixes (commit 1d9db76): 64.7% of the 8x4 tiles. The two SRAM macros are 70,850 µm² each. Logic is about 404,000 µm² (yosys, before placement).

Earlier builds, kept as tags: one SRAM shared by four engines (`fallback-main`, 39.8%, 64.0 MHz slow corner), prefetch without the loop buffer (`backup-prefetch-only`, 51.9%, 67.3 MHz), and two 8-engine tries that did not finish layout (`backup-8eng-8byte`, `backup-8eng-4byte`).
