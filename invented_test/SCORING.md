# Pass rule for Gemini's ten protocols

Written after reading Gemini's checker and before any program was run against it. Locked in SCORING.sha256 together with checker/score.py. It isn't loosened after a result is seen. The first run is the first score. A program fixed later gets a second score beside it.

## What is Gemini's and what is ours
* **Gemini's:** checker/sealed_checker.py, unchanged. Used from it: encode() as the reference signal for all ten in both directions, its check-byte functions, its 100 messages (seed 20261224), its three clock scales (1.0, 1.01, 0.99), its 15% tolerance (_within), and its decode() for RATCHET-1, the only protocol for which it has a real one.
* **Ours:** this rule, the comparison, the simulated chip, the side that plays Gemini's signal, and a small reader for the other nine. For those, Gemini's file compares encode() with itself, so it holds no judge of its own.
* The programs are the ones in LOCK.sha256, locked before the checker was opened.

## Talk: the chip sends
* 100 messages. For protocols with replies each is run at the three scales (300 runs), with Gemini's replies on Gemini's clock. A one-way sender has nothing to run at another scale, so 100 runs.
* A reply comes exactly when Gemini's list has it, counted from the event just before it in the list: the sender's last visible change or the replier's own last event. Gemini's list knows no reaction time, and neither does this replay.
* **Read right:** the message is on the wires. RATCHET-1: Gemini's decode(). Others: our reader (bits in the middle of their slots, CHORD-2 at the ACK fall, TALLY-BUS-3 by counting pulses, CHRONO-KNOT-4 before the clock's fall).
* **Same signal:** see "Levels".

## Listen: Gemini's side sends
* 300 runs. Gemini's sender events are played at the three scales, down its time line, without waiting for the chip.
* **Read right:** the host gets the message and the chip counts no error.
* **Answers right:** in the middle of every slot in which the receiver has to drive, the wire has Gemini's level.
* **Same signal:** see "Levels".
* **Wrong check byte:** Gemini's encode() with one bit of the check byte flipped, 100 messages. All must be refused. (The damaged signals in Gemini's own self-test are only compared with its own list, so they can't be used on a chip.)

## Levels
* Gemini's list is turned into the levels on each wire. An entry that changes no level is left out, since nothing on a wire shows it. "Z" and an open-drain 1 are a wire let go, which reads 1.
* Every wire must show the same levels in the same order, each within 15% of Gemini's length. 15% is Gemini's own figure, from the RATCHET-1 text and its _within(). It covers the 1% clock error and all reaction time; there is no extra allowance. The rest before the first change and after the last isn't measured.
* A spike under 100 ns isn't a level (100 ns is the shortest level the specs allow). It is joined to the level before it, and the number of runs that had one is reported.
* If Gemini's signal holds a wire where our reading let it go, or the other way round, that is a miss, also where the spec text says nothing. Whether the text settles it is said beside the score.

## Verdict
| | each direction |
|---|---|
| PASS | every run: read right, answers right, same signal, no error; and every wrong check byte refused |
| PARTIAL | every run: read right, answers right, no error, wrong check bytes refused; but some level differs in order or length |
| FAIL | any run in which the message or an answer is wrong, or the chip reports an error |

A protocol: PASS if both directions pass. PARTIAL if at least one direction is PASS or PARTIAL. FAIL if both fail. Counts are given with every verdict.

## Known before the run
The rule was written by the same writer as the programs, who by then had read the checker and knew the timing seen in practice. So three misses can be foreseen from reading alone: Gemini holds DAT of SCISSOR-2 through the REQ pulse, and TX and RX of CHRONO-KNOT-4 until their next bit, where NOTES.md let them go back to rest. Replies in TALLY-BUS-3 and ECHO-CRC-1 may be too slow for 15%. The rule was not bent around either.

If checker/score.py itself turns out to be faulty, the fault and both results are written down.
