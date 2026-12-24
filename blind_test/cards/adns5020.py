"""Avago ADNS-5020-EN optical mouse sensor on its 3-wire serial port, at 500 kHz: one message is one register write, or 1 to 3 register reads one after the other (as a mouse does with Motion,
Delta_X, Delta_Y).

Documents: ADNS-5020-EN datasheet (https://dtsheet.com/doc/729173/avago-adns-5020-en): port, registers, timing, SCLK at most 1 MHz; and the datasheet of the almost equal ADNS-5050
(https://www.espruino.com/datasheets/ADNS5050.pdf) for the time between reads. General knowledge: SCLK rests high (as the drawings show it), 500 kHz as a usual speed, the letting go of SDIO.

WIRES
    ncs    chip select, active LOW, rests 1                                  driven by the controller
    sclk   clock, rests 1                                                    driven by the controller
    sdio   data, one wire for BOTH directions, let go at rest, pull-up       driven by the controller, except for the data byte of a read: that comes from the sensor
Every byte goes most significant bit first. Data changes after the FALLING edge of sclk and is taken by the other side at the RISING edge, in both directions.

TRANSACTION  ncs low, 16 clocks, ncs high
    write   1aaaaaaa dddddddd      both bytes from the controller
    read    0aaaaaaa dddddddd      address from the controller, then a pause with sclk high of at least 4 us (tSRAD), then the data byte from the sensor
  Hand-over in a read: the controller holds the last address bit at least 500 ns after its rising edge, and lets go of sdio at most 3.5 us after it, in the pause. The sensor drives from the first falling
  edge of the data byte on, each bit out at most 120 ns after its falling edge. It lets go of sdio after ncs rises, within 500 ns. The controller doesn't drive sdio before that.
ONE MESSAGE  one write, or 1 to 3 reads, each with its own ncs low.
    Read:  00 Product_ID (always 12)  01 Revision_ID (01)  02 Motion  03 Delta_X  04 Delta_Y  05 SQUAL  06 Shutter_Upper  07 Shutter_Lower  08 Maximum_Pixel  09 Pixel_Sum  0A Minimum_Pixel
           0B Pixel_Grab  0D Mouse_Control  3F Inv_Rev_ID (FE).    Write:  02 (any value clears it)  0B (any value)  0D  3A Chip_Reset (always 5A).    The burst read (63) isn't used.
ANSWER  what the sensor has in its register, known before the message starts.

TIMES  nominal: sclk 1 us low, 1 us high, no gap between the bytes of a write, 5 us from the last rising edge of the address to the first falling edge of the data in a read.
  Allowed: sclk low and high at least 490 ns each, no longest time; sdio steady from 120 ns before to 100 ns after the rising edge; ncs low at least 120 ns before the first falling edge of sclk; after the
  last rising edge ncs stays low at least 120 ns in a read, 20 us in a write; ncs high at least 1 us between two reads.
  In talking the sensor's bits come 120 ns after the falling edge; if the pause was shorter than 4 us, or ncs high shorter than 500 ns, it doesn't answer. (The reader and the limits don't check the 20 us.)
  In listening sdio changes with the falling edge, ncs falls 1 us before the first falling edge; the controller lets go 1 us after the last rising edge of the address; ncs rises 1 us after the
  last rising edge of a read, 25 us after that of a write; ncs stays high 5 us between reads.

m = list of transactions: {"write": True/False, "reg": address, "data": byte}; in a read, data is what the sensor answers.
TALK    the chip is the controller; class Partner is the sensor.
LISTEN  the chip is the sensor's serial port; its host gives it the data of the reads, in order, before the start.
rx = the bytes the controller sent: for a write both, for a read the address alone. Examples: read 02, 03, 04 -> 02 03 04. Write 01 to 0D -> 8D 01.
READER  sigrok's spi decoder (mode 3) with sdio as its data line prints both bytes in hex; its adns5020 decoder prints the register's name and the value, read values as decimal numbers from 0 to 255,
  written ones in hex."""
ID, WIRES, IDLE = "adns5020", ["ncs", "sclk", "sdio"], {"ncs": 1, "sclk": 1, "sdio": None}
STACK = "spi:cs={ncs}:clk={sclk}:mosi={sdio}:cpol=1:cpha=1,adns5020"
SHOW = "spi=mosi-data:warnings,adns5020=read:write:warning"
LIMITS = [("sclk", None, 490, None), ("ncs", 0, 18_500, None), ("ncs", 1, 1000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["sdio"]
HALF = 1000
REGS = {0: "Product_ID", 1: "Revision_ID", 2: "Motion", 3: "Delta_X", 4: "Delta_Y", 5: "SQUAL", 6: "Shutter_Upper", 7: "Shutter_Lower", 8: "Maximum_Pixel", 9: "Pixel_Sum", 10: "Minimum_Pixel",
    11: "Pixel_Grab", 13: "Mouse_Control", 0x3A: "Chip_Reset", 0x3F: "Inv_Rev_ID"}
def message(rng):
    r = rng.randrange
    if rng.random() < .35: a = rng.choice([2, 11, 13, 13, 0x3A]); return [dict(write=True, reg=a, data=0x5A if a == 0x3A else r(256))]
    regs = [2, 3, 4] if rng.random() < .4 else [rng.choice([a for a in REGS if a != 0x3A]) for _ in range(rng.randint(1, 3))]
    return [dict(write=False, reg=a, data={0: 0x12, 1: 1, 0x3F: 0xFE}.get(a, r(256))) for a in regs]
def bits(m): return 16 * len(m)
def rx(m): return [b for x in m for b in ([0x80 | x["reg"], x["data"]] if x["write"] else [x["reg"]])]
def lines(m, alone=False):
    out = []
    for x in m:
        d = 255 if alone and not x["write"] else x["data"]
        out += ["%02X" % (x["write"] << 7 | x["reg"]), REGS[x["reg"]] + (": %#x" if x["write"] else ": %d") % d, "%02X" % d]
    return out
def lines_alone(m): return lines(m, True)                                            # nobody answers: sdio floats up
def duration(m): return 20_000 + 50_000 * len(m) + 50_000
class Partner:
    """The sensor: takes the address, and in a read sends the message's data byte."""
    def __init__(s, m): s.m, s.w, s.on, s.up, s.idle, s.n = list(m), {"ncs": 1, "sclk": 1}, False, 0, -1e9, 0
    def see(s, ns, w):
        act, was = [], s.w; s.w = dict(w)
        if was["ncs"] and not w["ncs"]: s.on = ns - s.idle >= 500; s.n = s.byte = 0; s.now = s.m.pop(0) if s.m else None
        elif w["ncs"] and not was["ncs"]: s.on = False; s.idle = ns; act = [(400, {"sdio": None})]
        elif s.on and w["sclk"] and not was["sclk"]:
            s.n += 1; s.up = ns
            if s.n <= 8: s.byte = s.byte << 1 | w["sdio"]
        elif s.on and was["sclk"] and not w["sclk"] and s.n >= 8 and s.now and not s.now["write"]:
            if s.n == 8 and (ns - s.up < 3990 or s.byte != s.now["reg"]): s.on = False
            elif s.n < 16: act = [(120, {"sdio": s.now["data"] >> 15 - s.n & 1})]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 20_000, []
    for x in m:
        out.append((t - 1000, {"ncs": 0})); v = (x["write"] << 7 | x["reg"]) << 8 | x["data"]
        for i in range(16):
            if i == 8 and not x["write"]: t += 5000 - HALF
            if i < 8 or x["write"]: out.append((t, {"sclk": 0, "sdio": v >> 15 - i & 1}))
            else: out.append((t, {"sclk": 0}))
            out.append((t + HALF, {"sclk": 1})); t += 2 * HALF
            if i == 7 and not x["write"]: out.append((t, {"sdio": None}))
        t += -HALF + (25_000 if x["write"] else 1000); out.append((t, {"ncs": 1, "sdio": None})); t += 6000
    return out
