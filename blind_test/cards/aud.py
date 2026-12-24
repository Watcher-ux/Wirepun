"""AUD (Advanced User Debugger) of Renesas/Hitachi SuperH controllers, branch trace mode: one message is the trace of 2 to 4 branches, clock 10 MHz.

Documents: SH7058 hardware manual (REJ09B0046), chapters on the clock (operating frequency 20 to 80 MHz) and on AUD. Only the clock chapter and the pin list could be read
for this card; the format below is the manual's as the outside reader (which cites it) implements it, and as commonly known; that AUDCK is half the operating
frequency rests on general knowledge. So 10 MHz belongs to a controller running at 20 MHz, the lowest; 20 MHz is typical (sigrok.org/wiki/Protocol_decoder:Aud).

Wires, all driven by the controller being debugged:
    audck                 clock. Real ones never stop; here it may stand still at 0 before and after the message. Rests 0.
    naudsync              0 while address data is on the data lines, otherwise 1. Rests 1.
    audata3 ... audata0   four data lines, audata3 is the highest bit. Rest 0011.
The debugger takes naudsync and audata at each RISING edge of audck. They must be steady from 10 ns before to 10 ns after it; in the card's signal they change at the falling edge.

Clock by clock ("x" = what the four data lines hold at one rising edge):
    idle       naudsync 1, data 0011. Any number of clocks.
    a branch   1 clock with naudsync 1: a command that says how much of the destination address follows
                    1000 = 1 nibble (bits 3-0), 1001 = 2 nibbles (bits 7-0), 1010 = 4 nibbles (bits 15-0), 1011 = 8 nibbles (all 32 bits)
               then that many clocks with naudsync 0: the address nibbles, LOWEST nibble first (bits 3-0, then 7-4, ...)
    then naudsync goes back to 1: idle, or the next command.
Address bits that are not sent are the same as in the branch before. The controller picks the shortest form that holds every changed nibble; if the address is the same
as before it sends 1 nibble. The first branch of a trace always comes with all 32 bits.
Example: branches to 0001A2C4 and then 0001A2F0:
    idle | 1011 | 4 C 2 A 1 0 0 0 | idle ... | 1001 | 0 F | idle
One message:
    at least 1 idle clock (the card's signal has 10)
    each branch, with 1 to 8 idle clocks between two (varies in the card's signal; in talking any number from 0 to 8)
    at least 1 idle clock at the end (the reader needs its rising edge to close the last address; the card's signal has 10), then the clock may stop at 0 or go on idling.
The clock does not pause inside the message. No checksum, no answer.
Allowed when talking: clock high and low each 20 to 65 ns, that is 10 MHz with some room for the duty cycle, or faster.

Message: m = list of 2 to 4 destination addresses, 32 bits, always even (SuperH instructions are 2 bytes long).
Talk: the chip is the traced controller. Listen: the chip is the debugger, it drives nothing.
Bytes (rx): for each branch the command as one byte (08, 09, 0A or 0B), then the address bits that were sent, low byte first; a single nibble makes one byte 0n.
Example above: 0B C4 A2 01 00 09 F0.

sigrok prints each branch's full address. It doesn't show an address that breaks off, so that would be a missing line. It has no error rows."""
ID, WIRES = "aud", ["audck", "naudsync", "audata3", "audata2", "audata1", "audata0"]
IDLE = {"audck": 0, "naudsync": 1, "audata3": 0, "audata2": 0, "audata1": 1, "audata0": 1}
STACK, SHOW = "aud:" + ":".join("%s={%s}" % (w, w) for w in WIRES), "aud=dest"
LIMITS = [("audck", None, 20, 65)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    out = [rng.randrange(1 << 31) << 1]
    for _ in range(rng.randint(1, 3)): k = rng.choice((4, 8, 16, 32)); out.append(out[-1] >> k << k | rng.randrange(1 << k - 1) << 1)      # near and far branches alike
    return out
def nibbles(m):
    """How many nibbles each branch sends."""
    return [8] + [next(n for n in (1, 2, 4, 8) if a >> 4 * n == b >> 4 * n) for a, b in zip(m, m[1:])]
def bits(m): return sum(8 + max(8, 4 * n) for n in nibbles(m))
def lines(m): return ["0x%08X" % a for a in m]
def rx(m): return [x for a, n in zip(m, nibbles(m)) for x in [{1: 8, 2: 9, 4: 10, 8: 11}[n]] + ([a & 15] if n == 1 else [a >> 8 * i & 255 for i in range(n // 2)])]
def duration(m): return 40_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    clocks = [(1, 3)] * 10
    for i, (a, n) in enumerate(zip(m, nibbles(m))):
        clocks += [(1, {1: 8, 2: 9, 4: 10, 8: 11}[n])] + [(0, a >> 4 * k & 15) for k in range(n)] + [(1, 3)] * (1 + (a >> 1) % 8 if i < len(m) - 1 else 10)
    out, t = [], 3000
    for s, d in clocks: out += [(t, {"audck": 0, "naudsync": s, **{"audata%d" % i: d >> i & 1 for i in range(4)}}), (t + 50, {"audck": 1})]; t += 100
    return out + [(t, dict(IDLE))]
