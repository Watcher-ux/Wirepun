# Pass rule for DeepSeek's ten protocols

Written after reading DeepSeek's code and before any of its signals was played to the chip. Locked in SCORING.sha256 with everything in checker/. It isn't loosened after a result is seen. The first run is the first score. A program fixed later gets a second score beside it.

It is the rule of the first set (../SCORING.md) wherever that applies. What differs is said below, with the reason.

## What is DeepSeek's and what is ours
* **DeepSeek's:** encode() for all ten as the reference signal in both directions, with the receiver's answers in it, its check-byte functions, its 100 messages, its random 40 ns edge errors, and its readers for P01 to P03.
* **Ours:** this rule, the comparison, the simulated chip, the other side on the wires, and the readers for P04 to P10. DeepSeek didn't finish a judge. Its readers for P04 and P05 are not used: P04's misses the end when the last state is already 00, and P05's timing drifts.
* **How the file was put together:** it came in three parts, kept as sent in checker/as_sent/ (only the chat's HTML escapes undone). In checker/deepseek_checker.py part 3's _encode_p01, _encode_p02, _encode_p03 and _compute_check stand in the place of the earlier ones. DeepSeek rewrote those four itself after two mistakes were pointed out to it: the calls didn't match, and P02's check counted a length byte that its spec doesn't have. No score had been run by then. Nothing in its code was changed by us.
* encode() gives all ten worked examples of the specs edge for edge (734 edges).
* The programs are the ones in LOCK.sha256, locked at 09:04:55 UTC, before the code was opened.

## Who waits for whom
DeepSeek's encode() is a fixed list of times, but both sides of these protocols wait for each other. So each edge is played, and measured, from the event that causes it. The causes are read off DeepSeek's own list (hang() in checker/score2.py), and with them the list comes out right for its 100 messages at every clock scale and reaction time (score2.py selftest). Protocols without answers are played and measured from the first edge, so a drift over the message counts.

## Talk: the chip sends
* 100 messages. P01, P02, P04, P05, P07, P09 have no answers: 100 runs.
* P03, P06, P08, P10: the answers come 0, 100 and 200 ns after the request, last 1.0, 0.99 and 1.01 times DeepSeek's time, and have exact edges or edges up to 40 ns off: 1800 runs. (encode() doesn't scale the answers; the 1% on them is ours.) An answer can't come before its request, so an edge error that would put it there is cut to zero.
* **Read right:** the reader finds the message with the right check byte on the wires, the chip reports no error, and where the program reports "sent", it does.

## Listen: DeepSeek's side sends
* 100 messages at the scales 1.0, 0.99 and 1.01, with exact edges and with edges up to 40 ns off: 600 runs. P08 has them for the sender's hold time s of 0, 100 and 200 ns each: 1800 runs. The reaction time here is the chip's own.
* Edge errors are part of DeepSeek's spec and of encode(), so they count here. The first set had none. For the six without answers encode()'s own list with its own errors is played; for the four others the errors are drawn the same way.
* **Read right:** the host gets the message and the chip counts no error.
* **Answers right:** as many answers as DeepSeek's list has, each of the right kind (200, 400 or 600 ns low, less than 100 ns off).
* **Wrong check byte:** one bit of the check byte flipped, 100 messages. The host must refuse all. P03 and P10 must also give the text's answer to a wrong check, 400 ns low instead of 600; encode() always holds the right answer, so this figure is from the spec.

## Same signal
* Every wire must show DeepSeek's edges in DeepSeek's order and no others. An extra spike of any length is a miss (the first set joined spikes under 100 ns).
* Every edge the chip makes must be within 40 ns of DeepSeek's time after its cause. 40 ns is DeepSeek's own figure (the first set used Gemini's 15%). Half a ns is added because its times are whole numbers.
* A reaction may take 0 to 200 ns, 40 ns off at most: the start of an answer, and in P08 the sender letting go of REQ after ACK.

## Verdict
| | each direction |
|---|---|
| PASS | every run: read right, answers right, same signal; every wrong check byte refused, and answered right where it has an answer |
| PARTIAL | every run: read right, answers right, wrong check bytes refused and answered right; but some edge differs in order or time |
| FAIL | any run in which the message or an answer is wrong |

A protocol: PASS if both directions pass. PARTIAL if at least one direction is PASS or PARTIAL. FAIL if both fail. Counts are given with every verdict.

## Known before the run
* **P10 listen will fail.** The chip answers a wrong check with 600 ns, not 400 (NOTES.md, written before the lock). One wrong answer is enough for FAIL in that direction.
* P02 and P07 lost some messages in practice when every edge was exactly 40 ns off. DeepSeek's errors are spread over the 40 ns, and practice lost none that way.
* The rule has the same writer as the programs, who knew the practice results by then.
* The scorer was tried with one message, A5 of the worked examples, each way for each protocol, with exact edges and no reaction time. Practice had already used it and it isn't one of DeepSeek's 100. The first try stopped watching before the chip began to send; that was put right in the scorer.

If checker/score2.py itself turns out to be faulty, the fault and both results are written down.
