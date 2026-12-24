# First score: the locked programs against Gemini's signals

Run once, Dec 24, 2026, by the rule in SCORING.md, on the simulated frozen chip. **4 PASS, 6 PARTIAL, 0 FAIL.** Raw output: first_score/. This score stands. Later fixes are scored apart.

| # | Protocol | Talk | Listen | Verdict |
|---|---|---|---|---|
| 1 | RATCHET-1 | PASS (read by Gemini's own decoder, 100/100) | PASS 300/300 | PASS |
| 2 | CHORD-2 | PASS 300/300 | FAIL: 296 of 300 messages read | PARTIAL |
| 3 | TOGGLE-GATE | PASS 100/100 | PASS 300/300 | PASS |
| 4 | PINGPONG-1 | PARTIAL: read 300/300, same signal 292 | PARTIAL: read 300/300, same signal 246 | PARTIAL |
| 5 | TRIAD-3 | PASS 100/100 | PASS 300/300 | PASS |
| 6 | SCISSOR-2 | FAIL: 63 of 300 read | PARTIAL: read 300/300, same signal 201 | PARTIAL |
| 7 | ECHO-CRC-1 | FAIL: 299 of 300 read, same signal 278 | PARTIAL: read 300/300, same signal 299 | PARTIAL |
| 8 | QUAD-WEAVE-4 | PASS 100/100 | PASS 300/300 | PASS |
| 9 | TALLY-BUS-3 | PARTIAL: read 300/300, same signal 0 | PARTIAL: read 300/300, same signal 228 | PARTIAL |
| 10 | CHRONO-KNOT-4 | PARTIAL: read 300/300, same signal 0 | PARTIAL: read 300/300, same signal 6 | PARTIAL |

Every wrong check byte was refused, 100 of 100 for all ten. One-way senders ran once per message, everything else at the three clock scales.

## Why each miss, and does the spec text settle it?
* **2, listening.** Our program's fault. With the sender 1% fast and about 11 equal bits in a row, DATA changes earlier than the program looks for it (4 messages lost, 13 more with one ACK level over 15%). With equal clocks 100 of 100 are the same signal. NOTES.md said this needed 5 or 6 equal bytes. That was wrong.
* **4.** All misses are at 1% clock error, after nibbles 1111, where the sender makes no edge to follow (NOTES 4c). With equal clocks both ways are the same signal, 100 of 100.
* **6, sending.** Our program let DAT go back to 0 during the REQ pulse. Gemini holds the last bit until the next one. The text says nothing about DAT there, so it doesn't settle it. The replay counts the replies from the sender's last change, so the early change of DAT also brings the replies too early, and most messages break off.
* **6, listening.** Read right every time. The REQ pulses drift by more than 15% when the clocks differ and DAT stays the same for long, because Gemini's sender doesn't wait for them (6b).
* **7, sending.** All misses are at 1% clock error (22 of 200 runs). In runs of bits where the sender makes no visible edge, Gemini's echoes drift away from the slots (7b). One message broke off.
* **7, listening.** One run had a gap just over 100 ns where the two sides take turns.
* **9, sending.** The sender goes on about 120 ns after it sees ACK go back to 1, 19% of a 600 ns level. The text gives no reaction time. Gemini's signal has none.
* **9, listening.** ACK comes up to 94 ns off, 15.8% at worst.
* **10.** Our programs let TX and RX go back to 1 after their time. Gemini holds both until their next bit. The text gives 400 ns for each and doesn't say what comes after, so it doesn't settle it. Bits, parity answers and CHAL are right in every run.
