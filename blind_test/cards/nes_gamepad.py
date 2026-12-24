"""Nintendo NES standard gamepad: one message is one poll: the console latches the eight buttons and clocks them out, one bit each.

Documents: nesdev wiki "Standard controller" (https://www.nesdev.org/wiki/Standard_controller): levels, edges, order of the buttons. Times: measured on a real NES running Super Mario Bros.
(https://archive.nes.science/nesdev-forums/f9/t12565.xhtml): latch about 4 us, first clock about 9 us after it, clock period about 10 us, clock low about 0.5 us.

WIRES
    latch  (OUT0)  from the console, rests 0. High = the pad's shift register keeps loading the buttons
    clk    (CUP)   from the console, rests 1. Goes low while the console reads a bit
    data   (D1)    from the pad.  0 = button pressed, 1 = not pressed
THE POLL
    latch goes to 1 for 4 us (allowed 2 to 20). While it is 1, data shows button A; when it falls the eight buttons are held.
    5 us after latch falls (allowed 3 to 20) come 8 clock pulses, each low for 0.5 us (allowed 0.3 to 7), one every 10 us (allowed 7 to 20) from falling edge to falling edge.
    The console takes data while clk is low (sigrok at the falling edge). The RISING edge of clk brings the next button.
    Order: A, B, Select, Start, Up, Down, Left, Right.   After the 8th rising edge the original pad puts out 0 until the next latch.
    The pad's data must be right from 1 us after latch rises, and from 1 us after each rising edge of clk, and stay so until the next rising edge of clk.
    There is no checksum, no start bit and no answer. A new latch pulse always starts over, at any time.

m = the byte as it is on the wire, first bit (A) = bit 7, last (Right) = bit 0, 0 = pressed. Example: 7E = A and Right pressed. Every value may come (a worn or foreign pad can press left and right at once).
TALK    the chip is the GAMEPAD: it has m from its host before the poll and shifts it out when the console asks. class Partner is the console; it doesn't look at data. Its latch pulse comes 60 us after the start.
        Until the console takes hold of its wires, at most a few us after the start, latch may float high; data's level outside the poll doesn't matter.
LISTEN  the chip gets the buttons from the wires: all three wires are driven by the card and the chip only listens, like the input displays that are clipped to a pad's cable. It drives nothing.
        The console's own side (making latch and clk) is NOT tested: what the console reads has no way to show on the wires, so a test of it would prove only the clock pulses.
rx = [m], one byte for each poll. In listening the 0 after the 8th bit is there, and data is 0 before the latch.
READER  sigrok's spi decoder without chip select (clock idle 1, taken at the falling edge) prints the byte in hex, its nes_gamepad decoder the buttons by name; it calls Up, Down, Left, Right North, South, West, East,
        and prints "Gamepad is not connected" for 00."""
ID, WIRES, IDLE = "nes_gamepad", ["latch", "clk", "data"], {"latch": 0, "clk": 1, "data": 0}
STACK = "spi:clk={clk}:miso={data}:cpol=1:cpha=0,nes_gamepad"
SHOW = "spi=miso-data:warnings,nes_gamepad=button:no-press:not-connected"
LIMITS = [("data", None, 1000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return 255 if rng.random() < .05 else rng.randrange(256)
def bits(m): return 8
def rx(m): return [m]
def lines(m):
    names = "A B Select Start North South West East".split()
    text = {0: "Gamepad is not connected", 255: "No button is pressed"}.get(m) or " + ".join(n for i, n in enumerate(names) if not m >> 7 - i & 1)
    return [text, "%02X" % m]
def duration(m): return 200_000
def console(t):
    out = [(t, {"latch": 1}), (t + 4000, {"latch": 0})]
    for i in range(8): out += [(t + 9000 + i * 10_000, {"clk": 0}), (t + 9500 + i * 10_000, {"clk": 1})]
    return out
class Partner:
    """The console: it takes its two wires at the first look and makes one poll, 60 us after the start."""
    def __init__(s, m): s.done = False
    def see(s, ns, w):
        if s.done: return []
        s.done = True; return [(0, {"latch": 0, "clk": 1})] + [(t - ns, x) for t, x in console(60_000)]
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    pad = [(60_100, {"data": m >> 7})] + [(60_000 + 9700 + i * 10_000, {"data": m >> 6 - i & 1 if i < 7 else 0}) for i in range(8)]
    return sorted(console(60_000) + pad, key=lambda x: x[0])
