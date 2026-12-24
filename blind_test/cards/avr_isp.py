"""AVR in-system programming (ISP) of an ATmega48, 88 or 168 over SPI wires and RESET, clock 125 kHz: one message is one whole short programming session: RESET low, 20 ms wait, Programming Enable,
1 to 3 more instructions, wait, RESET high.

Documents: Microchip's AVR data sheets, "Serial Programming Algorithm"
(https://onlinedocs.microchip.com/oxy/GUID-80B1922D-872B-40C8-A8A5-0CBE009FD908-en-US-3/GUID-9DE9B4C7-11D2-48C7-BDA7-80C3498E67AC.html) and "Serial Programming Instruction Set"
(https://onlinedocs.microchip.com/oxy/GUID-EC8D3BAB-0B5E-454F-AB6E-6A7C91C6F103-en-US-3/GUID-737FF6A5-3611-41DC-AC95-55D5B0568D27.html).
General knowledge: SCK high and low longer than 2 CPU clocks (2 us at the 1 MHz a new part runs at), so 125 kHz as a usual speed; the waits after writing (chip erase 9 ms, flash page 4.5 ms, EEPROM byte 3.6 ms);
the signatures; that every byte is echoed, not only the 53 that the documents speak of (sigrok's reader checks the echo too).

WIRES
    reset  RESET, active LOW, rests 1       driven by the programmer
    sck    clock, rests 0                   driven by the programmer
    mosi   data to the AVR, rests 0         driven by the programmer
    miso   data from the AVR, which drives it only while reset is low; otherwise let go
Every byte goes most significant bit first. Both sides take data on the RISING edge of sck and change it after the falling edge.

ONE MESSAGE  reset falls (sck is 0); at least 20 ms later the instructions follow, 4 bytes (32 clocks) each: first always AC 53 00 00, Programming Enable, then one of
    signature       30 00 00 00, 30 00 01 00, 30 00 02 00                               answers 1E, 92, 05 (ATmega48) or 1E, 93, 0A (88) or 1E, 94, 06 (168)
    fuses and lock  1 to 3 of: 50 00 00 00 (fuses), 58 08 00 00 (high fuses), 50 08 00 00 (extended fuses), 58 00 00 00 (lock bits)
    read memory     1 to 3 of: 20 hh ll 00 (flash, low byte of word hhll), 28 hh ll 00 (flash, high byte), A0 hh ll 00 (EEPROM)
    write flash     40 00 ll dd (load low byte of a word), 48 00 ll dd (load its high byte), 4C hh ll 00 (write the page)
    write EEPROM    C0 hh ll dd                      chip erase      AC 80 00 00
  At least 9 ms after the last clock (the longest writing time, always kept) reset rises: the session is over. Writing fuses isn't used: sigrok's reader takes it for a chip erase.
ANSWER  on miso the AVR sends, while a byte comes in, the byte it took in just before: byte 1 of an instruction is answered with byte 4 of the one before, byte 2 with byte 1, byte 3 with byte 2, byte 4
  with byte 3. Only in instructions that read (first byte 20 28 30 50 58 A0) the answer to byte 4 is the byte read; that is known to the AVR before the message starts, m["back"]. So the echo depends on
  what has just come in, as in the real part, where it is the same shift register; the level during the very first byte doesn't matter.
  Each bit is out after the falling edge before it (the first of a byte after the falling edge that ends the byte before). The real part takes well under 1 us; in listening it is enough if
  miso is right from 500 ns before the rising edge to 500 ns after it, and let go within 100 us after reset rises.

TIMES  nominal: sck 4 us high, 4 us low, no gaps; first rising edge 20.5 ms after reset falls; reset rises 9.5 ms after the last falling edge.
  Allowed: sck high and low at least 2 us each, no longest time; mosi steady from 500 ns before to 500 ns after the rising edge; the waits at least 20 ms and 9 ms; everything over 34 ms after the start.
  In talking the AVR doesn't answer if the first clock comes sooner than 20 ms after reset fell, or if the first instruction isn't Programming Enable.
  In listening mosi changes with the falling edge of sck.

m = {"send": [[4 bytes], ...], "back": [one byte for each instruction that reads]}.
TALK    the chip is the programmer; class Partner is the AVR.
LISTEN  the chip is the AVR's side; its host gives it m["back"] before the start.
rx = all bytes that came on mosi, in order. Example: reading the high fuses, DF: m = {"send": [[AC, 53, 00, 00], [58, 08, 00, 00]], "back": [DF]}, rx = AC 53 00 00 58 08 00 00; on miso come
  xx AC 53 00  00 58 08 DF.
READER  sigrok's spi decoder with reset as chip select prints each mosi byte in hex; its avr_isp decoder the instructions, the answers and the part's name, and warns of a wrong echo. It knows only some of the
  instructions; the others it prints as "Unknown command", with all 4 bytes both ways, and that is expected here."""
ID, WIRES, IDLE = "avr_isp", ["reset", "sck", "mosi", "miso"], {"reset": 1, "sck": 0, "mosi": 0}
STACK = "spi:cs={reset}:clk={sck}:mosi={mosi}:miso={miso},avr_isp"
SHOW = "spi=mosi-data:warnings,avr_isp"
LIMITS = [("sck", None, 2000, None), ("reset", 0, 29_200_000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["miso"]
HALF = 4000
READS = (0x20, 0x28, 0x30, 0x50, 0x58, 0xA0)
PARTS = {0x92: (0x05, "ATmega48"), 0x93: (0x0A, "ATmega88"), 0x94: (0x06, "ATmega168")}
def message(rng):
    r = rng.randrange; kind = rng.choice(["sig", "fuse", "fuse", "read", "read", "flash", "flash", "eeprom", "erase"]); n = rng.randint(1, 3); back = [r(256) for _ in range(n)]
    if kind == "sig": f = rng.choice(list(PARTS)); x, back = [[0x30, 0, i, 0] for i in range(3)], [0x1E, f, PARTS[f][0]]
    elif kind == "fuse": x = [rng.choice([[0x50, 0, 0, 0], [0x58, 8, 0, 0], [0x50, 8, 0, 0], [0x58, 0, 0, 0]]) for _ in range(n)]
    elif kind == "read": x = [[op, r(8) if op != 0xA0 else r(2), r(256), 0] for op in (rng.choice([0x20, 0x28, 0xA0]) for _ in range(n))]
    else:
        a = r(8), r(256); back = []
        x = {"flash": [[0x40, 0, a[1] & 31, r(256)], [0x48, 0, a[1] & 31, r(256)], [0x4C, a[0], a[1] & 0xE0, 0]], "eeprom": [[0xC0, a[0] & 1, a[1], r(256)]], "erase": [[0xAC, 0x80, 0, 0]]}[kind]
    return dict(send=[[0xAC, 0x53, 0, 0]] + x, back=back)
def bits(m): return 32 * len(m["send"])
def rx(m): return [b for x in m["send"] for b in x]
def answers(m):
    """The bytes on miso, 4 for each instruction; the first is None, it doesn't matter."""
    out, last, back = [], None, list(m["back"])
    for x in m["send"]: out.append([last] + x[:2] + [back.pop(0) if x[0] in READS else x[2]]); last = x[3]
    return out
def lines(m, alone=False):
    out = []
    for x, y in zip(m["send"], answers(m)):
        if alone: y = [255] * 4
        up = {(0xAC, 0x53): ["Programming enable"], (0xAC, 0x80): ["Chip erase"], (0x50, 0): ["Read fuse bits: 0x%02x" % y[3]], (0x58, 8): ["Read fuse high bits: 0x%02x" % y[3]],
              (0x50, 8): ["Read extended fuse bits: 0x%02x" % y[3]], (0x30, 0): [["Vendor code: 0x%02x (Atmel)", "Part family / memory size: 0x%02x", "Part number: 0x%02x"][x[2] % 3] % y[3]]}.get(tuple(x[:2]))
        if up is None: up = ["%s (reply: %s)!" % tuple(" ".join("%02x" % b for b in z) for z in (x, y))]; up[0] = "Unknown command: " + up[0]
        if x[:3] == [0x30, 0, 2]: up.append("Device: Atmel " + PARTS[m["back"][1]][1])
        if alone and x[0] == 0xAC: up.append("Warning: Unexpected bytes in reply!")
        if alone and x[0] == 0x30: up = []                                           # the reader stops with an error at the vendor code FF
        h = ["%02X" % b for b in x]; out += h[:3] + up + h[3:]
    return out
def lines_alone(m): return lines(m, True)                                            # nobody drives miso: it floats up
def duration(m): return 34_000_000
class Partner:
    """The AVR: echoes, answers the reads. Changes miso 15 ns after the falling edge of sck."""
    def __init__(s, m): s.back, s.w, s.on = list(m["back"]), {"reset": 1, "sck": 0}, False
    def see(s, ns, w):
        was, s.w = s.w, dict(w)
        if was["reset"] and not w["reset"]: s.fell, s.on, s.got = ns, True, []; return [(15, {"miso": 0})]
        if w["reset"]: s.on = False; return [(15, {"miso": None})] if not was["reset"] else []
        if not s.on: return []
        if w["sck"] and not was["sck"]:
            if not s.got and ns - s.fell < 19_999_900: s.on = False; return [(15, {"miso": None})]
            s.got.append(w["mosi"])
        elif was["sck"] and not w["sck"] and s.got:
            n = len(s.got); byte = lambda i: int("".join(map(str, s.got[8 * i:8 * i + 8])), 2)
            if n == 16 and (byte(0), byte(1)) != (0xAC, 0x53): s.on = False; return [(15, {"miso": None})]
            if n % 8 == 0: s.out = s.back.pop(0) if n % 32 == 24 and byte(n // 32 * 4) in READS and s.back else byte(n // 8 - 1)
            if n >= 8: return [(15, {"miso": s.out >> 7 - n % 8 & 1})]
        return []
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t = 100_000; out = [(t, {"reset": 0})]; t += 20_500_000; x = rx(m)
    for i in range(8 * len(x)): out += [(t - HALF, {"mosi": x[i // 8] >> 7 - i % 8 & 1}), (t, {"sck": 1}), (t + HALF, {"sck": 0})]; t += 2 * HALF
    return out + [(t, {"mosi": 0}), (t - HALF + 9_500_000, {"reset": 1})]
