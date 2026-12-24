"""RC-6, Philips' second infrared remote control code, mode 0 (the one its televisions use): one message is one frame, one press of a key.

Documents: "Philips RC-6 Protocol" at https://slydiman.me/sce/kb/rc6.htm (units, leader, polarity, field order, quiet time), the same content as the well-known
SB-Projects page. The 8 % allowed here is what the reader takes for the leader; receivers
usually take about 10 % (general knowledge).

WIRE  ir: the demodulated signal, as a three-pin infrared receiver (TSOP type) gives it: 0 while it sees the 36 kHz light (a "mark"), 1 = dark (a "space") = rest.
  The carrier is not on the wire (a real remote switches it with this signal). Always driven by the sending side; there is no answer.
UNIT  t = 16 carrier cycles = 444.4 us.
FRAME  in this order:
    leader       mark of 6 t (2.667 ms), space of 2 t (889 us)
    start bit    always 1
    mode         3 bits, 000
    toggle bit   changes with every new press of a key; it is TWICE as long as the other bits
    address      8 bits, most significant first: the kind of device
    command      8 bits, most significant first
  then the wire goes to rest, and stays there for at least 6 t (2.667 ms, the "signal free time"). No checksum.
BITS  two-phase code, the other way round from RC-5:
    1 = mark (0) for 1 t, then space (1) for 1 t         0 = space (1) for 1 t, then mark (0) for 1 t
    toggle: the same with 2 t each: 1 = mark 2 t, space 2 t; 0 = space 2 t, mark 2 t
  So after the leader a level lasts 1, 2 or 3 t. If the last bit is a 1, its space can't be told from the rest.
  Allowed: each length within 8 % of nominal.
EXAMPLE  toggle 1, address 05, command 0C. The wire in units of t, from the first falling edge, marks (0) and spaces (1) taking turns:
  6 2 1 2 1 1 1 1 3 3 1 1 1 1 1 1 1 1 2 2 2 2 1 1 1 1 1 1 2 1 1 2 1 1 1, then rest.
A key held down repeats the frame every 107 ms or so. One frame is one message here.

m = {"toggle": 0 or 1, "address": 0..255, "command": 0..255}
TALK  the chip is the remote.  LISTEN  the chip is the set behind the infrared receiver; it only listens. The remote's clock may be 2 % off.
rx = [toggle, address, command], three bytes. Example above: 01 05 0C. Leader, start and mode bits are not handed over.
READER  sigrok's own ir_rc6 decoder, unchanged. It counts lengths in half bits rounded down to whole samples, and the judge's usual recording has only ten samples to the shortest
  level: a t just above 444.5 us would then count as nine samples and the leader as 7 t. STACK is therefore a small function that samples the same recording at 1 MHz and
  hands it to sigrok-cli. It prints every bit, starting with a 1 for the leader, and each field ("Field" is the mode); its code
  gives the four lines of the header twice whenever the toggle bit equals the first address bit; that is its way with any signal and in `lines` below."""
import subprocess, tempfile
ID, WIRES, IDLE = "ir_rc6", ["ir"], {"ir": 1}
SHOW = "ir_rc6=bit:sync:startbit:field:togglebit:address:command"
def STACK(log, end):
    """log: [(ns, {"ir": level})], end in ns. Sampled at 1 MHz, handed to sigrok-cli; returns what it prints."""
    data, pos = bytearray(), 0
    for i, (t, w) in enumerate(log):
        n = -int(-(log[i + 1][0] if i + 1 < len(log) else end) // 1000)
        if n > pos: data += bytes([w["ir"]]) * (n - pos); pos = n
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(data); f.flush()
        r = subprocess.run(["sigrok-cli", "-i", f.name, "-I", "binary:numchannels=8:samplerate=1000000", "-P", "ir_rc6:ir=0:polarity=active-low", "-A", SHOW],
                           capture_output=True, text=True, timeout=600)
    if r.returncode: raise SystemExit("sigrok-cli failed: " + r.stderr[-500:])
    return [l.split(": ", 1)[1] for l in r.stdout.splitlines() if ": " in l]
T = 16e9 / 36_000
LIMITS = [("ir", 0, .92 * T, 6.48 * T), ("ir", 1, .92 * T, 3.24 * T)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return dict(toggle=rng.randrange(2), address=rng.randrange(256), command=rng.randrange(256))
def bits(m): return 32                                    # mode, toggle, address, command
def code(m): return [1, 0, 0, 0, m["toggle"]] + [m[k] >> i & 1 for k in ("address", "command") for i in range(7, -1, -1)]
def levels(m):
    """The wire's level for each t of the frame."""
    out = [0] * 6 + [1] * 2
    for i, b in enumerate(code(m)): n = 2 if i == 4 else 1; out += [1 - b] * n + [b] * n
    return out
def runs(m):
    out = []
    for i, x in enumerate(levels(m)):
        if i and x == levels(m)[i - 1]: out[-1] += 1
        else: out.append(1)
    return out[:-1] if levels(m)[-1] else out             # a space at the end is part of the rest
def lines(m):
    b = ["%d" % x for x in code(m)]
    return ["1"] + b[:5] + (2 if m["toggle"] == m["address"] >> 7 else 1) * ["Synchronisation", "Startbit", "Field: 0", "Toggle: %d" % m["toggle"]] + b[5:] + ["Address: %02X" % m["address"], "Data: %02X" % m["command"]]
def rx(m): return [m["toggle"], m["address"], m["command"]]
def duration(m): return 3e6 + 54 * T + 8e6
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    h = levels(m) + [1]; return [(3e6 + i * T, {"ir": x}) for i, x in enumerate(h) if x != (h[i - 1] if i else 1)]
