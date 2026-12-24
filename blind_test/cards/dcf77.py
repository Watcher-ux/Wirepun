"""DCF77: the German time signal, as a radio clock's receiver module puts it on its output. One message is one whole minute: 59 second marks, 1 bit a second.

Documents: PTB, "Time and Standard Frequency Station DCF77" (PTB-Mitteilungen; embedded.fel.cvut.cz, PTBMitt_50a_DCF77_engl.pdf): lengths of the marks,
missing mark 59, announcement bits; Meinberg's DCF77 page (www.meinbergglobal.com/english/info/dcf77.htm); weights of the BCD bits as on en.wikipedia.org/wiki/DCF77.
That modules give a high pulse for each mark, and the tolerances below, rest on general knowledge.

WIRE  data: 1 while the transmitter lowers its carrier (a second mark), otherwise 0. Rest: 0. Driven by the sender only. The 77.5 kHz carrier is not on the wire.
TALK  the chip is the sender (a DCF77 simulator or receiver module). LISTEN  the chip is the clock, it only listens.

SECOND MARKS  At the start of each second the line goes high: for 100 ms = bit 0, for 200 ms = bit 1. Then it is low until the next second.
  From rising edge to rising edge is 1000 ms. In second 59 there is no mark, so 2000 ms pass from mark 58 to mark 0 of the next minute: this is how a
  clock finds the start of the minute.
THE MINUTE  bit n is sent in second n. Numbers are BCD, least significant bit first.
   0       always 0 (minute mark)
   1-14    weather and civil warning data, 14 bits; bit 1 is the lowest bit of m["weather"]
   15      call bit                                     16  A1: change between CET and CEST is announced
   17, 18  Z1, Z2: 1 0 = CEST (summer time), 0 1 = CET   19  A2: leap second is announced
   20      always 1 (start of the time)
   21-27   minute, weights 1 2 4 8 10 20 40             28  P1: even parity over bits 21-28
   29-34   hour, weights 1 2 4 8 10 20                  35  P2: even parity over bits 29-35
   36-41   day of the month, weights 1 2 4 8 10 20
   42-44   day of the week, weights 1 2 4, 1 = Monday ... 7 = Sunday
   45-49   month, weights 1 2 4 8 10                    50-57  year without century, weights 1 2 4 8 10 20 40 80
   58      P3: even parity over bits 36-58
  Even parity: the parity bit makes the number of ones in the range, itself included, even. That is the only check.
WHAT IS ON THE WIRE  a cut from the endless signal:
  1. low for 1900 ms: the rest of the minute before, with its missing mark 59. When talking: the first rising edge between 1700 and 2300 ms after the start.
  2. marks 0 to 58
  3. no mark in second 59; then mark 0 of the next minute, 100 ms high, 2000 ms after the rising edge of mark 58: the moment the time just sent is valid.
  4. low, for good: the cut ends here, no mark 1 follows. The recording runs until 63.2 s after the start.
Allowed when talking: marks 90 to 110 ms and 190 to 210 ms, low times 780 to 920 ms (1780 to 1920 ms around second 59), so everything within 1 % is fine.
A minute with a leap second has 60 marks; it does not come up here (A2 can be 1, but then the minute is not 0).

m = {"weather": 0..16383, "call": 0/1, "a1": 0/1, "cest": 0/1, "a2": 0/1, "minute": 0..59, "hour": 0..23, "day": 1..31, "dow": 1..7, "month": 1..12, "year": 0..99}
  a real date of 2000 to 2099; cest fits the month. The announcement bits are random, far more often 1 than in real life.
rx = 8 bytes: the 59 bits of the minute as they came, bit 0 of the minute in bit 0 (lowest) of the first byte, bit 7 in its bit 7, bit 8 in bit 0 of the second byte, and
  so on; the top 5 bits of the last byte are 0. Handed over once. Mark 0 of the next minute is not handed over.
EXAMPLE  weather 0, call 0, a1 0, CET, a2 0, 21:37 on Thursday 24.12.26: bits 21-28 = 1110 110 1, 29-35 = 1000 01 0, 36-41 = 0010 01, 42-44 = 001, 45-49 = 0100 1,
  50-57 = 0110 0100, 58 = 0.  rx = 00 00 F4 36 44 52 9A 00.

The reader measures lengths to about 10 ms and takes 40 to 160 ms for a 0 and 161 to 260 ms for a 1. It prints every bit, every field and all three parity checks."""
import datetime
ID, WIRES, IDLE = "dcf77", ["data"], {"data": 0}
STACK, SHOW = "dcf77:data={data}", "dcf77=bits:fields:warnings"
LIMITS = [("data", 1, 90e6, 210e6), ("data", 0, 780e6, 1920e6)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    d = datetime.date(2000, 1, 1) + datetime.timedelta(rng.randrange(36525)); mi = rng.randrange(60)
    return dict(weather=rng.randrange(1 << 14), call=rng.randrange(2), a1=rng.randrange(2), cest=1 if 4 <= d.month <= 9 else rng.randrange(2) if d.month in (3, 10) else 0,
                a2=rng.randrange(2) if mi else 0, minute=mi, hour=rng.randrange(24), day=d.day, dow=d.isoweekday(), month=d.month, year=d.year % 100)
def minute(m):
    """The 59 bits, in the order sent."""
    def num(v, n): v = v // 10 << 4 | v % 10; return [v >> i & 1 for i in range(n)]
    def even(b): return b + [sum(b) & 1]
    return ([0] + [m["weather"] >> i & 1 for i in range(14)] + [m["call"], m["a1"], m["cest"], 1 - m["cest"], m["a2"], 1] + even(num(m["minute"], 7))
            + even(num(m["hour"], 6)) + even(num(m["day"], 6) + num(m["dow"], 3) + num(m["month"], 5) + num(m["year"], 8)))
def bits(m): return 80                                    # weather 16, the five flags 8, six numbers of 8, three parity bits 8
def lines(m):
    b = minute(m); no = lambda x: "" if x else "not "
    say = {0: "Start of minute (always 0)", 14: "Special bits: {:014b}".format(m["weather"]), 15: "Call bit: %sset" % no(m["call"]), 16: "Summer time announcement: %sactive" % no(m["a1"]),
           17: "CEST: %sin effect" % no(m["cest"]), 18: "CET: %sin effect" % no(not m["cest"]), 19: "Leap second announcement: %sactive" % no(m["a2"]), 20: "Start of encoded time (always 1)",
           27: "Minutes: %d" % m["minute"], 28: "Minute parity: OK", 34: "Hours: %d" % m["hour"], 35: "Hour parity: OK", 41: "Day: %d" % m["day"],
           44: "Day of week: %d (%s)" % (m["dow"], "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()[m["dow"] - 1]),
           49: "Month: %d (%s)" % (m["month"], "January February March April May June July August September October November December".split()[m["month"] - 1]),
           57: "Year: %d" % m["year"], 58: "Date parity: OK"}
    return [x for i, v in enumerate(b) for x in ["Bit %d: %d" % (i, v)] + ([say[i]] if i in say else [])] + ["Bit 0: 0", say[0]]
def rx(m): b = minute(m); return [sum(x << i for i, x in enumerate(b[k:k + 8])) for k in range(0, 59, 8)]
def duration(m): return 63.2e9
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    out = []
    for i, b in list(enumerate(minute(m))) + [(60, 0)]: t = 1.9e9 + i * 1e9; out += [(t, {"data": 1}), (t + (200e6 if b else 100e6), {"data": 0})]
    return out
