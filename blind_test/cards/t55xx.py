"""T55xx (Atmel T5557 / ATA5577 RFID tag): one downlink write command, reader to tag, sent as gaps in a 125 kHz field.

Documents: ATA5577C datasheet, downlink protocol with fixed bit length, normal mode (https://dtsheet.com/doc/1814604/ata5577c---complete, table 5-10 and
sections 5.12, 5.13); sigrok's t55xx decoder.

The wire `data` is the digital drive of the reader's coil. Field on = a square wave of 125 kHz: 8 us per cycle, 4 us at 1, then 4 us at 0. Field off = 0.
It rests at 0 (field off). Tc below = one field cycle, 8 us. The tag allows 100 to 150 kHz, but sigrok counts in cycles of 125 kHz, so keep 125 kHz within 1%.
Every high level and every low level between two highs of a running field: 3.3 to 5 us.

One message on the wire:
    field on       at least 2.5 ms, so that the tag starts up; nominal 375 cycles (3 ms)
    start gap      field off, nominal 15 Tc (allowed 8 to 50)
    each bit       field on for a time that says what the bit is, then a write gap: field off, nominal 10 Tc (allowed 8 to 20)
                       bit 0: field on for 24 Tc (allowed 16 to 31)         bit 1: field on for 56 Tc (allowed 48 to 63)
                   The last bit has its write gap too.
    field on       more than 64 Tc without a gap says "that was all"; the tag then programs its memory, for which the field stays on at least 5.6 ms;
                   nominal 750 cycles (6 ms). Then the field goes off and the wire rests at 0.
Field-on times are whole cycles, each beginning with its high half. A gap is counted from the last falling edge to the next rising edge, so
the field's own last low half is part of the gap (gap of 10 Tc = 80 us at 0). A bit's time counts from the first rising edge after a gap to the last
falling edge: 24 cycles measure 23.5 Tc; that is fine.

Bits, in this order, every field most significant bit first:
    opcode     2 bits    10 = page 0, 11 = page 1
    password  32 bits    only in a "protected write"
    lock       1 bit     1 = lock the block for good
    data      32 bits
    address    3 bits    block 0 to 7
So a standard write has 38 bits, a protected write 70. Nothing in the bits says which: the length does. There is no checksum.

Message: m = (opcode, password or None, lock, data, address), for example (2, None, 0, 0x00148040, 0) = write the configuration block.
Its bits: 10 0 00000000000101001000000001000000 000.

Talk: the chip is the reader (base station) and sends the command. Nobody answers during the command; the tag's answer afterwards (it plays back the block)
is another matter and not part of this card.
Listen: the chip is the tag's receiver: it gets the field with its gaps and hands over the fields.
Bytes (rx), in the order of the bits, each field in whole bytes, right-aligned, most significant byte first:
    opcode (1 byte: 2 or 3), password (4 bytes, only if there is one), lock (1 byte: 0 or 1), data (4 bytes), address (1 byte)
The example gives 02 00 00 14 80 40 00; with password 0x51243648 it is 02 51 24 36 48 00 00 14 80 40 00.
The other side's clock may be up to 1% off.

Where the documents and sigrok disagree: sigrok only takes gaps longer than 20 Tc by default, which is the datasheet's longest write gap. Its options are therefore set
to the datasheet's ranges (gap over 7 Tc, bit 0 = 15 to 33 Tc, bit 1 = 47 to 65 Tc). sigrok's "EM4100" guess at the meaning of blocks 1 and 2 is switched off.
sigrok prints each bit, and after the field has been on for 64 Tc the fields; for block 0 also the parts of the configuration, for block 7 "Password: " again.
It has no error messages of its own: a wrong bit or bit count shows as wrong or missing fields. Its start gap / write gap notes are not compared,
because it also takes the rest before the field comes on for a gap when that is long enough."""
ID, WIRES, IDLE = "t55xx", ["data"], {"data": 0}
STACK = "t55xx:data={data}:start_gap=7:w_gap=7:w_zero_min=15:w_zero_max=33:w_one_min=47:w_one_max=65:em4100_decode=off"
SHOW = "t55xx=bit_value:opcode:lock:data:password:address:bitrate"
LIMITS = [("data", 1, 3300, 5000), ("data", 0, 3300, 400_000)]        # half cycles of 100 to 150 kHz; the longest low is the longest start gap
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
TC = 8000
def message(rng):
    page1 = rng.random() < .15                                        # page 1 has blocks 1 to 3 to write
    return (3 if page1 else 2, rng.getrandbits(32) if rng.random() < .5 else None, rng.randrange(2), rng.getrandbits(32), rng.randint(1, 3) if page1 else rng.randrange(8))
def fields(m): return [(m[0], 2)] + ([] if m[1] is None else [(m[1], 32)]) + [(m[2], 1), (m[3], 32), (m[4], 3)]
def the_bits(m): return [v >> i & 1 for v, n in fields(m) for i in range(n - 1, -1, -1)]
def rx(m): return [b for v, n in fields(m) for b in v.to_bytes((n + 7) // 8, "big")]
def bits(m): return 8 * len(rx(m))
def lines(m):
    op, pw, lock, d, addr = m; f = lambda hi, lo: d >> 32 - lo & (1 << lo - hi + 1) - 1         # the datasheet numbers a block's bits 1 to 32, first one first
    out = [str(b) for b in the_bits(m)] + ["Opcode: " + format(op, "02b")] + ([] if pw is None else ["Password: %X" % pw])
    out += ["Lock: %X" % lock, "Data: %X" % d, "Addr: %X" % addr]
    if addr == 7: out.append("Password: %X" % d)
    if addr == 0:
        rate = ["RF/8", "RF/16", "RF/32", "RF/40", "RF/50", "RF/64", "RF/100", "RF/128"][f(12, 14)]
        mod = ["", "Manchester", "Biphase", "Reserved"][f(16, 17)] or ["Direct", "PSK1", "PSK2", "PSK3", "FSK1", "FSK2", "FSK1a", "FSK2a"][f(18, 20)]
        out += ["Safer Key: %X" % f(1, 4), "Data Bit Rate: " + rate, "Modulation: " + mod, "PSK-CF: " + ["RF/2", "RF/4", "RF/8", "Reserved"][f(21, 22)],
                "AOR: %d" % f(23, 23), "Max-Block: %d" % f(25, 27), "PWD: %d" % f(28, 28), "ST-sequence terminator: %d" % f(29, 29), "POR delay: %d" % f(32, 32)]
    return out
def duration(m): return TC * (50 + 375 + 15 + sum(66 if b else 34 for b in the_bits(m)) + 750 + 100)
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 40_000, []
    def field(cycles, gap):
        nonlocal t
        for _ in range(cycles): out.append((t, {"data": 1})); out.append((t + TC / 2, {"data": 0})); t += TC
        t += (gap - .5) * TC if gap else 0
    field(375, 15)
    for b in the_bits(m): field(56 if b else 24, 10)
    field(750, 0)
    return out
