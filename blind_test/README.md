# 93 outside protocols on the frozen chip

I took every protocol on [sigrok](https://sigrok.org)'s list, 111 of them, and left out the 18 that don't fit the chip, each with its reason in the lists. The other 93 were tried on the frozen chip (commit 345da4c), in an order drawn from a public random number. Only programs and settings changed.

| | Pass | Partial | Fail |
|---|---|---|---|
| Real wire signals (46) | 41 | 5 | 0 |
| Message formats on top of another wire (47) | 46 | 1 | 0 |

The wire signals are the real test. Many of the message formats need no new program, only other bytes, so they are counted apart. The score of each entry is in [RESULTS.md](RESULTS.md), and what each test leaves out is in [NOTES.md](NOTES.md).

The six partials:

* **LPC and AC'97** have clocks too fast for the chip and ran slowed down.
* **The parallel bus, the 7-segment display and AUD** work both ways, but the host has to pass a few bits more than the message.
* **The SD card over SPI** listens fully and got 18 of 20 when sending.

## How it works

A card (`cards/`) describes one protocol: its timing, its messages and a correct signal. A program (`programs/`) is written for the chip. The judge (`judge/`) then simulates the chip's own Verilog and sends 20 messages each way. When the chip talks, sigrok has to read the message from its pins. When it listens, it has to read a signal that sigrok reads too. [RULES.md](RULES.md) has the full rules.

## Limits

* It is all simulation.
* "Blind" is about the chip, not the writer. The design was done before the list was made, and only two bug fixes went in between the list and the freeze. But the same AI wrote the cards, the programs and the judge.
* Each entry was tried once, with one ordinary kind of message. That is not its whole standard.
* A few entries use a reader of my own or an adapted one, where sigrok misread a correct signal. RESULTS.md marks them "own reader".
* When the chip has to answer, as in JTAG, the host had sometimes loaded the answer early. A live JTAG check got 0 of 20.
* The judge was changed once, before the first judged try: it recorded a false edge at start-up. Without that change `rc_encode` would have failed.

**A fault in the judge that I found afterwards.** That change can also wipe out a real first bit, if the bit starts and ends within about 100 clocks of the start. RULES.md says the try-out in `trial/` came out the same after the change. It doesn't: its SPI program now gets 17 of 20 when sending, so `trial/run_trial.sh` ends in `TRIAL FAILED`. With that one step corrected it gets 20 of 20. I then ran all 93 again, both with the judge as published and with the step corrected. Every score was the same, and the fault touched none of the messages. The judge here is the one that gave the scores, unchanged.

## Rerun it

On Ubuntu 24.04 you need `apt install verilator sigrok-cli rtl-433` and Python 3 with `numpy`. From the top folder of this repo:

```sh
export LAB_B=$PWD
sh blind_test/judge/build.sh        # the chip, about half a minute
python3 blind_test/judge/judge.py blind_test/cards/can.py blind_test/programs/can
```

Put any id from [ORDER.tsv](ORDER.tsv) in place of `can`, and compare with `results/can.try1.json`. The messages are drawn from a hash of the card and the program, so a rerun repeats the same test and isn't a new try. All 93 take about 20 minutes on one core.

To check that nothing changed since the locks:

```sh
cd blind_test
sha256sum -c LOCK.sha256                      # rules, lists and judge
```

`BATCHES.md` holds the hash of each card, taken before its program was written.

## Files

| Path | What |
|---|---|
| `RULES.md`, `NOTES.md`, `RESULTS.md` | the rules and their changes, notes on single entries, the scores |
| `LIST1.tsv`, `LIST2.tsv`, `ORDER.tsv` | every entry, with the reason for each one left out, and the order drawn |
| `cards/`, `briefs/`, `programs/`, `results/` | the cards, the part of each card the program writer saw, the programs, every judged try |
| `judge/`, `trial/`, `tools/` | the judge, its try-out with good and bad programs, small helpers |
| `CHIP.json`, `LOCK*.sha256`, `BATCHES.md` | the frozen commit and all hashes |

sigrok (GPL-3+) and rtl_433 (GPL-2+, used by the try-out) run as separate programs. None of their code is in this folder. The symbol table in `cards/ook.py` is the one the RadioHead library uses for on-off keyed radio.
