"""LPC (Low Pin Count): one complete I/O read or I/O write cycle, 13 clocks, slowed down to LCLK = 1 MHz (the real bus runs at 33 MHz).

Document: Intel "Low Pin Count (LPC) Interface Specification", rev. 1.1, sections 4.2.1 (fields), tables 9 and 10 (I/O cycles), section 10
(https://archive.org/download/downloadcenter.intel.com/downloadmirror.intel.com_Sept20th2019.tar/downloadmirror.intel.com%2F27361%2Feng%2FLPC_25128901.pdf).
I/O cycles are what a PC's Super I/O chip and a POST code card live on. Memory, DMA and firmware cycles are not used here.

Wires:
    lclk          clock, driven by the host. It runs all the time; here it may also stand still before and after the cycle. Rests 0.
    lframe        LFRAME#, active low, driven by the host. Rests 1.
    lad0 ... lad3 four data lines used both ways, with pull-ups: 1111 when nobody drives. A field value is written lad3 lad2 lad1 lad0.
All lines are sampled on the RISING edge of lclk. Whoever drives a line changes it after a rising edge, and it is steady before the next one.
"Clock n" below is the clock whose rising edge samples the value: it is put on the lines after rising edge n-1 and taken at rising edge n.

    clock   I/O write                              I/O read
    1       START  0000, lframe = 0     host       the same
    2       type   0010, lframe = 1     host       type 0000, lframe = 1            host
    3-6     address, 4 clocks           host       the same
              A15-12 first, then A11-8, A7-4, A3-0
    7       data bits 3-0               host       TAR 1111                         host drives 1111
    8       data bits 7-4               host       TAR 1111                         nobody drives (pull-ups)
    9       TAR 1111           host drives 1111    SYNC 0000 = ready                device
    10      TAR 1111           nobody drives       data bits 3-0                    device
    11      SYNC 0000 = ready           device     data bits 7-4                    device
    12      TAR 1111         device drives 1111    TAR 1111                         device drives 1111
    13      TAR 1111           nobody drives       TAR 1111                         nobody drives (pull-ups)
lframe is 0 for exactly one clock (clock 1) and 1 in all others. The address goes high nibble first, the data low nibble first.
"nobody drives": the side that drove 1111 lets go after the rising edge that sampled it; the other side starts to drive only after the
rising edge of that second TAR clock. So the device starts driving SYNC after rising edge 10 (write) or 8 (read), and lets go after rising
edge 12. After clock 13 the lines are at rest: lframe 1, lad let go.
The device is always ready at once here: no wait states (SYNC 0101 or 0110), no error (1010).

Timing: lclk 500 ns high, 500 ns low. When the chip talks, each level may last from 11 ns (the 33 MHz bus) to 1000 ns.
A line must be steady from 7 ns before a rising edge up to that edge (setup 7 ns, hold 0 ns, as on PCI). In listening the host's lines change 50 to 100 ns after the
rising edge, the card's device (talking) answers a few ns after it.

Message: m = {"write": True/False, "addr": 0..65535, "data": 0..255}. For a read, data is what the device answers. LPC has no checksum.

Talk: the chip is the host: it drives lclk, lframe, and lad in the host's clocks. The card's partner is the device.
Listen: the chip is the device: it takes in the cycle, drives SYNC, for a read then m["data"], and the first clock of the last TAR. It answers every address.
Bytes (rx), what the device's host gets: the type (0 = read, 2 = write), address high byte, address low byte, and only for a write the data byte.
Example: write 5A to port 0080 -> 02 00 80 5A; read from port 0080 -> 00 00 80.

Reader: OWN READER. sigrok's lpc reader can't read a correct cycle, for three reasons that its source shows (decoders/lpc/pd.py):
it handles the START field only one clock after the clock on which it saw LFRAME# low, so with LFRAME# low for one clock it takes the type for START;
it does not store the clock's level after a rising edge, so each change of a line while lclk is high counts as one more clock; and it
expects the read order for writes too (TAR, SYNC, data instead of data, TAR, SYNC). The reader below follows Intel's document, and prints
one line per field: "START 0000", "I/O write", "ADDR 0080", "DATA 5A", "TAR 1111 1111", "SYNC 0000", "TAR 1111 1111"."""
ID, WIRES, IDLE = "lpc", ["lclk", "lframe", "lad0", "lad1", "lad2", "lad3"], {"lclk": 0, "lframe": 1, "lad0": None, "lad1": None, "lad2": None, "lad3": None}
def reader(log, end_ns):
    """LPC I/O and memory cycles, from Intel's specification. log = [(ns, {wire: level})]."""
    rest = ("lframe", "lad0", "lad1", "lad2", "lad3")
    out, now, moved, clocks = [], None, 0, []             # clocks: (lframe, lad) at each rising edge
    for ns, w in log:
        if now is not None and w["lclk"] and not now["lclk"]:
            if ns - moved < 7: out.append("WARNING setup under 7 ns")
            clocks.append((now["lframe"], sum(now["lad%d" % i] << i for i in range(4))))       # hold time 0: a change at the edge comes after it
        if now is None or any(w[n] != now[n] for n in rest): moved = ns
        now = w
    p = 0
    class Stop(Exception): pass
    def nib():
        """The next clock's LAD inside a cycle."""
        nonlocal p
        if p == len(clocks): raise Stop("ERROR cycle not finished")
        if not clocks[p][0]: raise Stop("ERROR LFRAME# low inside a cycle")
        p += 1; return clocks[p - 1][1]
    def tar(): a, b = nib(), nib(); out.append("TAR {:04b} {:04b}".format(a, b))
    def data(): a = nib(); out.append("DATA %02X" % (nib() << 4 | a))
    def sync():
        while True:
            v = nib(); out.append("SYNC {:04b}".format(v))
            if v == 15: raise Stop("ERROR no device answers")
            if v not in (0, 5, 6): raise Stop("ERROR bad SYNC")
            if v == 0: return
    while p < len(clocks):
        if clocks[p][0]: p += 1; continue
        while p < len(clocks) and not clocks[p][0]: start = clocks[p][1]; p += 1               # START counts on the last clock with LFRAME# low
        out.append("START {:04b}".format(start))
        try:
            if start: raise Stop("ERROR not a target cycle")
            t = nib(); name = {0: "I/O read", 2: "I/O write", 4: "Memory read", 6: "Memory write"}.get(t)
            if name is None: raise Stop("ERROR cycle type {:04b}".format(t))
            out.append(name); k = 4 if t < 4 else 8; a = 0
            for _ in range(k): a = a << 4 | nib()
            out.append("ADDR %0*X" % (k, a))
            if t & 2: data(); tar(); sync(); tar()
            else: tar(); sync(); data(); tar()
        except Stop as e: out.append(str(e))
    return out
STACK, SHOW = reader, ""
LIMITS = [("lclk", None, 11, 1000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = "clock fixed at 33 MHz, 15 ns a level; the chip needs 50 ns"
LISTENER_DRIVES = ["lad0", "lad1", "lad2", "lad3"]
def lad(v): return {"lad%d" % i: None if v is None else v >> i & 1 for i in range(4)}
def message(rng): return dict(write=rng.random() < .5, addr=rng.randrange(65536), data=rng.randrange(256))
def bits(m): return 32                                    # type 8, address 16, data 8
def lines(m):
    d, t = "DATA %02X" % m["data"], "TAR 1111 1111"
    return ["START 0000", "I/O write" if m["write"] else "I/O read", "ADDR %04X" % m["addr"]] + ([d, t, "SYNC 0000", t] if m["write"] else [t, "SYNC 0000", d, t])
def lines_alone(m): l = lines(m); return l[:l.index("SYNC 0000")] + ["SYNC 1111", "ERROR no device answers"]
def rx(m): return [2 if m["write"] else 0, m["addr"] >> 8, m["addr"] & 255] + ([m["data"]] if m["write"] else [])
def duration(m): return 50_000
class Partner:
    """The device. It counts rising edges from the one that sees lframe low, and drives its fields right after the edge before them."""
    def __init__(s, m):
        d = m["data"]; s.clk, s.n = 0, 0
        s.do = {10: 0, 11: 15, 12: None} if m["write"] else {8: 0, 9: d & 15, 10: d >> 4, 11: 15, 12: None}
    def see(s, ns, w):
        act = []
        if w["lclk"] and not s.clk:
            s.n = 1 if not w["lframe"] else s.n + 1 if s.n else 0
            if s.n in s.do: act = [(5, lad(s.do[s.n]))]
            if s.n > 13: s.n = 0
        s.clk = w["lclk"]
        return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The host. Its clock runs all the time; it lets go of lad after the first TAR clock and never drives it again."""
    a, d = m["addr"], m["data"]
    f = [0, 2 if m["write"] else 0] + [a >> s & 15 for s in (12, 8, 4, 0)] + ([d & 15, d >> 4] if m["write"] else []) + [15, None]
    out, T, first = [], 1000, 5                           # first: the rising edge after which clock 1 goes onto the lines
    for k in range(45):
        t = 2000 + k * T; out.append((t, {"lclk": 1})); i = k - first
        if i == 0: out.append((t + 50, {"lframe": 0}))
        if i == 1: out.append((t + 50, {"lframe": 1}))
        if 0 <= i < len(f): out.append((t + 100, lad(f[i])))
        out.append((t + T // 2, {"lclk": 0}))
    return out
