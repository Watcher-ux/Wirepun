# Second set, P01 to P10 (DeepSeek): notes

Specs: ../SPECS_SET2.md (sha256 in ../SPECS_SET2.sha256). Chip: the same frozen chip as the first set (lab-b, Verilog hash 08f2156b...3464c), 60 MHz, 1 clock = 16.67 ns.

## Blindness
Written from the specs and the chip's own guides only. The checker is with Ansh and has not been seen or asked for. What this writer knew besides: the first set, its checker and its misses.

## Written BEFORE any program: who does what
* **Host, sending:** works out the check byte (and the count byte where the spec has one) and hands over plain bytes. No start, stop, clock, length or level information.
* **Chip, sending:** everything on the wires, waiting for the answers, the end. It knows the message is over because its queue is empty.
* **Host, receiving:** gets the bytes, checks them, returns the payload or refuses it.
* **Chip, receiving:** finds the start, samples, builds bytes, drives every answer, finds the end. The host is told nothing beforehand (no expected length).
* A queue holds 16 bytes. The host adds bytes 17 and 18 as soon as there is room, during the rest before the message and during the message.
* Spare pads serve as private wires between the chip's own engines. Where all four pads of a group are taken, a wire of the protocol may also be tied to a second pad.

## Exceptions to that split, and why
* **P08 and P09, sending:** a second engine gets the same bytes from the third one on. CHK has to go up when the last byte starts, and an engine only learns that its queue is empty by asking for a byte. Two bytes ahead, it runs dry just in time. No length is passed.
* **P06, sending:** D1 and D0 come from two engines, so both get the same bytes. ACK is tied to two pads, because D0 sits in the other group of four pads.
* **P04, sending:** the bytes go to engine 1, which feeds the bits to engine 0.
* **P03, receiving:** the chip works out the XOR itself, since its answer to the end depends on it (three engines and the chip's bridge). The host checks it as well.

## What does not fit
* **P10 Token-Pass, receiving, the answer to a wrong check.** The text wants TOK low for 400 ns if the check is wrong and 600 ns if it is right. The check is a Fletcher sum modulo 255, and the answer is due about 0.6 us after the last bit. The host port is too slow for that (one read takes about 3 us), and this program does not work the sum out on the chip. So the chip always answers 600 ns. The host still refuses the message. Everything else in P10 works. It may be possible with all four engines and extra wires on the board; that was not tried. **Counts as a miss.**

## Readings chosen
* P03, P10: the sender reports a message as sent only after a low of more than 450 ns on the answer wire, so "wrong" (400 ns) and "no answer" are both noticed. P08: the same for its 600 ns answer.
* P06, end: the receiver decides 1.1 us after its last ACK. Normal cells are not touched by that.
* A sender whose answer does not come stops and puts its wires at rest (P03, P06, P08, P10).

## Known limits, found in practice before the lock
* **P02 and P07, receiving.** A 0 leaves about 2 clocks between "surely high again" and "maybe the next fall". With every edge exactly 40 ns off, 108 of 120 (P02) and 103 of 120 (P07) messages arrived. With edges anywhere within 40 ns, 300 of 300 each.
* **P04, receiving:** the next message must start at least 0.5 us after the end.
* The end pulse of P02 and P07, and the end of P03, P06, P08 and P10, starts 17 ns late when the chip sends.
* One message per start of the engines when sending, as in the first set.

## How practice was done
practice/spec2.py holds the ten protocols as tables of events, written from the text apart from the programs; it reproduces all 734 edges of DeepSeek's worked examples. practice/bench2.py plays them against the chip's own Verilog. The other side reacts to the chip, with 0 to 150 ns of its own reaction when it answers. Results: practice/RESULTS.txt. Same writer on both sides, so a misreading would not show.
The simulator got two additions over the first set: the reacting other side, and wires tied to two pads. The chip's Verilog is unchanged.

## After the lock
Nothing in programs/ changes. The pass rule is written and locked before the first run against the checker. The first score stands; a fix is reported beside it.
