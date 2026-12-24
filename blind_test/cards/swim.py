"""SWIM: the one-wire debug bus of STM8 microcontrollers. One message is one whole command, "write on the fly" or "read on the fly",
with 1 to 4 data bytes, in the low-speed bit format (the one every session starts in), at the usual SWIM clock of 8 MHz.

Document: STMicroelectronics UM0470, "STM8 SWIM communication protocol and debug module" (CD00173911; read at
cdn.shopify.com/s/files/1/2386/9605/files/en.CD00173911.pdf), sections 3.3 bit format, 3.4 protocol, 3.5 commands, table 3 timing.
Not part of the message: the entry sequence that switches SWIM on, the system reset command, high speed.

WIRE  swim: open drain with a pull-up. Both sides only ever pull it low or let go. Rest = let go = high.
TALK  the chip is the host (the debugger); the target (an STM8) answers it.  LISTEN  the chip is the target; the host talks to it.

BITS  One SWIM clock = 125 ns. Each bit is 22 clocks = 2.75 us from its falling edge to its end, and is made by one side alone:
  1 = 2 clocks low (250 ns), then 20 clocks high       0 = 20 clocks low (2500 ns), then 2 clocks high (250 ns)
  Allowed lows (table 3, scaled to 8 MHz): 187 to 312 ns for a 1, 2000 to 3000 ns for a 0. Bits may be spaced further apart (the
  high may be longer), but the next falling edge comes at least 2.6 us after the last one. A receiver takes 8 clocks of low or less as 1, 9 or
  more as 0.

FRAMES  Every frame is: header bit, value bits (most significant first), parity bit, then one answer bit from the OTHER side.
  Header: 0 when the host sends, 1 when the target sends.  Parity: XOR of the value bits (the header does not count).
  Command frame: 0, 3 value bits, parity, answer = 6 bits.   Byte frame: header, 8 value bits, parity, answer = 11 bits.
  Answer: a 1 = acknowledge; a 0 = not acknowledged (wrong parity or not ready). In this test nobody has a reason to send a 0.
  The answer bit has the same form as any bit. It starts when the parity bit is over, that is 22 clocks after the parity bit's falling edge
  or a little later. The next frame starts when the answer bit is over (22 clocks after its falling edge) or later.
EXAMPLE  the byte 0x5A from the host: 0, 0 1 0 1 1 0 1 0, parity 0, then the target's 1. The command 010 (write): 0, 0 1 0, parity 1, then the target's 1.

WRITE (WOTF)  host sends: command 010; byte N (number of data bytes); 3 address bytes, highest first; N data bytes. The target
  acknowledges every one of these frames.
READ (ROTF)   host sends: command 001; byte N; 3 address bytes, highest first. The target acknowledges each. Then the target sends
  the N data bytes as byte frames with header 1, and the host acknowledges each one.

WHO WAITS HOW LONG
  Talking (class Partner below is the target): its answer bit starts 23 clocks after the parity bit's falling edge. In a read its
  first data frame starts 30 clocks after the falling edge of its last answer bit, and each further one 30 clocks after the falling edge of the host's
  answer bit. It waits for the host's answer as long as it takes. It does not answer a frame whose bits break the limits above
  or that starts too early, and answers a wrong parity with a 0.
  Listening: the host is played from a fixed schedule. The chip's answer bit must start within 3 us after the end of the
  parity bit (so 2.75 to 5.75 us after that bit's falling edge); the host's next frame starts 8 us after the end of its parity bit. In a read the
  chip must start its first data frame within 10 us after the end of its own last answer bit, and each further one within 10 us after the end
  of the host's answer bit. The host's answer to a data frame comes late, up to about 20 us after the frame.
  (tools/practice.py plays back a recording of both sides on the one wire. There the chip's own answers lie on top of the recorded
  ones and only match if they come at the Partner's times. The judge plays the host's side alone.)

m = {"write": True or False, "addr": 24-bit address, "data": [1 to 4 bytes]}. In a read, data is what the target sends: when talking
  the Partner has it, when listening the chip gets it from its own host.
rx = the bytes that came from the other side's commands: command code (2 = write, 1 = read), N, address high, middle, low, and for a
  write the data bytes. For a read only the first five.
THE READER  is sigrok's own SWIM decoder, unchanged. It can't be started the usual way: its start() asks for the sample rate, and sigrok-cli
  gives a decoder the rate of a raw recording only after start(), so it stops with "no attribute 'samplerate'" on any signal. STACK is
  therefore a small function that saves the same recording as a sigrok session file, which carries its rate, and runs the decoder on that.
The reader prints every bit, frame by frame (see lines). It does not check the parity itself, but the parity bit's value is in its list.
"""
import subprocess, tempfile
ID, WIRES, IDLE = "swim", ["swim"], {"swim": None}
def STACK(log, end):
    """log: [(ns, {"swim": level})], end in ns. Sampled at 40 MHz, handed to sigrok-cli's swim decoder; returns what it prints."""
    data, pos = bytearray(), 0
    for i, (t, w) in enumerate(log):
        n = -int(-(log[i + 1][0] if i + 1 < len(log) else end) // 25)
        if n > pos: data += bytes([w["swim"]]) * (n - pos); pos = n
    with tempfile.TemporaryDirectory() as d:
        open(d + "/x.bin", "wb").write(data)
        subprocess.run(["sigrok-cli", "-i", d + "/x.bin", "-I", "binary:numchannels=8:samplerate=40000000", "-o", d + "/x.sr", "-O", "srzip"], check=True, capture_output=True, timeout=600)
        r = subprocess.run(["sigrok-cli", "-i", d + "/x.sr", "-P", "swim:swim=0", "-A", SHOW], capture_output=True, text=True, timeout=600)
    if r.returncode or "rror" in r.stderr: raise SystemExit("sigrok-cli failed: " + r.stderr[-500:])
    return [l.split(": ", 1)[1] for l in r.stdout.splitlines() if ": " in l]
SHOW = "swim=bit:enterseq:start-host:start-target:parity:ack:nack:byte-write:byte-read:cmd-unknown:cmd:bytes:address:data-write:data-read"
LIMITS = [("swim", 0, 187, 3000), ("swim", 1, 187, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
OPEN_DRAIN = ["swim"]
CK, BIT = 125, 22 * 125
def message(rng): return dict(write=rng.random() < .5, addr=rng.randrange(1 << 24), data=[rng.randrange(256) for _ in range(rng.randint(1, 4))])
def host_bytes(m):
    a = m["addr"]; return [len(m["data"]), a >> 16, a >> 8 & 255, a & 255] + (m["data"] if m["write"] else [])
def bits(m):
    frames = 5 + len(m["data"]); return 8 * (1 + 4 + len(m["data"]) + (frames + 7) // 8)       # command, N, address, data, parity bits
def frame(head, value, n):
    """The bits one side sends for a frame: header, value, parity. The answer bit is not in it."""
    v = [value >> i & 1 for i in range(n - 1, -1, -1)]; return [head] + v + [sum(v) & 1]
def lines(m):
    out = []
    def show(head, value, n, *after):
        f = frame(head, value, n); out.extend([str(head), "start"] + [str(b) for b in f[1:]] + ["parity", "0x%02x" % value, "1", "ack"] + list(after))
    show(0, 2 if m["write"] else 1, 3, "write on-the-fly" if m["write"] else "read on-the-fly")
    h = host_bytes(m)
    show(0, h[0], 8, "byte count 0x%02x" % h[0]); show(0, h[1], 8); show(0, h[2], 8); show(0, h[3], 8, "address 0x%06x" % m["addr"])
    for b in m["data"]: show(0 if m["write"] else 1, b, 8, "0x%02x" % b)
    return out
def rx(m): return [2 if m["write"] else 1] + host_bytes(m)
def duration(m): return 90_000 + 48_000 * (5 + len(m["data"]))
class Partner:
    """The target. It reads the host's bits, acknowledges each frame, and in a read sends the data."""
    def __init__(s, m):
        s.data, s.level, s.fall, s.got, s.quiet = list(m["data"]), 1, -1e9, [], -1       # quiet: until then the edges are its own
        s.frames, s.cmd, s.n, s.sent, s.dead, s.reading = 0, None, 0, 0, False, False
    def send(s, now, start, bits_):
        """Pulls for these bits, the first one falling at time start."""
        out = []
        for i, b in enumerate(bits_): out += [(start + i * BIT - now, {"swim": 0}), (start + i * BIT + (2 if b else 20) * CK - now, {"swim": None})]
        s.fall = start + (len(bits_) - 1) * BIT; s.quiet = now + out[-1][0] + 60; return out
    def see(s, ns, w):
        x, was = w["swim"], s.level; s.level = x
        if x == was or ns < s.quiet or s.dead: return []
        if not x:                                                       # a host's bit begins
            if ns - s.fall < 2600: s.dead = True
            s.fall = ns; return []
        low = ns - s.fall; b = 1 if 187 <= low <= 312 else 0 if 2000 <= low <= 3000 else None
        if b is None: s.dead = True; return []
        if s.reading:                                                   # the host's answer to a data frame
            if b: s.sent += 1                                           # a 0 asks for the same byte again
            if s.sent == s.n: s.reading = False; return []
            return s.send(ns, s.fall + 30 * CK, frame(1, s.data[s.sent % len(s.data)], 8))
        s.got.append(b)
        if s.got[0]: s.dead = True; return []                           # a host's header is 0
        if len(s.got) < (5 if s.cmd is None else 10): return []
        v, s.got = s.got[1:], []; ok = not sum(v) & 1; value = int("".join(map(str, v[:-1])), 2)
        out = s.send(ns, s.fall + 23 * CK, [int(ok)])
        if not ok: return out
        if s.cmd is None: s.cmd, s.frames = value, 0; return out
        s.frames += 1
        if s.frames == 1: s.n = value
        if s.cmd == 2 and s.frames == 4 + s.n: s.cmd = None
        if s.cmd == 1 and s.frames == 4: s.cmd, s.reading = None, True; out += s.send(ns, s.fall + 30 * CK, frame(1, s.data[0], 8))
        return out
# ---- the reference signal: not shown to the program writer ----
def schedule(m):
    """The host's bits as (falling edge in ns, bit)."""
    t, out = 20_000, []
    for v, n in [(2 if m["write"] else 1, 3)] + [(b, 8) for b in host_bytes(m)]:
        for b in frame(0, v, n): out.append((t, b)); t += BIT
        t += 8_000
    if not m["write"]:
        t += -8_000 + 46_000                                            # from the end of the last address byte's parity bit
        for _ in m["data"]: out.append((t, 1)); t += 44_000
    return out
def reference(m): return [e for t, b in schedule(m) for e in ((t, {"swim": 0}), (t + (2 if b else 20) * CK, {"swim": None}))]
def lines_alone(m):
    """The reader when the target's bits are missing: it takes the host's next bit as the answer and loses its place. This follows its rules."""
    out, got, state, n, addr = [], [], "CMD", 0, []
    for _, b in schedule(m):
        out.append(str(b)); size = 3 if state == "CMD" else 8
        if len(got) == size + 2:                                        # the answer bit
            out.append("ack" if b else "nack"); v = int("".join(map(str, got[1:-1])), 2); d = got[0]; got = []
            if not b: continue
            if state == "CMD":
                out.append({0: "system reset", 1: "read on-the-fly", 2: "write on-the-fly"}.get(v, "unknown")); state = "N" if v in (1, 2) else "CMD"
            elif state == "N": n, addr, state = v, [], "A"; out.append("byte count 0x%02x" % v)
            elif state == "A":
                addr.append(v)
                if len(addr) == 3: state = "D"; out.append("address 0x" + bytes(addr).hex())
            else:
                out.append("0x%02x" % v)
                if n: n -= 1; state = "D" if n else "CMD"
            continue
        got.append(b)
        if len(got) == 1: out.append("start")
        if len(got) == size + 2: out += ["parity", "0x%02x" % int("".join(map(str, got[1:-1])), 2)]
    return out
