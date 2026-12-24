"""NEC infrared remote control: one message is one key press: the whole code (address, command) and 1 to 3 repeat codes while the key is held.

Documents: SB-Projects, NEC protocol (https://www.sbprojects.net/knowledge/ir/nec.php), which describes the format of NEC's uPD6121 family.
From general knowledge: 108 ms between starts (that page says 110 ms), burst and spacing written as 562.5 us units (that page rounds to 560),
and what a receiver module does to the length of a burst.

Wire `ir`, active LOW, rests 1. It is a different point of the same link in the two directions, as in real life:
  TALK    the chip is the remote. ir drives the infrared LED (LED between supply and pin): 0 = LED on. A "burst" is a 38 kHz carrier.
  LISTEN  the chip is the TV. ir is the output of an ordinary receiver module (TSOP type), which has taken the carrier out:
          0 for as long as a burst lasts, 1 in between, no carrier.
Carrier (talk only): 38 kHz, so a 26.3 us cycle, on for a third of it: 8.8 us low, 17.5 us high. Allowed: low 6 to 13.5 us (a duty of 1/4 to
1/2), high at least 12.5 us, frequency 36 to 40 kHz. A burst starts with a low, and holds round(length / 26.3 us) cycles: 342 for 9 ms, 21 for 562.5 us.

CODE  (all times are nominal, from the start of a burst)
  leader       9 ms burst, 4.5 ms pause                          = 13.5 ms
  32 bits      each a 562.5 us burst, then a pause: bit 0 lasts 1.125 ms in all (pause 562.5 us), bit 1 lasts 2.25 ms (pause 1687.5 us)
               order: address, address inverted, command, command inverted; each byte LEAST significant bit first
  end          one more 562.5 us burst, then pause
REPEAT CODE  9 ms burst, 2.25 ms pause, 562.5 us burst, then pause. It says only: the key is still down.
The first repeat code starts 108 ms after the start of the leader, further ones each 108 ms after the one before.
Allowed: 13.5, 1.125, 2.25 and 11.25 ms (burst start to burst start) within 4 % (the reader takes 5 %); 562.5 us bursts 500 to 640 us;
9 ms bursts 8.6 to 9.4 ms; the 108 ms between 103 and 113. LIMITS sees only the carrier's
pulses; the reader checks the burst lengths and the spacing (see the end).
Check: each byte is followed by its inverse (all bits flipped). Example: address 04, command 08 -> bytes 04 FB 08 F7, on the wire
0010 0000 1101 1111 0001 0000 1110 1111.

Message: m = {"addr": 0..255, "cmd": 0..255, "repeats": 1..3}.
Listening: the receiver module may make every burst a little shorter or longer than it was: lows of 510 to 660 us for the short bursts, 8.95 to 9.1 ms for
the long ones, the same amount within one message; the time from burst start to burst start stays right. The remote's clock is up to 2 % off (a
ceramic resonator, with some room). After the last burst the line is quiet for 40 ms or more.
Bytes (rx): address, command, number of repeat codes. Example: the key above held for two repeats -> 04 08 02. The inverted bytes are only a check.

tools/practice.py plays the chip's own talk signal back to it. That one has the carrier in it, so its listen half means nothing here;
receiver_module() below turns such a recording into what the module would put out, for a try-out of your own.

THE READER is sigrok's own ir_nec decoder, unchanged, with its carrier option on for both kinds of signal. The judge would sample a signal without
carrier only every 50 us or so (a tenth of its shortest level), too coarse for this decoder, which wants 1.125 ms to 5 %. STACK is therefore a small
function that samples the same recording at 1 MHz and hands it to sigrok-cli. As sigrok looks only at the time from burst start to burst start,
the function also adds a line for each burst whose own length is not 490 to 670 us or 8.6 to 9.4 ms, and for each leader or repeat code that
doesn't start 103 to 113 ms after the one before; a correct signal gets none of these lines.
sigrok prints the stop burst only once the repeat code begins."""
import subprocess, tempfile
ID, WIRES, IDLE = "ir_nec", ["ir"], {"ir": 1}
SHOW = "ir_nec=bit:agc-pulse:longpause:shortpause:stop-bit:leader-code:addr:addr-inv:cmd:cmd-inv:repeat-code:warnings"
def STACK(log, end):
    """log: [(ns, {"ir": level})], end in ns -> the lines sigrok prints, plus the card's lines about wrong bursts."""
    data, pos = bytearray(), 0
    for i, (t, w) in enumerate(log):
        n = -int(-(log[i + 1][0] if i + 1 < len(log) else end) // 1000)
        if n > pos: data += bytes([w["ir"]]) * (n - pos); pos = n
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(data); f.flush()
        r = subprocess.run(["sigrok-cli", "-i", f.name, "-I", "binary:numchannels=8:samplerate=1000000", "-P", "ir_nec:ir=0:polarity=active-low:cd_freq=38000",
                            "-A", SHOW], capture_output=True, text=True, timeout=600)
    if r.returncode: raise SystemExit("sigrok-cli failed: " + r.stderr[-500:])
    out = [l.split(": ", 1)[1] for l in r.stdout.splitlines() if ": " in l]; last = None
    e = [(t, x["ir"]) for t, x in receiver_module([(t, w["ir"]) for t, w in log])]
    for (a, _), (b, _) in zip(e[::2], e[1::2]):
        us = (b - a) / 1000
        if not (490 <= us <= 670 or 8600 <= us <= 9400): out.append("burst of %.0f us" % us)
        if us > 2000:
            if last is not None and not 103e6 <= a - last <= 113e6: out.append("codes %.1f ms apart" % ((a - last) / 1e6))
            last = a
    return out
LIMITS = [("ir", 0, 6000, 13_500), ("ir", 1, 12_500, None)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
def message(rng): return dict(addr=rng.randrange(256), cmd=rng.randrange(256), repeats=rng.randrange(1, 4))
def code(m): return [m["addr"], m["addr"] ^ 255, m["cmd"], m["cmd"] ^ 255]
def bits(m): return 40                                    # four bytes of code, one for the number of repeats
def lines(m):
    out = ["AGC pulse", "Long pause", "Leader code"]
    for n, b in zip(("Address", "Address#", "Command", "Command#"), code(m)):
        out += ["%d" % (b >> i & 1) for i in range(8)] + ["%s: 0x%02X" % (n, b)]
    return out + ["Stop bit"] + ["AGC pulse", "Short pause", "Stop bit", "Repeat code"] * m["repeats"]
def rx(m): return [m["addr"], m["cmd"], m["repeats"]]
def duration(m): return 5_000_000 + m["repeats"] * 108_000_000 + 12_000_000 + 40_000_000
def receiver_module(log):
    """log = [(ns, level)] of a wire with the carrier -> [(ns, {"ir": level})] as a receiver module puts it out."""
    out, low, end = [], False, 0
    for t, x in log:
        if low and x == 0 and t - end > 40_000: out.append((end, {"ir": 1})); low = False
        if x == 0 and not low: out.append((t, {"ir": 0})); low = True
        if x == 1: end = t
    return out + ([(end, {"ir": 1})] if low else [])
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    """The receiver module's output."""
    U, t, out = 562_500, 5_000_000, []; d = ((m["addr"] * 7 + m["cmd"]) % 16) * 10_000 - 52_500     # the module's own stretch
    def burst(at, ns): out.extend([(at, {"ir": 0}), (at + ns + d, {"ir": 1})])
    burst(t, 16 * U); p = t + 24 * U
    for b in code(m):
        for i in range(8): burst(p, U); p += (4 if b >> i & 1 else 2) * U
    burst(p, U)
    for r in range(m["repeats"]):
        p = t + (r + 1) * 108_000_000; burst(p, 16 * U); burst(p + 20 * U, U)
    return out
