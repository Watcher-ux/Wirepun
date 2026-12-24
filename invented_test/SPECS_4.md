# The other four invented protocols, corrected by their author (Gemini), Dec 24, 2026, 12:57 PM IST

Gemini's own text, unchanged apart from list marks. These replace its first version of numbers 2, 4, 6 and 10. Same general limits as SPECS_6.md.

## 2. CHORD-2
* Purpose: Bidirectional 2-wire interlocked byte transfer with explicit receiver acknowledgment.
* Wires:
  * DATA: Sender drives, push-pull, resting level 0.
  * ACK: Receiver drives, open-drain with pull-up, resting level 1.
* Timing:
  * T_SETUP = 400 ns (data valid before ACK falls)
  * T_ACK_PULSE = 500 ns (receiver pulls ACK low to acknowledge)
  * T_HOLD = 400 ns (data held after ACK rises before the next bit starts)
  * T_BIT_CYCLE = 1300 ns (T_SETUP + T_ACK_PULSE + T_HOLD; one bit takes 1300 ns from start to next bit start)
  * T_IDLE = 1000 ns
* Start: Sender sets DATA = 1 at t = 0 (400 ns), receiver pulls ACK -> 0 at t = 400 (500 ns), releases ACK -> 1 at t = 900, and holds for 400 ns so bit 0 starts at t = 1300.
* Bit encoding: MSB-first per byte. For each bit b starting at t_bit: sender drives DATA = b; at t_bit + 400, receiver drives ACK = 0; at t_bit + 900, receiver releases ACK = 1; sender holds DATA until t_bit + 1300, when the next bit begins.
* Bit order: MSB-first within each byte; bytes 0..N-1.
* End: After checksum byte, sender drives DATA = 0 (400 ns), receiver pulses ACK -> 0 (500 ns) -> 1, holds 400 ns, then idle 1000 ns.
* Reply / handshake: Receiver drives ACK low (0) for every SOF, bit, and EOF.
* Error check: XOR-fold starting value 0xA5: chk = 0xA5 ^ reduce(xor, payload).
* Worked example (message = b"\x80", chk = 0xA5 ^ 0x80 = 0x25):
  * SOF (1300 ns): t=0: DATA -> 1 | t=400: ACK -> 0 | t=900: ACK -> 1
  * Byte 0x80 (1,0,0,0,0,0,0,0, 8 × 1300 = 10400 ns, t=1300 to t=11700):
    * bit0=1 at t=1300, ACK=0 at t=1700, ACK=1 at t=2200 (next bit at t=2600)
    * bit1=0 at t=2600, ACK=0 at t=3000, ACK=1 at t=3500 (next bit at t=3900)
    * ...
    * bit7=0 at t=10400, ACK=0 at t=10800, ACK=1 at t=11300 (hold to t=11700)
  * Byte 0x25 (0,0,1,0,0,1,0,1, 8 × 1300 = 10400 ns, t=11700 to t=22100): 8 interlocked 1300 ns bit cycles.
  * EOF + idle: t=22100: DATA -> 0 | t=22500: ACK -> 0 | t=23000: ACK -> 1 | t=23400: hold 400 ns | t=23800: idle 1000 ns (ends at t=24800).

## 4. PINGPONG-1
* Purpose: Half-duplex 1-wire nibble ping-pong where the receiver echoes each nibble's parity bit back on the same wire.
* Wires:
  * BUS: Sender and receiver alternate, push-pull with turnaround guard, resting level 1. While nobody drives it (Hi-Z turnaround), the pull-up/bias holds BUS at logic 1.
* Timing: T_BIT = 400 ns, T_TURN = 400 ns (>= 100 ns). Both before and after the receiver's parity echo, the bus is released to logic 1 for a full 400 ns turnaround window.
* Start: Sender drives 0 for 400 ns (SOF), then releases to 1 for 400 ns turnaround.
* Bit encoding: Sender transmits 4 bits (high nibble first, MSB-first, 400 ns each), releases to 1 for T_TURN = 400 ns; receiver drives 0 if nibble popcount is even else 1 for T_BIT = 400 ns, then releases to 1 for T_TURN = 400 ns.
* Bit order: High nibble then low nibble; MSB-first within nibble.
* End: Sender drives 0 for 800 ns after checksum byte, then 1 for 1200 ns.
* Reply / handshake: 1-bit parity echo per nibble from receiver.
* Error check: 8-bit sum with carry-wrap: acc = 0x11; for each byte b: acc = ((acc + b) & 0xFF) + ((acc + b) >> 8).
* Worked example (message = b"\x00", acc = 0x11):
  * t=0: BUS=0 (SOF, sender, 400 ns) -> t=400: BUS=1 (turnaround, 400 ns)
  * Nibble 0 (0000): t=800, 1200, 1600, 2000 (BUS=0, sender) -> t=2400: BUS=1 (turnaround, 400 ns) -> t=2800: BUS=0 (echo parity=0, receiver, 400 ns) -> t=3200: BUS=1 (turnaround, 400 ns)
  * Nibble 1 (0000): t=3600..5200 (sender) -> t=5200: BUS=1 (turnaround, 400 ns) -> t=5600: BUS=0 (echo, receiver, 400 ns) -> t=6000: BUS=1 (turnaround, 400 ns)
  * Checksum 0x11 (0001 then 0001): two nibble cycles + 400 ns turnarounds + echoes (t=6400..11200)
  * EOF: t=11200: BUS=0 (800 ns) -> t=12000: BUS=1 (1200 ns, ends at t=13200).

## 6. SCISSOR-2
* Purpose: Bidirectional 2-wire cross-handshake protocol where REQ and DAT alternate ownership per half-byte.
* Wires:
  * REQ: Sender drives push-pull on even nibbles; receiver drives open-drain (pull-up) on odd nibbles; resting 1.
  * DAT: Sender drives push-pull, resting 0.
* Timing: T_STEP = 500 ns. Each nibble is 4 × 500 = 2000 ns of DAT bits followed by REQ=0 (500 ns) and REQ=1 (500 ns), totaling 3000 ns per nibble.
* Start: REQ -> 0 for 500 ns, then 1 for 500 ns (t=0..1000).
* Bit encoding: Bits sent MSB-first on DAT (500 ns each); at the end of every 4th bit (nibble boundary), receiver pulls REQ=0 for 500 ns then releases to 1 for 500 ns.
* Bit order: MSB-first per byte.
* End: DAT=0, REQ=0 for 500 ns, then DAT=0, REQ=1 for 1000 ns.
* Reply / handshake: Receiver nibble-boundary REQ pulse.
* Error check: chk = (0x7E ^ ((len(payload) * 17) & 0xFF) ^ (sum(payload) & 0xFF)) & 0xFF.
* Worked example (message = b"\x00", chk = 0x7E ^ 0x11 ^ 0x00 = 0x6F):
  * SOF: t=0: REQ=0 (500 ns) -> t=500: REQ=1 (500 ns)
  * Nibble 0 of 0x00: DAT bits at t=1000, 1500, 2000, 2500 -> t=3000: REQ=0 (500 ns) -> t=3500: REQ=1 (500 ns)
  * Nibble 1 of 0x00: DAT bits at t=4000, 4500, 5000, 5500 -> t=6000: REQ=0 (500 ns) -> t=6500: REQ=1 (500 ns)
  * Checksum 0x6F nibbles: t=7000..13000 (two 3000 ns nibble cycles)
  * EOF: t=13000: DAT=0, REQ=0 (500 ns) -> t=13500: REQ=1 (1000 ns, ends at t=14500).

## 10. CHRONO-KNOT-4
* Purpose: Adversarial 4-wire bidirectional cadence-locked bus with alternating parity challenges per byte.
* Wires:
  * TX: Sender, push-pull, resting 1.
  * RX: Receiver, push-pull, resting 1.
  * CLK: Sender, push-pull, resting 0.
  * CHAL: Receiver, open-drain with pull-up, resting 1.
* Timing: T_HALF = 400 ns. Between two bits, CLK returns to 0 and stays low for 400 ns (800 ns full bit period: 400 ns high, 400 ns low).
* Start: CLK=1, TX=0 (400 ns) -> CLK=0 (400 ns) -> CHAL=0 (400 ns) -> CHAL=1 (400 ns).
* Bit encoding & alignment: For each bit b (MSB-first), sender asserts TX = b coincident with CLK -> 1 (400 ns) and holds TX through the CLK -> 0 low phase (400 ns). After the 8th bit's CLK -> 0, while CLK stays 0, receiver drives RX = popcount(byte) & 1 (400 ns), then pulls CHAL = 0 (400 ns), then releases CHAL = 1 (400 ns) before the next byte.
* Bit order: MSB-first per byte.
* End: CLK=1, TX=1 (400 ns) -> CLK=0 (400 ns) -> CHAL=0 (400 ns) -> CHAL=1 (400 ns), idle 1000 ns.
* Reply / handshake: Per-byte RX parity + CHAL pulse.
* Error check: chk = (0x55 ^ ((sum((b ^ (i & 0xFF)) for i, b in enumerate(payload))) & 0xFF)) & 0xFF.
* Worked example (message = b"\x01", chk = 0x55 ^ 0x01 = 0x54):
  * SOF: t=0: CLK=1, TX=0 -> t=400: CLK=0 -> t=800: CHAL=0 -> t=1200: CHAL=1
  * Byte 0x01 (8 × 800 = 6400 ns, t=1600..8000) -> t=8000: RX=1 (400 ns) -> t=8400: CHAL=0 (400 ns) -> t=8800: CHAL=1 (400 ns)
  * Byte 0x54 (t=9200..15600) -> t=15600: RX=1 (400 ns) -> t=16000: CHAL=0 (400 ns) -> t=16400: CHAL=1 (400 ns)
  * EOF: t=16800: CLK=1, TX=1 -> t=17200: CLK=0 -> t=17600: CHAL=0 -> t=18000: CHAL=1, idle 1000 ns (t=19000).
