"""TDM audio, 8 channels of 16 bits at 48 kHz: one message is two frames, one right after the other (16 samples), bit clock 6.144 MHz.

Document: Analog Devices ADAU7118 datasheet, serial port in TDM mode (https://www.mouser.com/pdfDocs/ADAU7118.pdf): 16-bit slots, 8 of them (BCLK =
128 x the sample rate), data one bit after the frame sync. The same format is known as "DSP mode A" or "TDM, 1 bit delay" in codecs; that name,
and taking two frames as a message because TDM frames always follow each other without a gap, rest on general knowledge.

Wires, all driven by the sending side, which is also the clock master:
    clock   bit clock, 162.76 ns period, half high, half low. Rests 0 before and after the message (a real one never stops).
    frame   frame sync, rests 0
    data    samples, rests 0
frame and data change at the FALLING edge of clock; the receiver takes both at the RISING edge. They must be steady from 10 ns before
to 10 ns after each rising edge.
One frame is 128 clocks: slot 1 (channel 1) to slot 8 (channel 8), 16 bits each, MOST significant bit first, nothing in between.
frame is 1 for one clock period: the one just BEFORE the first bit of slot 1. In more words: the rising edge of clock that finds
frame = 1 for the first time carries the last bit of the frame before; the next rising edge carries bit 15 of channel 1.
The whole message, counted in rising edges of clock:
    1 or more clocks with frame = 0 (their data doesn't matter; the card's own signal has 3)
    1 clock with frame = 1, data doesn't matter
    128 clocks: frame A, channels 1 to 8. During the last one (bit 0 of channel 8) frame = 1 again.
    128 clocks: frame B, channels 1 to 8. frame stays 0, also during the last one.
    then the clock stops at 0. Up to 8 more clocks with frame = 0 do no harm.
The clock must not pause anywhere between the first frame sync and the last bit.
Allowed when talking: clock high and low each 60 to 115 ns, so a little over or under 48 kHz is fine (the receiver follows the clock; the
datasheet itself allows 4 to 192 kHz and levels from 18 ns). frame high for one clock period; the receiver looks only at its rising edge.
There is no checksum.

Message: m = 16 samples, each 0..65535 (two's complement audio, taken as plain 16-bit words): frame A channels 1 to 8, then frame B channels 1 to 8.
Talk: the chip is the source (a converter or processor that is clock master). Listen: the chip is the receiver and drives nothing.
Bytes (rx): 32 bytes, the samples in that order, high byte first. Example: channel 1 = 1234, channel 2 = ABCD -> 12 34 AB CD ...

sigrok prints every slot of both frames with its channel number and value."""
ID, WIRES, IDLE = "tdm_audio", ["clock", "frame", "data"], {"clock": 0, "frame": 0, "data": 0}
STACK = "tdm_audio:clock={clock}:frame={frame}:data={data}:bps=16:channels=8:edge=rising"
SHOW = "tdm_audio=" + ":".join("ch%d" % i for i in range(8))
LIMITS = [("clock", None, 60, 115), ("frame", 1, 120, 230), ("data", None, 120, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return [rng.randrange(65536) for _ in range(16)]
def bits(m): return 256
def lines(m): return ["Channel %d: %04x" % (i % 8 + 1, x) for i, x in enumerate(m)]
def rx(m): return [b for x in m for b in (x >> 8, x & 255)]
def duration(m): return 60_000                            # the message takes 42.5 us
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    P, t, out = 1e9 / 6.144e6, 5000, []
    d = [0] * 4 + [x >> i & 1 for x in m for i in range(15, -1, -1)]
    for i, b in enumerate(d): out += [(t, {"clock": 0, "frame": int(i in (3, 131)), "data": b}), (t + P / 2, {"clock": 1})]; t += P
    return out + [(t, {"clock": 0, "frame": 0, "data": 0})]
