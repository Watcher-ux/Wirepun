"""EM4205/EM4305 (EM Microelectronic RFID tag): one command from reader to tag, Write Word or Login, sent as stops in a 125 kHz field.

Documents: EM4205/EM4305 datasheet (https://www.emmicroelectronic.com/sites/default/files/products/datasheets/4205-4305-DS-01.pdf), application
note AN604010 (https://www.emmicroelectronic.com/sites/default/files/products/datasheets/an604010.pdf), sigrok's em4305 decoder.

The wire `data` is the digital drive of the reader's coil. Field on = a square wave of 125 kHz: 8 us per cycle, 4 us at 1, then 4 us at 0.
Field off = 0. It rests at 0 (field off). T below = one field cycle, 8 us. Keep 125 kHz within 1%: sigrok counts in these cycles.
Every high level and every low level between two highs of a running field: 3.3 to 5 us.

One message on the wire:
    field on            nominal 500 T (4 ms), at least 420 T: the tag starts up (3.3 ms typical)
    first field stop    field off for nominal 55 T (allowed 42 to 100; the datasheet's 55 is "detected in all cases")
    bits                32 T each, with no pause between them:
                            0 = field on for 18 T, then off for 14 T (on 14 to 19 and off for the rest of the 32 is allowed)
                            1 = field on for all 32 T
                        So ones have no edge of their own: after n ones and a zero the field was on for 32n + 18 T, then off for 14 T.
    field on            nominal 1500 T (12 ms), at least 1360 T: the tag checks its power and programs its memory (1.48 + 9.34 ms).
                        For a Login too. Then the field goes off and the wire rests at 0.
Field-on times are whole cycles, each beginning with its high half. A stop is counted from the end of the last cycle, so on the wire a stop of
14 T is 14.5 T at 0 (the last cycle's own low half comes first).

Bits, in the order they are sent. Numbers go LEAST significant bit first. All parities are even: the parity bit makes the number of ones even.
    0                        always, one bit
    command      3 bits      Write Word 010, Login 001 (as sent, first bit left), then its parity bit: 0101 and 0011 on the wire
    address      6 bits      only in Write Word: A0 A1 A2 A3 (word 0 to 15, A0 first), 0, 0; then their parity bit
    data        36 bits      D0..D7 P0, D8..D15 P1, D16..D23 P2, D24..D31 P3; each P is the parity of the 8 bits before it
    columns      8 bits      PC0..PC7: PCi = Di xor D(i+8) xor D(i+16) xor D(i+24)
    0                        always, one bit
So a Write Word has 1 + 4 + 7 + 36 + 8 + 1 = 57 bits, a Login 50. A Login's data is the password.

Example: write 0x12345678 to word 6:
    0  0101  0110 00 0  00011110 0  01101010 0  00101100 1  01001000 0  00010000  0

Message: m = (address, data): address 0 to 13 except 1 for a Write Word, None for a Login; data 0..2^32-1. For word 4, the configuration word, data keeps the
datasheet's rules (rate and encoder from its list, reserved bits 0). No message has more than 8 ones in a row, see below.

Talk: the chip is the reader (base station) and sends the command. The tag's answer afterwards (it switches its load on the field) is not part of this card.
Listen: the chip is the tag's receiver: it gets the field with its stops and hands over the command. It drives nothing.
Bytes (rx): the command (1 byte: 2 = Write Word, 1 = Login, the three bits read as 010 and 001), for a Write Word the address (1 byte), then the
data, 4 bytes in the order they came, D7-D0 first. No parities. Example: 02 06 78 56 34 12. A Login with password 0x12345678: 01 78 56 34 12.
The other side's clock may be up to 1% off.

Where the documents and sigrok disagree: sigrok expects a zero's stop to be longer than 15 T; the datasheet proposes 14. Its options are therefore set to
take stops from 10 T and zeros from 12 T. sigrok ends a command when the field has been on for 300 T, but 9 ones and the on-part of a zero take 306, so
messages with 9 or more ones in a row (rare) are left out. It prints each data byte with D0 as the HIGHEST bit (0x78 as 1E).
Its "decode" row is not compared, because it takes the configuration word's data rate bits the wrong way round (RF/32 shows as "Unused").
It prints each bit, then the fields, and "Row parity OK/failed", "Column parity OK/failed", "Stop bit" or "Stop bit error". A wrong bit count prints no fields.
Its field stop notes are not compared, because it can also take the rest before the field comes on for one."""
ID, WIRES, IDLE = "em4305", ["data"], {"data": 0}
STACK = "em4305:data={data}:coilfreq=125000:first_field_stop=40:w_gap=10:w_one_max=32:w_zero_on_min=12:w_zero_off_max=27:em4100_decode=off"
SHOW = "em4305=bit_value:bit:opcode:lock:data:password:address"
LIMITS = [("data", 1, 3300, 5000), ("data", 0, 3300, 810_000)]        # half cycles; the longest low is the longest first field stop
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
T = 8000
def config(rng):
    """A valid configuration word: bits written co0 first."""
    c = rng.choice(["110000", "111000", "111100", "110010", "111110"]) + rng.choice(["1000", "0100"]) + "00" + format(rng.randrange(4), "02b")
    c += format(rng.randint(5, 13), "04b")[::-1]                      # last word of the default read
    c += "%d0%d00%d%d0%d00000" % tuple(rng.randrange(2) for _ in range(5))
    return int(c[::-1], 2)
def message(rng):
    while True:
        a = None if rng.random() < .3 else rng.choice([0] + list(range(2, 14)))
        m = (a, config(rng) if a == 4 else rng.getrandbits(32))
        if "1" * 9 not in "".join(map(str, the_bits(m))): return m
def lsb(v, n): return [v >> i & 1 for i in range(n)]
def par(b): return b + [sum(b) & 1]
def the_bits(m):
    a, d = m; by = d.to_bytes(4, "little")
    head = [0] + (par([0, 0, 1]) if a is None else par([0, 1, 0]) + par(lsb(a, 4) + [0, 0]))
    return head + [x for b in by for x in par(lsb(b, 8))] + lsb(by[0] ^ by[1] ^ by[2] ^ by[3], 8) + [0]
def rx(m): return ([1] if m[0] is None else [2, m[0]]) + list(m[1].to_bytes(4, "little"))
def bits(m): return 8 * len(rx(m)) + 8 + 8                            # command and address with their parities, data, 4 row parities, 8 column parities
def lines(m):
    a, d = m; ok = "Row parity OK"
    out = [str(b) for b in the_bits(m)] + ["Logic zero", "Command"] + (["Password"] if a is None else ["Address", "Data"])
    out += ["Login" if a is None else "Write word", ok] + ([] if a is None else ["Addr: %d" % a, "Zero bits", ok])
    for b in d.to_bytes(4, "little"): out += ["Data: %X" % int(format(b, "08b")[::-1], 2), ok]
    return out + ["Column parity OK", "Stop bit"]
def duration(m): return T * (5 + 500 + 55 + 32 * len(the_bits(m)) + 1500 + 100)
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 40_000, []
    def field(on, off):
        nonlocal t
        for _ in range(on): out.append((t, {"data": 1})); out.append((t + T / 2, {"data": 0})); t += T
        t += off * T
    field(500, 55)
    for b in the_bits(m): field(*((32, 0) if b else (18, 14)))
    field(1500, 0)
    return out
