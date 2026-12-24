"""EM4100: a read-only 125 kHz RFID tag sending its number, Manchester code, 64 carrier clocks a bit (1953.125 bit/s).

Documents: EM Microelectronic EM4100 and EM4102 datasheets (static.chipdip.ru/lib/306/DOC011306601.pdf and
www.mikrocontroller.net/attachment/116995/EM4102_Data_Sheet.pdf): memory array, parities, "64 clocks per bit" version, "when the
64 bits data string is outputted, the output sequence is repeated continuously until power goes off".

WIRE  data: the tag's modulator signal, or the same signal after a reader's demodulator. High = modulator off = rest. Always
  driven by the tag. The 125 kHz carrier itself is not on the wire (a real tag needs a coil), so the bit clock is the sender's own.
TALK  the chip is the tag. LISTEN  the chip is the reader's receiver, it only listens.

THE STRING  64 bits, sent in this order:
  9 header bits, all 1
  10 rows of 5 bits: 4 data bits, most significant first, then 1 even parity bit (the XOR of those 4 bits)
  4 column parity bits: column 1 (the first data bit of each row) first; each is the XOR of that column over the 10 rows
  1 stop bit, 0
  The 40 data bits are 5 bytes, most significant bit first: one version/customer byte, then four bytes of number. So row 1 is the
  high half of the version byte, row 2 its low half, and so on.
EXAMPLE  bytes 06 00 12 59 E3:
  header 111111111, rows 00000 01100 00000 00000 00011 00101 01010 10010 11101 00110, columns 0100, stop 0.
  (Each group of 5 = 4 data bits and their parity: 6 = 0110 has parity 0, 1 = 0001 has parity 1.)

BIT CODE  Manchester. One bit lasts 64 carrier clocks = 512 us, two halves of 256 us:
  1 = high for the first half, low for the second        0 = low for the first half, high for the second
  so a level lasts 256 us or 512 us. Allowed: 3% off. (Which way round a 1 is depends on the receiver; this is the way sigrok calls
  "active-high".) Rest is high.

ONE MESSAGE  The tag is held to a reader for a bit more than two strings, as a reader needs two equal copies to trust a number.
  First the line rests high while the tag powers up: 1.2 ms in listening; when talking, at least 0.2 ms and at most 1.2 ms from the
  moment the engines start (with less, the reader misses the first 1, whose high half looks just like the rest level). Then the
  string is sent twice with no gap between the copies, and then a third copy begins straight away, because a tag repeats for as long as it has power. The tag loses its power early in the
  third copy: in the listening test after exactly one bit of it (a 1: high 256 us, low 256 us), then the line stays high. When
  talking you must send at least that first bit of the third copy too (the reader closes the last stop bit on it) and may stop there
  or go on repeating: the recording ends within the third copy's header.

m = [version byte, number byte 1, 2, 3, 4]
rx = the five bytes of the first copy, then the five bytes of the second copy: 10 bytes, just as they came. (No header, parity or
  stop bits. They must not be reported if only the 1 of the third copy came.)
"""
ID, WIRES, IDLE = "em4100", ["data"], {"data": 1}
STACK = "em4100:data={data}:polarity=active-high:datarate=64:coilfreq=125000"
SHOW = "em4100=header:version-customer:data:rowparity-ok:rowparity-err:colparity-ok:colparity-err:stopbit:tag"
BIT = 64 / 125000 * 1e9
LIMITS = [("data", None, BIT / 2 * .97, BIT * 1.03)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return [rng.randrange(256) for _ in range(5)]
def bits(m): return 2 * (40 + 16 + 8)        # two copies of: data, 10 row parities, 4 column parities
def lines(m):
    out = ["Header"]
    for i, b in enumerate(m):
        for n in (b >> 4, b & 15): out += ["%s: %X" % ("Data" if i else "Version/customer", n), "Row parity: OK"]
    out += ["Stop bit"] + ["Column parity %d: OK" % i for i in (1, 2, 3, 4)] + ["Tag: " + bytes(m).hex().upper()]
    return out * 2
def rx(m): return m * 2
def duration(m): return 1.5e6 + BIT * 131
# ---- the reference signal: not shown to the program writer ----
def string(m):
    rows = [[n >> i & 1 for i in (3, 2, 1, 0)] for b in m for n in (b >> 4, b & 15)]
    return [1] * 9 + [x for r in rows for x in r + [sum(r) & 1]] + [sum(r[i] for r in rows) & 1 for i in range(4)] + [0]
def reference(m):
    t, out = 1.2e6, []
    for b in string(m) * 2 + [1]: out += [(t, {"data": b}), (t + BIT / 2, {"data": 1 - b})]; t += BIT
    return out + [(t, {"data": 1})]
