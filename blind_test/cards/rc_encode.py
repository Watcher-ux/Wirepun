"""PT2262 / HX2262 remote control encoder: one key press = one Code Frame = the same code word four times, short pulse 350 us.

Documents: Princeton PT2262 datasheet (https://mantech.co.za/Datasheets/Products/pt2262_s.pdf) and the compatible HX2262
(https://www.mikrocontroller.net/attachment/599366/HX2262.pdf). This is the chip in 433 MHz key fobs and power socket remotes.
The wire `data` is the encoder's DOUT, which keys the transmitter. It rests low.

Time unit. a = one period of the encoder's oscillator. Here 4a = 350 us (a = 87.5 us), usual for 433 MHz remotes. Below,
S (short) = 4a = 350 us and L (long) = 12a = 1050 us. All times scale together. Each pulse may be 20% off, long must stay 3 x short.

Code bits. There are three kinds, each 32a = 2.8 ms long and made of two pulse cycles, each starting high:
    "0"   high S, low L, high S, low L
    "1"   high L, low S, high L, low S
    "f"   high S, low L, high L, low S        (f: the encoder's pin is left floating)
Sync bit: high S (4a), then low 124a = 10.85 ms; 128a = 11.2 ms together.
Code word: 12 code bits, then the sync bit: 512a = 44.8 ms. The 12 bits go out in the order of the pins:
    A0 first, A1 ... A7, then D3, D2, D1, D0 (the pins called A8/D3 to A11/D0).
Code Frame: four code words, all the same, one after the other with nothing between them (179.2 ms). After the fourth sync bit
the line stays low.

Message: m = the 12 code bits in sending order, as a string over "0", "1", "f", for example "0f10ff110110". The first eight
are the address (each 0, 1 or f), the last four are the keys' data (only 0 or 1: data pins can't float). This is the common
arrangement with 8 address pins and 4 keys. There is no checksum: a receiver compares repeated words.

Talk: the chip is the encoder and sends the whole Code Frame: the code word four times.
Listen: the chip is the receiver. The frame holds one message, sent four times, so it hands the code word to the host ONCE per
frame (from whichever of the four words it likes). Receivers of this family also report a key press, not each repeat.
Bytes (rx): 3 bytes. Each code bit becomes two bits, "0" = 00, "1" = 11, "f" = 01; the first code bit sits at the top of the
first byte. Example: "0f10ff110110" -> 00 01 11 00 | 01 01 11 11 | 00 11 11 00 -> 1C 5F 3C.
The encoder's clock is a resistor and an RC oscillator, so when the chip listens all times may be up to 5% off, all by the same factor.
The line is low for at least 5 ms before the first word and stays low after the last."""
ID, WIRES, IDLE = "rc_encode", ["data"], {"data": 0}
STACK, SHOW = "rc_encode:data={data}", "rc_encode=bit-0:bit-1:bit-f:bit-U:bit-sync"
A = 87_500                                                # ns: one oscillator period
WORDS = 4
LIMITS = [("data", 1, 4 * A * .8, 12 * A * 1.2), ("data", 0, 4 * A * .8, 124 * A * 1.2)]
CLOCK_ERROR = 0.05
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return "".join(rng.choice("01f") for _ in range(8)) + "".join(rng.choice("01") for _ in range(4))
def bits(m): return 24                                    # the code word once: the repeats are the encoder's work
def lines(m): return (list(m) + ["Sync"]) * WORDS
def rx(m):
    v = 0
    for x in m: v = v << 2 | {"0": 0, "1": 3, "f": 1}[x]
    return list(v.to_bytes(3, "big"))
def duration(m): return 5e6 + WORDS * 512 * A + 5e6
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5e6, []
    def pulse(high, low):
        nonlocal t
        out.append((t, {"data": 1})); out.append((t + high * A, {"data": 0})); t += (high + low) * A
    for _ in range(WORDS):
        for x in m:
            pulse(*((12, 4) if x == "1" else (4, 12)))
            pulse(*((4, 12) if x == "0" else (12, 4)))
        pulse(4, 124)
    return out
