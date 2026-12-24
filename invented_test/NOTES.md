# Ten invented protocols on the frozen chip: notes

The ten protocols and their checker were invented by Gemini. Specs: SPECS_6.md (1, 3, 5, 7, 8, 9) and SPECS_4.md (2, 4, 6, 10, corrected by Gemini on Dec 24, sha256 496189a1...0034d).

Chip: lab-b main at 345da4c (Verilog hash 08f2156b...3464c, the same as in blind_test/CHIP.json). 60 MHz, one clock = 16.67 ns.

## Blindness
The programs are written from SPECS_6.md (sha256 0fa2b405...37c8a), SPECS_4.md and the chip's own guides only. The session that wrote them did not read the project chat, did not search past sessions, and no checker code reached it. No helpers were used. What it had read besides: the chip's manual, driver and engine Verilog, and the guides, lessons and judge of blind_test/.

## Written BEFORE any program: who does what
The same for every protocol:
* **Host, sending:** works out the checksum and hands over payload + checksum as plain bytes. No start, stop, clock, length or level information. If more than one engine needs the data, each gets the same plain bytes.
* **Chip, sending:** start, every level and its length, bit order, clocks and phases, waiting for replies and checking them, the end. It knows the message is over because its queue is empty.
* **Host, receiving:** gets the bytes, checks the checksum, returns the payload or refuses it.
* **Chip, receiving:** finds the start, times the samples, puts bits into bytes, drives every reply, finds the end.
* One message per start of the engines when sending. The queue holds 16 bytes and a full message is 17 with its checksum, so the program loads one byte, rests about 40 to 80 us, and the host adds the 17th in that rest.
* Spare pads are used as private wires between the chip's own engines.

Exceptions, decided now:
* **2 CHORD-2, 4 PINGPONG-1 and 7 ECHO-CRC-1, receiving:** the host tells the chip how many bytes to expect (one byte, handed over before the message). Why: questions 2a, 4a, 7a.
* **8 QUAD-WEAVE-4, receiving:** the chip hands over 20 bytes = 40 beats after the start, the host finds the end in them. Why: question 8a. Two bits of each beat go to each of two engines, so the host also puts the bits back in order.

* **10 CHRONO-KNOT-4, sending:** the same plain bytes go to a third engine that works out the parity it expects on RX and checks the reply.

## Questions about the specs, and the reading chosen before testing
* **1a RATCHET-1.** "Receiver measures each interval against nominal +-15%". Read as: classify the gaps; the receiver refuses a gap that is clearly no 0, 1 or start gap, but does not check every edge to exactly 15%.
* **3, 5.** No open question. In 5 the end state (P0,P1) = (0,1) equals the phase of bit 7, so the end shows only as "the phase stops". Read that way.
* **7a ECHO-CRC-1.** At the end the sender drives 0 and the receiver must answer 0. A data bit 0 looks the same and must be answered 1. Nothing on the wire tells the receiver which it is, and it has to answer within the slot. Spotting a matching CRC is no way out: a message whose first bytes happen to be followed by their own CRC (about 1 in 256 at every byte) would be cut short. Reading: both sides know the length beforehand.
* **7b ECHO-CRC-1.** While the sender's bits are all 1, or alternate, the wire has no edge made by the sender at the start of its slots. A receiver can only follow a clock that is 1% off where the sender lets go after a 0 (the wire goes back to its resting 1). So a run of about 20 or more 1 bits with a clock 1% off can't be followed by any receiver (20 bits x 800 ns x 1% = 160 ns of a 400 ns slot, and it grows). Reading: work as far as the slot allows, and record long runs of 1s with a clock that is off as a limit.
* **7c.** A wire nobody drives reads 1, its resting level.
* **8a QUAD-WEAVE-4.** The end mark (1,0,1,0) (0,0,0,0) can also be data (byte A0, or A0 00 00). Read as: the end is the last (1,0,1,0) before the wires stay at 0. So the receiver has to look on for as long as the longest message, and one message is taken per 40 beats.
* **8b.** "lane-rotating" in the purpose line, but neither the bit encoding nor the example rotates anything. Read as: no rotation.
* **9a TALLY-BUS-3.** No time is given from the end of the ACK to the next pulse. Read as: the sender goes on as soon as it sees ACK back at 1.
* **9b.** The receiver can't know that a nibble is over before the 300 ns gap has passed without another pulse. Read as: ACK follows as soon after the 300 ns as it can be told, which is a little later than the ideal picture.

Numbers 2, 4, 6 and 10 (written after their corrected text came, before their programs):
* **General.** A wire is driven for the time the text gives and then goes back to its resting level. Used where the text says nothing: DAT of 6 during the REQ pulse, TX and RX of 10 between bytes. No receiver depends on it.
* **2a CHORD-2.** The end is DATA = 0 with an ACK, exactly like a data bit 0, and the next ACK is due 800 ns after the last. Nothing tells the receiver that the message is over. Reading as in 7a: both sides know the length beforehand.
* **2b.** The example shows the last 400 ns hold twice (23000 to 23400, then "hold" again to 23800). The rules give 23400. Only idle time is affected.
* **4a PINGPONG-1.** The end (0 for 800 ns, then 1 for 1200 ns) looks exactly like the nibble 0011 and its turnaround, which the receiver would have to answer. Reading as in 7a: length known beforehand.
* **4b.** The rules give 2800 ns a nibble, so the example's end belongs at 12000 ns, not 11200. The rules are followed.
* **4c.** A nibble 1111 has no edge made by the sender. More than about 5 of them in a row with a clock 1% off run past what a receiver can follow (limit, as 7b).
* **6a SCISSOR-2.** The wires line says the sender drives REQ on even nibbles and the receiver on odd ones. The encoding says the receiver pulls REQ at every nibble boundary. Reading that keeps both true: the receiver pulls at every boundary, the sender pulls too on even nibbles (0, 2, ...). The wire looks the same either way.
* **6b.** "Cross-handshake" is read as: the sender goes on 500 ns after it sees REQ back at 1. With a sender that doesn't do that, a long run of equal bits with a clock 1% off is a limit, as 7b.
* **10a CHRONO-KNOT-4.** RX goes back to 1 when CHAL falls, after its 400 ns. TX goes back to 1 after the last bit's low phase; at the start TX = 0 is held through the low phase as for a bit.
* **10b.** The end (CLK = 1, TX = 1) looks like a first data bit 1 until the next clock fails to come 400 ns later. So the receiver's CHAL at the end comes a little later than in the ideal picture.
* **10c.** "Cadence-locked" is read as: the sender keeps its own time and checks RX and CHAL in the middle of their slots.
* **10d.** The example ends at 19000, the rules (400 ns after CHAL rises, then 1000 ns idle) at 19400. Only idle time is affected.
* **8c, a limit of this set-up, not of the spec.** A receiver of 8 fills 20 bytes in 20 us, about as fast as the host port can read them. The next message should come 60 us after the end.
* **2c.** The sender waits for each ACK ("interlocked"), so clocks that differ don't add up. A sender that only runs down a time line and ignores ACK gives a receiver nothing to follow in a long run of equal bits (limit, as 7b).

## Known limits, found in practice before the lock
Only when a message has a run of equal bytes AND the two clocks differ by the full 1%. With equal clocks, or with random bytes 1% off, all ten work both ways. The spec's general rule asks for 1%, so these count as misses against it, not as something the test should skip. All are on the receiving side:
* 4 PINGPONG-1: FF from 3 or 4 bytes in a row on. The sender makes no edge in a nibble 1111 (4c).
* 7 ECHO-CRC-1: FF from 2 or 3 bytes in a row on (7b).
* 2 CHORD-2: 00 or FF from 5 or 6 bytes in a row on, and only from a sender that ignores the ACKs (2c). From a sender that waits for them, like this chip's own, all 16 bytes work.
* 6 SCISSOR-2: 00 from 3 or 4 bytes in a row on, and only from a sender that ignores the REQ pulses (6b). From one that waits for them all 16 work.
* 7: after about ten 1 bits in a row with a clock 1% off, both sides can push for a few clocks, or both let go for up to about 0.1 us, where they take turns.

## How practice was done
practice/spec.py holds the ten protocols as time lines, written from the spec text apart from the programs, and reproduces the worked examples. practice/bench.py plays them against the chip's own Verilog (compiled with Verilator, unchanged) and compares every level on every wire. It also lets two copies of the chip talk to each other on two clocks. Results: practice/RESULTS.txt. They are practice, not the score: the same writer read the spec for both sides, so a misreading would not show.

## After the lock
Nothing in programs/ changes. When the checker is opened, only glue is written that carries levels between it and the simulated chip. A fix made later is reported beside the first score, never in its place.
