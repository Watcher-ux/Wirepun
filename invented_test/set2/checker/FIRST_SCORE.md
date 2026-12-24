# First score: the locked programs against DeepSeek's signals

Run once, Dec 24, 2026, 09:25 to 09:31 UTC, by the rule in ../SCORING.md, on the simulated frozen chip. **9 PASS, 1 PARTIAL, 0 FAIL.** Raw output: first_score/. This score stands. A later fix is scored apart.

The figures count runs with the message read right, every answer right and every edge of the chip within 40 ns of DeepSeek's.

| | Protocol | Talk | Listen | Verdict |
|---|---|---|---|---|
| P01 | Glyph | PASS 100/100 | PASS 600/600, wrong check refused 100/100 | PASS |
| P02 | Rendezvous | PASS 100/100 | PASS 600/600, wrong check refused 100/100 | PASS |
| P03 | Echo | PASS 1800/1800 | PASS 600/600, wrong check refused 100/100, answered as such 100/100 | PASS |
| P04 | Twin-Rail | PASS 100/100 | PASS 600/600, wrong check refused 100/100 | PASS |
| P05 | Chirp | PASS 100/100 | PASS 600/600, wrong check refused 100/100 | PASS |
| P06 | Ladder | PASS 1800/1800 | PASS 600/600, wrong check refused 100/100 | PASS |
| P07 | Run-Length | PASS 100/100 | PASS 600/600, wrong check refused 100/100 | PASS |
| P08 | Handshake-Byte | PASS 1800/1800 | PASS 1800/1800, wrong check refused 100/100 | PASS |
| P09 | Phase-Slip | PASS 100/100 | PASS 600/600, wrong check refused 100/100 | PASS |
| P10 | Token-Pass | PASS 1800/1800 | FAIL 600/600, wrong check refused 100/100, answered as such 0/100 | PARTIAL |

The chip's own edges were at most 17 ns (one clock) off, and the two sides never pushed a wire against each other. Runs with edges up to 40 ns off, half of all runs but the one-way talks, went as well as the exact ones.

## The one miss
* **P10, listening.** All 600 messages were read and answered right. After a wrong check byte the chip holds TOK low for 600 ns, which says "right", where the text wants 400 ns. The host still refuses the message, but the sender isn't told. All 100 of these answers are wrong, so the direction is a FAIL. The text settles it: the miss is ours. The chip's program doesn't work out the Fletcher sum, and the host is too slow for it. It was written in NOTES.md before the lock. (The raw file says "DeepSeek has 400". That figure is from its spec; its code holds only the 600 ns answer.)

## What this score can and can't say
* The reference signals are DeepSeek's encode(). The comparison and the readers for P04 to P10 are ours, because DeepSeek didn't finish its judge. Its own readers for P01 to P03 read all the chip's messages.
* DeepSeek's code was corrected twice by DeepSeek before any run: P01 to P03 didn't fit its own calls, and P02's check counted a byte its spec doesn't have.
* Three points of the specs were made clear by us before a program was written: when P06 ends, what comes after P08's check byte, and when CHK falls in P09. They agree with DeepSeek's worked examples and its code.
* The same AI wrote the programs, the rule and the comparison. The programs were locked before the code was opened.
* All of it is simulation. The errors on the edges are spread over DeepSeek's 40 ns. If every edge is off by the full 40 ns, P02 and P07 lose about 1 message in 8 when listening (practice/hard.py). DeepSeek's code doesn't test that, so the score doesn't show it.
* After the run the scorer was tried on programs spoiled on purpose: six of seven were caught. The seventh, P04 listening with one time 9 clocks longer, still read its message right.
