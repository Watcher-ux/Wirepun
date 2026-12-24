"""Microwire: one READ or WRITE of a 16-bit word in a small Microwire memory, 25 clocks, SK at 250 kHz.

Documents: National Semiconductor AN-452 "MICROWIRE Serial Interface" (https://bitsavers.mirrorservice.org/components/national/_appNotes/AN-0452.pdf)
and the NM93C46A datasheet (https://www.mikrocontroller.net/attachment/9852/NM93C46A.pdf), the usual Microwire device, 64 words of 16 bits.

Wires (names as seen from the device):
    cs   chip select, active HIGH, driven by the controller, rests 0
    sk   clock, driven by the controller, rests 0
    si   data into the device, driven by the controller, rests 0
    so   data out of the device, driven by the device only while it answers a READ, otherwise let go; a pull-up then holds it at 1
Everything goes most significant bit first.

Clock edges. The controller changes si while sk is low; the device takes si on the RISING edge of sk. The device also changes so on
the RISING edge of sk, and the new level is there at most 500 ns later. The controller takes so at the falling edge of sk (or later,
before the next rising edge). So during one clock (rising edge to next rising edge) there is one si bit and one so bit.

One message = cs goes high, 25 clocks, cs goes low (with sk low):
    clock 1        si = 1, the start bit
    clocks 2-3     si = opcode: 10 = READ, 01 = WRITE
    clocks 4-9     si = address A5 ... A0
    clocks 10-25   READ:  si = 0, the device sends D15 ... D0 on so
                   WRITE: si = D15 ... D0, so stays let go
READ in detail: the rising edge of clock 9 takes in A0, and with that same edge the device starts to drive so, at 0: the "dummy bit".
The rising edge of clock 10 brings D15 onto so, clock 11 D14, ..., clock 25 D0. so is thus 1 (pull-up) at the falling edges of clocks
1-8, 0 at that of clock 9, and D15 ... D0 at those of clocks 10-25. The device lets so go within 100 ns after cs falls, and not before.
In a WRITE so is let go (1) all the time. The device starts programming when cs falls; that takes up to 10 ms and is not part of the
message, nor is asking for the ready status or the EWEN command that must have come at some time before.

Timing: sk high and low 2000 ns each (250 kHz). Allowed when talking: high and low at least 500 ns each (1 MHz at most, and so is there
before sk falls); no longest time. cs high at least 50 ns before the first rising edge of sk, si steady from 200 ns before
to 20 ns after each rising edge of sk, cs falls after the last falling edge of sk.

Message: m = {"write": True/False, "addr": 0..63, "data": 0..65535}. For a READ, data is what the device answers.
There is no checksum in this protocol.

Talk: the chip is the controller (cs, sk, si); the card's partner is the device and answers a READ.
Listen: the chip is the device: it takes in the message and, for a READ, answers with m["data"] on so. It answers any address with that word.
Bytes (rx), what the device's host gets: first the opcode and the address as one byte: opcode << 6 | addr; then, only for a WRITE, the
data, high byte first. Example: WRITE of BEEF to address 05 -> 45 BE EF. READ of address 05 -> 85.

sigrok prints for each clock after the start bit the si bit and the so bit."""
ID, WIRES, IDLE = "microwire", ["cs", "sk", "si", "so"], {"cs": 0, "sk": 0, "si": 0, "so": None}
STACK, SHOW = "microwire:cs={cs}:sk={sk}:si={si}:so={so}", "microwire=start-bit:si-bit:so-bit:status-check-ready:status-check-busy:warning"
LIMITS = [("sk", 1, 500, None), ("sk", 0, 500, None), ("cs", 1, 25_000, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["so"]
def message(rng): return dict(write=rng.random() < .5, addr=rng.randrange(64), data=rng.randrange(65536))
def bits(m): return 32                                    # opcode 8, address 8, data 16
def si_bits(m):
    v = (1 if m["write"] else 2) << 22 | m["addr"] << 16 | (m["data"] if m["write"] else 0)
    return [v >> i & 1 for i in range(23, -1, -1)]        # clocks 2 to 25
def so_bits(m):
    return [1] * 24 if m["write"] else [1] * 7 + [0] + [m["data"] >> i & 1 for i in range(15, -1, -1)]
def lines(m): return ["Start bit"] + [x for i, o in zip(si_bits(m), so_bits(m)) for x in ("SI bit: %d" % i, "SO bit: %d" % o)]
def lines_alone(m): return ["Start bit"] + [x for i in si_bits(m) for x in ("SI bit: %d" % i, "SO bit: 1")]      # no device on the wires
def rx(m): return [(1 if m["write"] else 2) << 6 | m["addr"]] + ([m["data"] >> 8, m["data"] & 255] if m["write"] else [])
def duration(m): return 10_000 + 25 * 4000 + 40_000
class Partner:
    """The device. It takes si on rising edges of sk; for a READ it drives so 300 ns after the rising edges of clocks 9 to 25."""
    def __init__(s, m): s.data = m["data"]; s.sk = s.cs = 0; s.got = []
    def see(s, ns, w):
        act = []
        if w["cs"] and not s.cs: s.got = []
        elif not w["cs"] and s.cs: act = [(50, {"so": None})]
        elif w["cs"] and w["sk"] and not s.sk and (s.got or w["si"]):        # zeros before the start bit don't count
            s.got.append(w["si"]); n = len(s.got)
            if s.got[:3] == [1, 1, 0] and n >= 9:
                q = [0] + [s.data >> i & 1 for i in range(15, -1, -1)]
                if n - 9 < len(q): act = [(300, {"so": q[n - 9]})]
        s.cs, s.sk = w["cs"], w["sk"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The controller. so belongs to the device and is never driven here."""
    H, t = 2000, 10_000
    out = [(t - 3000, {"cs": 1})]
    for b in [1] + si_bits(m):
        out += [(t - 1500, {"si": b}), (t, {"sk": 1}), (t + H, {"sk": 0})]; t += 2 * H
    return out + [(t - 1500, {"si": 0}), (t - 500, {"cs": 0})]
