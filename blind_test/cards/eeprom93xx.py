"""93LC66B, a 512-byte Microwire EEPROM of 256 words of 16 bits: one message is one whole instruction, 11 to 43 clocks, CLK at 1 MHz: READ of one or two words, WRITE, ERASE, write enable, write disable, erase all, write all.

Document: Microchip 93AA66/93LC66/93C66 datasheet DS21795 (https://www.mouser.com/datasheet/2/268/21795C-64371.pdf): instructions, edges, times for 2.5 to 5.5 V.

Wires (sigrok's names; the datasheet's in brackets)
    cs   (CS) chip select, active HIGH, driven by the controller, rests 0
    sk   (CLK) clock, driven by the controller, rests 0
    si   (DI) data into the memory, driven by the controller, rests 0
    so   (DO) data out of the memory, driven by the memory only while it answers a READ, otherwise let go; a pull-up then holds it at 1
Everything goes most significant bit first.

Clock edges. The controller changes si while sk is low; the memory takes si on the RISING edge of sk. The memory also changes so on the RISING edge of sk, and the new level is there at most 250 ns later. The controller takes
so at the falling edge of sk (or later, before the next rising edge). So during one clock (rising edge to next rising edge) there is one si bit and one so bit.

One message = cs goes high, the clocks, cs goes low (with sk low):
    clock 1        si = 1, the start bit
    clocks 2-3     si = opcode
    clocks 4-11    si = address A7 ... A0, or for opcode 00 the kind of instruction in the first two bits, then six 0
    clocks 12-27   16 data bits, D15 ... D0: from the memory on so (si = 0) in a READ, from the controller on si in WRITE and write all; the other instructions end after clock 11
    clocks 28-43   only in a READ of two words: the next word follows at once
    opcode, address byte (hex):  READ 10, address    WRITE 01, address    ERASE 11, address    write enable 00, C0    write disable 00, 00    erase all 00, 80    write all 00, 40
READ in detail: the rising edge of clock 11 takes in A0, and with that same edge the memory starts to drive so, at 0: the "dummy bit". The rising edge of clock 12 brings D15 onto so, clock 13 D14, ..., clock 27 D0, clock 28 the next
word's D15 (no dummy bit in between). so is thus 1 (pull-up) at the falling edges of clocks 1-10, 0 at that of clock 11, and data at those from clock 12 on. The memory lets so go within 200 ns after cs falls, and not before.
In all other instructions so is let go (1) all the time. The memory starts programming when cs falls; that takes some ms and is not part of the message, nor is asking for the ready status afterwards.

Timing: sk high and low 500 ns each (1 MHz). Allowed when talking: high at least 250 ns (and so is there before sk falls), low at least 200 ns; the run has room for 2500 ns a clock. cs high at least 100 ns before the first rising edge
of sk, si steady from 100 ns before to 100 ns after each rising edge of sk, cs falls after the last falling edge of sk.

m = {"op": the opcode, 0..3, "addr": the address byte, 0..255, "data": [words]}: 1 or 2 words for a READ (what the memory answers), 1 for WRITE and write all, none for the others. There is no checksum.
Talk: the chip is the controller (cs, sk, si); class Partner is the memory and answers a READ.
Listen: the chip is the memory: it takes in the message and answers a READ with m["data"], the words from that address on, which its host gives it before the message starts. How many are read is the controller's choice: cs ends them.
rx, what the memory's host gets: opcode (one byte), address byte, then the words that the controller sent, high byte first.
    Examples: WRITE of BEEF to address 05 -> 01 05 BE EF. READ of address 05 -> 02 05. Write enable -> 00 C0.

READER  sigrok's microwire decoder prints for each clock after the start bit the si bit and the so bit, its eeprom93xx decoder at the end the instruction, the address and each word."""
ID, WIRES, IDLE = "eeprom93xx", ["cs", "sk", "si", "so"], {"cs": 0, "sk": 0, "si": 0, "so": None}
STACK = "microwire:cs={cs}:sk={sk}:si={si}:so={so},eeprom93xx:addresssize=8:wordsize=16"
SHOW = "microwire=start-bit:si-bit:so-bit:status-check-ready:status-check-busy:warning,eeprom93xx"
LIMITS = [("sk", 1, 250, None), ("sk", 0, 200, None), ("cs", 1, 4800, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["so"]
def message(rng):
    k = rng.choice(["read"] * 5 + ["write"] * 4 + ["erase"] * 2 + [0xC0, 0x00, 0x80, 0x40]); a = rng.randrange(256); word = lambda n: [rng.randrange(65536) for _ in range(n)]
    if k == "read": return dict(op=2, addr=a, data=word(rng.choice([1, 1, 2])))
    if k == "write": return dict(op=1, addr=a, data=word(1))
    if k == "erase": return dict(op=3, addr=a, data=[])
    return dict(op=0, addr=k, data=word(k == 0x40))
def bits(m): return 16 + 16 * len(m["data"])              # opcode 8, address 8, data
def msb(v, n): return [v >> i & 1 for i in range(n - 1, -1, -1)]
def si_bits(m): return msb(m["op"], 2) + msb(m["addr"], 8) + [0 if m["op"] == 2 else b for x in m["data"] for b in msb(x, 16)]      # from clock 2 on
def so_bits(m): return [1] * 9 + [0] + [b for x in m["data"] for b in msb(x, 16)] if m["op"] == 2 else [1] * len(si_bits(m))
def printed(m, so, words):
    out = ["Start bit"] + [x for i, o in zip(si_bits(m), so) for x in ("SI bit: %d" % i, "SO bit: %d" % o)]
    if m["op"]: out += [["", "Write word", "Read word", "Erase word"][m["op"]], "Address: 0x%04x" % m["addr"]]
    else: out.append({0xC0: "Write enable", 0x00: "Write disable", 0x80: "Erase all memory", 0x40: "Write all memory"}[m["addr"]])
    return out + ["Data: 0x%04x" % x for x in words]
def lines(m): return printed(m, so_bits(m), m["data"])
def lines_alone(m): return printed(m, [1] * 42, [0xFFFF] * len(m["data"]) if m["op"] == 2 else m["data"])      # no memory on the wires
def rx(m): return [m["op"], m["addr"]] + ([b for x in m["data"] for b in (x >> 8, x & 255)] if m["op"] != 2 else [])
def duration(m): return 20_000 + 2500 * (1 + len(si_bits(m))) + 10_000
class Partner:
    """The memory. It takes si on rising edges of sk; for a READ it drives so 200 ns after the rising edges from clock 11 on, until cs falls."""
    def __init__(s, m): s.out = [0] + [b for x in m["data"] for b in msb(x, 16)]; s.addr = msb(m["addr"], 8); s.sk = s.cs = 0; s.got = []
    def see(s, ns, w):
        act = []
        if w["cs"] and not s.cs: s.got = []
        elif not w["cs"] and s.cs: act = [(50, {"so": None})]
        elif w["cs"] and w["sk"] and not s.sk and (s.got or w["si"]):        # zeros before the start bit don't count
            s.got.append(w["si"]); n = len(s.got)
            if s.got[:3] == [1, 1, 0] and n >= 11 and s.got[3:11] == s.addr: act = [(200, {"so": s.out[n - 11] if n - 11 < len(s.out) else 1})]
        s.cs, s.sk = w["cs"], w["sk"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. so belongs to the memory and is never driven here."""
    H, t = 500, 10_000
    out = [(t - 1000, {"cs": 1})]
    for b in [1] + si_bits(m): out += [(t - 350, {"si": b}), (t, {"sk": 1}), (t + H, {"sk": 0})]; t += 2 * H
    return out + [(t - 350, {"si": 0}), (t - 200, {"cs": 0})]
