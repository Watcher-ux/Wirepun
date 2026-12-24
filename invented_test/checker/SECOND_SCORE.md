# Second score: after the fixes

This is a separate result. The first score in FIRST_SCORE.md stands and is the one that says how the chip did blind.
These programs were changed after Gemini's checker had been opened and the first misses had been read, so this score is not blind.

- Same chip, same checker, same rule (SCORING.md), same judge program. None of them changed.
- The fixes were tried only on messages of our own, then locked in LOCK_V2.sha256 (2026-12-24T08:14:26Z), then scored once.
- Six programs did not change (1, 3, 4, 5, 7, 8). They were not run again and keep their first result.

| # | Protocol | Talk: first | Talk: second | Listen: first | Listen: second | First | Second |
|---|---|---|---|---|---|---|---|
| 1 | RATCHET-1 | PASS | not changed | PASS | not changed | PASS | PASS |
| 2 | CHORD-2 | PASS | PASS 300/300 | FAIL, 296 read | PARTIAL, 300 read, 243 same signal | PARTIAL | PARTIAL |
| 3 | TOGGLE-GATE | PASS | not changed | PASS | not changed | PASS | PASS |
| 4 | PINGPONG-1 | PARTIAL | not changed | PARTIAL | not changed | PARTIAL | PARTIAL |
| 5 | TRIAD-3 | PASS | not changed | PASS | not changed | PASS | PASS |
| 6 | SCISSOR-2 | FAIL, 63 read | PARTIAL, 300 read, 261 same signal | PARTIAL, 201 same signal | PARTIAL, 298 same signal | PARTIAL | PARTIAL |
| 7 | ECHO-CRC-1 | FAIL, 299 read | not changed | PARTIAL | not changed | PARTIAL | PARTIAL |
| 8 | QUAD-WEAVE-4 | PASS | not changed | PASS | not changed | PASS | PASS |
| 9 | TALLY-BUS-3 | PARTIAL | PARTIAL, 300 read, 0 same signal | PARTIAL, 228 same signal | PASS 300/300 | PARTIAL | PARTIAL |
| 10 | CHRONO-KNOT-4 | PARTIAL, 0 same signal | PASS 300/300 | PARTIAL, 6 same signal | PASS 300/300 | PARTIAL | PASS |

First score: 4 PASS, 6 PARTIAL, 0 FAIL. Second score: 5 PASS, 5 PARTIAL, 0 FAIL.
Wrong check bytes refused after the fixes: 100 of 100 for 2, 6, 9 and 10.

## What changed

- **CHORD-2, listening.** The first program timed each bit from the last change on DATA, so a long run of equal bits with a clock 1% off could lose a bit. The new one looks for a change every 6 clocks during the hold and starts the next bit from it. All 300 messages now arrive.
  What is left: when it corrects itself, one ACK high is up to 24% longer or shorter than Gemini's 800 ns. Runs of about 11 equal bits at 1% can still cost a message: on 50 messages of our own made of such runs, 49 of 50 arrived with the sender 1% slow and 50 of 50 with it 1% fast. Sixteen equal bytes at 1% still fail.
- **SCISSOR-2, talking.** DAT now stays at the last bit through the receiver's REQ pulse, as Gemini has it. The spec text does not say. What is left: one REQ pulse up to 20% long, only when the clocks differ.
- **SCISSOR-2, listening.** The REQ pulse was a little long and the gap after it short. The switch point moved by a few clocks, with the same total.
- **TALLY-BUS-3, listening.** The last ACK came 50 ns early. One more short row.
- **CHRONO-KNOT-4, both ways.** TX now stays at the last bit until the next one, and RX stays at the parity until the next parity, as Gemini has it. The spec text does not say.

## What is still not a match

- **TALLY-BUS-3, talking.** The chip needs about 117 ns after the receiver lets go of ACK before its next pulse. Gemini's sender needs none, so every ACK high is 19% long. All 300 messages read right. Faster rows did not help.
- **PINGPONG-1 and ECHO-CRC-1.** Both match in every run with equal clocks. The misses come only at 1% clock error, where Gemini's side follows a fixed timetable and does not wait for the other side. ECHO-CRC-1 talking has one wrong run in 300 and so stays FAIL in that direction.

The practice bench was changed to match the two held wires, and its wrong-reply test now picks only an answer that carries a level (practice_v2/).
