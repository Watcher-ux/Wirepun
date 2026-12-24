# Six invented protocols (Part 1 as another AI wrote it, copied Dec 24, 2026)

Another AI invented these. The text below is its own, unchanged, for the six protocols that are clear as written. Numbers 2, 4, 6 and 10 are being corrected by the same AI and come later.

General limits it was given: 1 to 4 wires, no level shorter than 100 ns, a message carries 1 to 16 bytes, and a receiver must still work when the sender's clock is off by 1%.

## 1. RATCHET-1
* Purpose: Ultra-simple 1-wire unidirectional telemetry link using edge-to-edge interval coding.
* Wires:
  * LINE: Sender drives, push-pull, resting level 1.
* Timing (nominal, ±1% clock skew allowed; all levels ≥ 100 ns):
  * T_MARK = 200 ns (low pulse width for start/bit markers)
  * T_ZERO = 600 ns (high gap after mark for bit 0)
  * T_ONE = 1200 ns (high gap after mark for bit 1)
  * T_SOF_GAP = 1800 ns (high gap after start mark before bit 0)
  * T_EOF_MARK = 200 ns followed by T_IDLE = 2400 ns (return to resting 1)
  * Receiver measures each interval against nominal ±15% (to absorb 1% clock skew plus jitter), clamping minimum valid low/high ≥ 100 ns.
* Start: From resting 1, drive 0 for 200 ns, then 1 for 1800 ns.
* Bit encoding: Each bit b is sent as 0 for 200 ns, then 1 for 600 ns (b=0) or 1200 ns (b=1).
* Bit order: LSB-first within each byte; bytes sent in index order 0..N-1.
* End: After payload + 1 checksum byte, drive 0 for 200 ns (stop mark), then 1 for 2400 ns.
* Reply / handshake: None.
* Error check: 8-bit sum modulo 256 with starting value 0x5A: chk = (0x5A + sum(payload)) & 0xFF. Appended as the final byte.
* Worked example (message = b"\x05", checksum = (0x5A + 5) & 0xFF = 0x5F):
  * t=0: LINE -> 0 (SOF mark)
  * t=200: LINE -> 1 (SOF gap, 1800 ns)
  * Bits of 0x05 (LSB-first: 1, 0, 1, 0, 0, 0, 0, 0):
    * t=2000: 0 | t=2200: 1 (1200 ns, bit0=1)
    * t=3400: 0 | t=3600: 1 (600 ns, bit1=0)
    * t=4200: 0 | t=4400: 1 (1200 ns, bit2=1)
    * t=5600: 0 | t=5800: 1 (600 ns, bit3=0)
    * t=6400: 0 | t=6600: 1 (600 ns, bit4=0)
    * t=7200: 0 | t=7400: 1 (600 ns, bit5=0)
    * t=8000: 0 | t=8200: 1 (600 ns, bit6=0)
    * t=8800: 0 | t=9000: 1 (600 ns, bit7=0)
  * Bits of 0x5F (LSB-first: 1, 1, 1, 1, 1, 0, 1, 0):
    * t=9600: 0 | t=9800: 1 (1200 ns)
    * t=11000: 0 | t=11200: 1 (1200 ns)
    * t=12400: 0 | t=12600: 1 (1200 ns)
    * t=13800: 0 | t=14000: 1 (1200 ns)
    * t=15200: 0 | t=15400: 1 (1200 ns)
    * t=16600: 0 | t=16800: 1 (600 ns)
    * t=17400: 0 | t=17600: 1 (1200 ns)
    * t=18800: 0 | t=19000: 1 (600 ns)
  * t=19600: LINE -> 0 (EOF mark, 200 ns)
  * t=19800: LINE -> 1 (idle hold, 2400 ns; frame ends at t=22200).

## 3. TOGGLE-GATE
* Purpose: Unidirectional 2-wire phase-shifted stream where GATE transitions only on odd bit indices.
* Wires:
  * SIG: Sender drives, push-pull, resting level 0.
  * GATE: Sender drives, push-pull, resting level 1.
* Timing: T_BIT = 500 ns per bit; T_PRE = 500 ns.
* Start: SIG -> 1, GATE -> 0 at t=0 for 500 ns (preamble).
* Bit encoding: At each bit slot i (0..8N-1), SIG is set to bit b. GATE toggles (1->0 or 0->1) only when i % 2 == 1; on even i, GATE holds its prior level.
* Bit order: LSB-first per byte.
* End: After checksum byte, SIG -> 0 and GATE -> 1 for 1000 ns.
* Reply / handshake: None.
* Error check: 8-bit rotating CRC-like check: init crc = 0x3C; for byte x: crc = ((crc << 1) | (crc >> 7)) & 0xFF; crc ^= x.
* Worked example (message = b"\x01", crc = (((0x3C<<1)|(0x3C>>7))&0xFF)^0x01 = 0x79):
  * t=0: SIG=1, GATE=0 (500 ns)
  * t=500: SIG=1 (bit0=1, i=0 even -> GATE stays 0)
  * t=1000: SIG=0 (bit1=0, i=1 odd -> GATE=1)
  * t=1500..4000: remaining 6 bits of 0x01
  * t=4500..8500: 8 bits of 0x79
  * t=8500: SIG=0, GATE=1 (hold to t=9500).

## 5. TRIAD-3
* Purpose: 3-wire unidirectional rotated-phase transport using two phase clocks and one data lane.
* Wires:
  * D: Sender, push-pull, resting 0.
  * P0: Sender, push-pull, resting 0.
  * P1: Sender, push-pull, resting 1.
* Timing: T_CELL = 500 ns.
* Start: P0=1, P1=0, D=1 for 500 ns.
* Bit encoding: Each bit b is held on D for T_CELL; (P0, P1) rotates through (1,1), (0,0), (1,0), (0,1) per bit index mod 4.
* Bit order: MSB-first per byte.
* End: D=0, P0=0, P1=1 for 1000 ns.
* Reply / handshake: None.
* Error check: Dual-lane LRC: chk = (~sum(payload)) & 0xFF (one's complement of sum mod 256).
* Worked example (message = b"\xFF", chk = 0x00):
  * t=0: D=1, P0=1, P1=0
  * t=500..4500: 8 bits of 0xFF with rotating (P0,P1)
  * t=4500..8500: 8 bits of 0x00
  * t=8500: D=0, P0=0, P1=1 to t=9500.

## 7. ECHO-CRC-1
* Purpose: Adversarial 1-wire bit-contested protocol where every bit is followed by a receiver-driven inverted echo.
* Wires:
  * WIRE: Sender (push-pull) and receiver (push-pull, non-overlapping slots), resting 1.
* Timing: T_SLOT = 400 ns.
* Start: Sender 0 (400 ns), receiver 1 (400 ns).
* Bit encoding: Sender drives bit b (400 ns); receiver immediately drives 1 ^ b (400 ns).
* Bit order: LSB-first per byte.
* End: Sender 0 (400 ns), receiver 0 (400 ns), resting 1 (1200 ns).
* Reply / handshake: Inverted echo on every single bit.
* Error check: crc = 0xFF; for each byte x: crc ^= x; for _ in range(8): crc = ((crc >> 1) ^ 0x8C) if (crc & 1) else (crc >> 1).
* Worked example (message = b"\x00"):
  * t=0: WIRE=0 (SOF, sender) -> t=400: WIRE=1 (SOF ack, receiver)
  * Each bit of 0x00 and crc takes 800 ns (0 sender, 1 receiver)
  * EOF: WIRE=0 (sender), WIRE=0 (receiver), WIRE=1 (idle).

## 8. QUAD-WEAVE-4
* Purpose: High-throughput 4-wire unidirectional lane-rotating parallel link.
* Wires:
  * L0, L1, L2, L3: Sender drives, push-pull, resting levels (0, 0, 0, 0).
* Timing: T_BEAT = 500 ns.
* Start: (1, 1, 1, 1) for 500 ns.
* Bit encoding: Each byte (8 bits) is split into two 4-bit beats (b7..b4) and (b3..b0) across (L0,L1,L2,L3).
* Bit order: High nibble then low nibble; MSB-first within nibble.
* End: (1, 0, 1, 0) for 500 ns, then (0, 0, 0, 0) for 1000 ns.
* Reply / handshake: None.
* Error check: chk = (0xC3 + sum(i * b for i, b in enumerate(payload, 1))) & 0xFF.
* Worked example (message = b"\xAA", chk = (0xC3 + 0xAA) & 0xFF = 0x6D):
  * t=0: (1,1,1,1)
  * t=500: (1,0,1,0) | t=1000: (1,0,1,0)
  * t=1500: (0,1,1,0) | t=2000: (1,1,0,1)
  * t=2500: (1,0,1,0) | t=3000: (0,0,0,0).

## 9. TALLY-BUS-3
* Purpose: 3-wire pulse-tally bus with open-drain collision/ack wire and Fletcher-style checksum.
* Wires:
  * PULSE: Sender, push-pull, resting 0.
  * DIR: Sender, push-pull, resting 0.
  * ACK: Receiver, open-drain with pull-up, resting 1.
* Timing: T_PW = 300 ns, T_GAP = 300 ns, T_ACK = 500 ns.
* Start: DIR=1, PULSE=1 (300 ns) -> 0 (300 ns), ACK=0 (500 ns) -> 1.
* Bit encoding: Each byte is sent as two nibbles; nibble v (0..15) is sent as v + 1 pulses on PULSE (300 ns high, 300 ns low), followed by receiver ACK=0 (500 ns) -> 1.
* Bit order: High nibble then low nibble.
* End: DIR=0, PULSE=1 (300 ns) -> 0, ACK=0 (500 ns) -> 1.
* Reply / handshake: Receiver ACK after every nibble and EOF.
* Error check: s1 = 0x0F; s2 = 0xF0; for b in payload: s1 = (s1 + b) % 255; s2 = (s2 + s1) % 255; chk = (s1 ^ s2) & 0xFF.
* Worked example (message = b"\x00"):
  * t=0: DIR=1, PULSE=1 (300 ns) -> PULSE=0 (300 ns) -> ACK=0 (500 ns) -> ACK=1
  * Nibbles 0 (1 pulse), 0 (1 pulse), then checksum nibbles + acks, then EOF.
