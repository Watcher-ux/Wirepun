# Blind protocol test: the rules

Version 1, Dec 23, 2026. These rules, both lists and the judge are fixed together by the hash in `LOCK.sha256`. Any later change gets a line at the bottom with its date and reason, and a new hash.

**The question:** can the chip, unchanged, run protocols nobody designed it for?

## 1. The lists
- **List 1, the main one:** every decoder in `libsigrokdecode4` 0.5.3-4build3, the sigrok package in Ubuntu 24.04. 111 entries. All of them are in `LIST1.tsv`, also the ones that are out.
- **List 2, the extra one:** every device in `rtl-433` 23.11-1build1, the same Ubuntu's reader for weather sensors, remotes and meters. 244 entries, all one wire. Many share the same few ways of coding a bit, so its score is always given apart and never added to list 1.
- `make_list.py` writes both files from the installed packages, so anyone can check that nothing was left off.
- PS/2 and the raw bit stream were our own picks before this test and count for nothing here.

## 2. What is out, decided now
An entry is out only for one of these, and `LIST1.tsv` gives the reason for each:
- **Not a protocol (8):** it measures or filters a signal.
- **Not blind (6):** the repo already runs it.
- **Too many wires (4):** the chip has 8 two-way wires, plus 4 that only send and 4 that only listen, so at most 12 in one direction. One of the four is the same bus listed twice.

Nothing is out for these:
- **Speed:** the chip's shortest level is 3 clocks, 50 ns at 60 MHz. Two entries have a fixed clock faster than that. They are tried slowed down and can't score above PARTIAL.
- **Memory:** the chip holds 256 rows for each pair of engines. A program that doesn't fit is a FAIL.
- **Voltage:** sigrok reads logic levels, so that is what is judged. The results say so where a real bus needs a driver chip, a coil or an LED.

## 3. The chip is frozen
- No program for a listed entry is written before the Verilog is frozen. The commit and a hash of `src/*.v` go into `CHIP.json`, and the judge refuses any other chip.
- Between this list and the freeze only the two bug fixes in `golden_model/results/fixes_tried.diff` may go in. They come from the golden model, not from the list. Anything else that changes in the Verilog is named in the results.
- After the freeze only these may change: programs, what the assembler reads, and what the host sets (registers, chip clock up to 60 MHz, which pins).
- If a run shows a chip bug, the chip stays as it is and the entry gets the score it got.

## 4. The order
- All entries that fit are tried, so there is no sample to pick. The order is drawn, so that if time runs out, what was done is still a random part of the list.
- The draw uses drand, a public random number service that nobody can predict. When Ansh says go, the first round after the next full UTC hour is written here, before it exists. `order.py` turns its number into the order.
- Part 1 is the 46 wire signals, part 2 the 47 message formats that run on top of another wire, part 3 is list 2.
- They are done in batches of 8. Every batch is published before the next one starts. Later programs may learn from earlier ones.

## 5. The cards
A card says what an entry must do: wires, speed, the messages, the timing limits and what the outside reader must print.
- Cards are written from the protocol's own documents, a batch at a time, and their hashes are written down before any program of that batch.
- One session writes the cards, another writes the programs. The program writer gets the card's description, not its reference signal.
- The card's own signal must first be read correctly by the outside reader. If not, the card is wrong and gets fixed; that is never held against the program.
- A card may only be changed after its program is seen if it goes against the protocol's documents. The change is listed.

## 6. The judge
- sigrok judges list 1, rtl_433 judges list 2.
- **Talking:** the chip sends 20 random messages and the outside reader must read all 20 exactly, inside the card's timing limits.
- **Listening:** the chip is played 20 random messages from the card, with the sender's clock off by up to 1% (or what the card says), and must hand the host the right bytes, with no error raised.
- The messages come from a hash of the submitted files. Nobody can know them before the files are final, and anyone can make them again.
- Where a sigrok reader has a fault of its own and can't read a correct signal, a second reader is written from the documents and the result is marked "own reader". (The PS/2 reader in this version is one: it waits for a twelfth clock.)

## 7. The score
| | |
|---|---|
| **PASS** | Talking and listening both 20 of 20, at a speed the protocol allows. Where a protocol only makes sense one way, the card says so before the program exists. |
| **PARTIAL** | One of the two, or both but slowed down, or with part of the signal made by the host. |
| **FAIL** | Neither, or the program doesn't fit. |
| **NOT TRIED** | Time ran out. |

- **The host may not draw the signal.** It hands over the message's own bytes and at most two fixed bytes, declared in `host.py`. Clocks, start and stop bits, pulse lengths, stuffing and line codes must come from the program. The judge counts the bits, and more than that caps the score at PARTIAL. The same holds for listening: the chip hands over the message, not samples of the wire. Otherwise one program that plays back a drawn wave would "run" everything.
- The host may work out a checksum. The results say where it did.
- Also noted for each PASS: whether one program did both directions, how many rows it took, and whether it was a program the repo already had.

## 8. Tries
At most 3 judged tries an entry, each on new messages. The program writer may simulate as much as they like in between. The results give the score of the first try and of the best one. The judge is open, so nothing but honesty stops a writer from running it in private; anything run that way on the final files counts as a try.

## 9. What is published
Everything: the lists, cards, programs, every try, and the entries that failed or weren't tried, in one table. The headline is the list 1 signals (PASS out of 46), with the 47 message formats as a second number.

## 10. What this test does not show
- **"Blind" is about the chip, not the author.** The design was done before the list was made. But the programs are written by an AI that has read about most of these protocols, and so are the cards and the judge. An outsider's programs would be a stronger test.
- The list was made by a session that knows the chip. Taking a whole catalogue, with fixed reasons for leaving entries out, is the guard against picking easy ones.
- It is simulation of the chip's Verilog, not real hardware, and real buses are noisier.
- sigrok is lenient on timing. The card's limits cover what its author wrote down, not every line of a standard.

## Changes
- **Dec 23, 2026, before the draw and before any program. Section 4, "Every batch is published before the next one starts":** each finished batch is instead stored in a private repo (protoemu-lab-a) before the next one starts, so GitHub dates it, and all batches are published together at the end. Reason: the results stay private until the test is complete. Nothing else changes: every try and every failure is still published. The first version of these rules is locked in `LOCK.v1.sha256`.
- **Dec 23, 2026, 23:10 UTC, before the draw and before any program. The chip is frozen** at lab-b `main`, commit 345da4c (`CHIP.json`). Compared with 1d9db76, the version the judge was tried on, its Verilog differs in the two bug fixes section 3 allows and in comments, nothing else.
- **The draw uses drand round 6754646**, due Dec 24, 2026 at 00:00:00 UTC, the first after the next full hour. The two locks before this one are in `LOCK.v1.sha256` and `LOCK.v2.sha256`.
- **Two additions to the tools, also before the draw.** The judge can now use the "own reader" that section 6 allows, and prints in every result which reader judged it. And the program writer gets a practice tool: it uses the half of the card without the reference signal, sends practice messages that are never the judged ones, and for listening plays back what the writer's own program sent. Practice is not a judged try. The writer never runs the judge itself.
- **Dec 24, 2026, after batch 1's programs were written, before any judged try. One fix to how the judge records:** the chip's pins float up until its engines start, and the recording showed that. On a wire that rests low, the recording therefore opened with a fall that is not part of anyone's signal, and one sigrok reader (rc_encode) takes it for data, also when the judge plays its own correct signal. The recording now shows a wire at the card's resting level from the beginning, if it gets there within 100 clocks of the start. The program writer found it in practice: rc_encode would have scored 0 of 20 both ways without this fix. It holds for every entry, the trial with its controls was run again and came out the same, and the lock before it is kept in `LOCK.v3.sha256`.
