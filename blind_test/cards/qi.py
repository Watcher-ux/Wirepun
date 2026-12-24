"""Qi wireless charging: one packet from the power receiver (the phone) to the charger, 3 to 9 bytes, at 2 kbit/s.

Documents: Wireless Power Consortium, Qi v1.3 "Communications Physical Layer" (https://www.wirelesspowerconsortium.com/media/mxdjdezs/qi-v13-comms-physical.pdf),
and NXP AN4701 (https://NXP.com/docs/en/application-note/AN4701.pdf); the packets' contents from the Qi low power specification, part 1.

The wire `qi` is the demodulated data line: on air it is the receiver's load switching on and off, here a plain logic level, driven by the sender. It rests at 0.

Bits: differential bi-phase. T = one bit = 500 us (2 kHz, +-4%). The level CHANGES at the start of every bit. A bit 1 changes once more in its middle
(two halves of 250 us at opposite levels); a bit 0 does not (one level for 500 us). So only the changes count, not which level is which.
Byte: 11 bits: start bit 0, eight data bits, LEAST significant first, parity bit, stop bit 1.
    Odd parity: the parity bit makes the number of ones in data and parity odd, so it is 1 if the data byte has an even number of ones.
Packet: preamble, header, message, checksum, all bits one after the other without a gap:
    preamble   11 to 25 bits 1
    header     1 byte, says what the packet is and, by its value h, how long the message is: h below 0x20: 1 byte; 0x20 to 0x7F: 2 + (h - 32) // 16 bytes
    message    1 to 7 bytes here
    checksum   1 byte: the xor of the header and all message bytes
End: at the end of the last stop bit the line goes back to 0 and stays there. With the odd number of bytes that all packets here have, the
line is at 1 in the last half of that stop bit, always, so this is one more change, right at the end of the bit.

Packets here: 01 signal strength, 02 end power transfer, 03 control error, 04 received power, 05 charge status (1 byte each), 51 configuration (5 bytes),
71 identification (7 bytes), 18, 19, 38, 58 proprietary (1, 1, 3, 5 bytes).
Example: signal strength 0x3C: header 01, message 3C, checksum 3D. The byte 01 goes out as the bits 0 10000000 0 1, the byte 3C as 0 00111100 1 1.

Message: m = {"pre": how many preamble bits the card's own sender uses, "bytes": header, message and checksum}.

Timing allowed when talking: every level 240 to 521 us long (halves 240 to 260, whole bits 480 to 521).

Talk: the chip is the power receiver and sends the packet, with any preamble length from 11 to 25; it need not follow m["pre"].
Listen: the chip is the charger's receiver. It doesn't know the preamble's length: the first bit 0 is the start bit of the header. The sender's clock may be up to 4% off,
as the specification allows.
Bytes (rx): header, message, checksum, in order; example: 01 3C 3D. Start, parity and stop bits are not handed over; they are right in all messages.
No answer goes back over this wire.

sigrok prints for each byte the start bit, the byte, parity and stop bit, or errors in their place; at the end what the packet says and whether the checksum is right.
Its oddities: it crashes on the packets 06 (power control hold-off) and 81 (extended identification), so these are left out; it needs the change at the end of the last
bit, so packets with an even number of bytes (proprietary 28, 29, 48, 68) are left out too; in the configuration packet it shows only the upper bit of the power class."""
ID, WIRES, IDLE = "qi", ["qi"], {"qi": 0}
STACK = "qi:qi={qi}"
SHOW = "qi=bytes-errors:bytes-start:bytes-info:bytes-data:packets-data:packets-checksum-ok:packets-checksum-err"
LIMITS = [("qi", None, 240_000, 521_000)]
CLOCK_ERROR = 0.04
WAYS = ("talk", "listen")
CAP = ""
ENDS = ["Unknown", "Charge Complete", "Internal Fault", "Over Temperature", "Over Voltage", "Over Current", "Battery Failure", "Reconfigure", "No Response"]
def message(rng):
    b = lambda n=256: rng.randrange(n); h = rng.choice([1, 2, 3, 3, 4, 5, 0x51, 0x51, 0x71, 0x71, 0x18, 0x19, 0x38, 0x58])
    if h == 2: p = [b(9)]
    elif h == 5: p = [rng.choice([b(101), 255])]
    elif h == 0x51: p = [b(), 0, b(2) << 7 | b(8), b(32) << 3 | b(8), b(16) << 4]          # class and power, 0, prop and count, window, options
    elif h == 0x71: p = [0x10 | b(4)] + [b() for _ in range(6)]                            # version, manufacturer, device
    else: p = [b() for _ in range(1 if h < 32 else 2 + (h - 32) // 16)]
    c = h
    for x in p: c ^= x
    return dict(pre=rng.randint(11, 25), bytes=[h] + p + [c])
def bits(m): return 8 * len(m["bytes"])
def meaning(b):
    h, p = b[0], b[1:-1]
    if h == 1: return "Signal Strength: %d" % p[0]
    if h == 2: return "End Power Transfer: " + ENDS[p[0]]
    if h == 3: return "Control Error: %d" % (p[0] - 256 if p[0] > 127 else p[0])
    if h == 4: return "Received Power: %d" % p[0]
    if h == 5: return "Charge Status: %d" % p[0]
    if h == 0x51: return "Configuration: Power Class = %d, Maximum Power = %d, Prop = %d,Count = %d, Window Size = %d, Window Offset = %d" % (
        p[0] >> 7, p[0] & 63, p[2] >> 7, p[2] & 7, p[3] >> 3, p[3] & 7)
    if h == 0x71: return "Identification: Version = %d.%d, Manufacturer = %s, Device = %s" % (
        p[0] >> 4, p[0] & 15, bytes(p[1:3]).hex(), bytes([p[3] & 127] + p[4:]).hex())
    return "Proprietary"
def lines(m):
    b = m["bytes"]; one = [["Start bit", "%02x" % x, "Parity bit", "Stop bit"] for x in b]
    return sum(one, []) + [meaning(b), "Checksum OK"]
def rx(m): return list(m["bytes"])
def duration(m): return 3e6 + 500e3 * (25 + 11 * len(m["bytes"])) + 5e6
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    q = [1] * m["pre"]; t, v, out = 3e6, 0, []
    for x in m["bytes"]: d = [x >> i & 1 for i in range(8)]; q += [0] + d + [1 ^ sum(d) & 1, 1]
    for x in q:
        v ^= 1; out.append((t, {"qi": v}))
        if x: v ^= 1; out.append((t + 250e3, {"qi": v}))
        t += 500e3
    assert v == 1
    return out + [(t, {"qi": 0})]
