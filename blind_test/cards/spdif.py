"""S/PDIF (IEC 60958), digital audio on one wire. One message is a run of 2 to 4 stereo frames out of the stream, at a sample rate of 48 kHz.

Documents: Cirrus Logic AN22 "Overview of Digital Audio Interface Data Structures" (sunsite2.icm.edu.pl/Linux/alsa/manuals/cirrus/an22.pdf), which describes AES3 and
IEC 60958 / S/PDIF; checked against sigrok's recording of a 48 kHz transmitter (sigrok-dumps, spdif/2ch-16bit-48khz). The timing tolerance is general knowledge.

WIRE  data: always driven by the transmitter, logic levels (a real cable carries 0.5 V, or light). Rests at 0 here, before and after the run.
  A real stream never pauses; the run is started from rest and stopped again so that a message has an end.
TIME  UI = 1 / (48000 * 128) = 162.76 ns. A slot (one bit) is 2 UI = 325.5 ns. Every level lasts 1, 2 or 3 UI; allowed 0.2 UI early or late (130 to 521 ns).
CODE  biphase mark: the wire changes at the beginning of every slot. For a 1 it changes once more in the middle of the slot, for a 0 it does not.
SUBFRAME  32 slots = 64 UI, one sample of one channel:
  slots 0-3    preamble. It breaks the code's rule; in UI, first to last:   B = 1 1 1 0 1 0 0 0    M = 1 1 1 0 0 0 1 0    W = 1 1 1 0 0 1 0 0
  slots 4-27   the sample, 24 bits, LEAST significant bit first. Shorter samples sit at the top, zeros below (slots 4-7 are also called "aux").
  slot 28      V, validity: 0 = good sample      slot 29   U, user data bit      slot 30   C, channel status bit
  slot 31      P, parity: makes the number of ones in slots 4-31 even. P = XOR of the 24 sample bits, V, U and C.
  Because of the even parity the wire is always at 0 just before a preamble, so preambles always start with a rise, as written above.
FRAME  two subframes: left, then right. The left one starts with M, or with B in the frame that starts a block (every 192nd); the right one always with W.
END  after the last subframe the wire rises once more, as for a next preamble: that edge ends the last slot. It falls again 1 to 3 UI later and rests at 0.

m = {"block": number of the frame (0 = first) that starts a block, or -1 if none in this run does,
     "subs": [(sample, V, U, C), ...]}  4, 6 or 8 subframes: left, right, left, ...; sample is a 24-bit number
EXAMPLE of a subframe: sample 0x123400, V U C = 0 0 1: slots 4-27 are 0000 0000 0010 1100 0100 1000, then 0 0 1, P = 0 (six ones).
TALK  the chip is the transmitter.  LISTEN  the chip is the receiver; it only listens. The wire rests at 0 for 10 us, then the run comes.
rx = four bytes for each subframe, in order: the 32 slots as one number, slot i = bit i, lowest byte first, with a code in place of the preamble:
  1 = B, 2 = M, 3 = W in bits 0-3. So number = code | sample << 4 | V << 28 | U << 29 | C << 30 | P << 31. The subframe above as a W: 03 40 23 41.
bits() counts these 32 bits for each subframe.
THE READER  is sigrok's own spdif decoder, unchanged. It learns the bit length from the first three different pulses it sees, counted from the
  beginning of the recording, so a rest there spoils it, and it can't read the subframe it learns from. Therefore STACK cuts the rest before the first edge off and puts
  three pulses of 3, 1 and 2 UI in its place, as if a stream had been running. From the first edge on it is the recording as it is.
It prints the preamble, all 28 bits, the 24 sample bits read backwards (twice, once under the name Aux), the audio sample, V ("V" good, "E" bad), U (as "S"), C and P. It does not check the parity
but prints it, so a wrong one shows. Its own estimate of the bit rate, in odd units, is left out; the speed is held by LIMITS."""
import subprocess, tempfile
ID, WIRES, IDLE = "spdif", ["data"], {"data": 0}
UI = 1e9 / (48000 * 128)
SHOW = "spdif=preamble:bits:aux:samples:validity:subcode:chan_stat:parity"
def STACK(log, end):
    """log: [(ns, {"data": level})], end in ns. Sampled at 100 MHz with the run-in in front; returns what sigrok-cli's spdif decoder prints."""
    edges = [(t, w["data"]) for i, (t, w) in enumerate(log) if i and w["data"] != log[i - 1][1]["data"]]
    if not edges: return []
    x = edges[0][1]; u = round(UI / 10); n = lambda t: round((t - edges[0][0]) / 10)
    data = bytearray([x] + [1 - x] * 3 * u + [x] * u + [1 - x] * 2 * u)
    for i, (t, v) in enumerate(edges): data += bytes([v]) * (n(edges[i + 1][0] if i + 1 < len(edges) else max(end, t + 1000)) - n(t))
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(data); f.flush()
        r = subprocess.run(["sigrok-cli", "-i", f.name, "-I", "binary:numchannels=8:samplerate=100000000", "-P", "spdif:data=0", "-A", SHOW], capture_output=True, text=True, timeout=600)
    if r.returncode: raise SystemExit("sigrok-cli failed: " + r.stderr[-500:])
    return [l.split(": ", 1)[1] for l in r.stdout.splitlines() if ": " in l]
LIMITS = [("data", None, UI * .8, UI * 3.2)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    n, low = rng.randint(2, 4), rng.choice([8, 8, 4, 0])                                 # 16, 20 or 24 bits a sample
    return dict(block=rng.choice([-1, rng.randrange(n)]), subs=[(rng.randrange(1 << 24 - low) << low, int(rng.random() < .1), rng.randrange(2), rng.randrange(2)) for _ in range(2 * n)])
def bits(m): return 32 * len(m["subs"])
def slots(s): d = [s[0] >> i & 1 for i in range(24)] + list(s[1:]); return d + [sum(d) & 1]           # slots 4-31
def kind(m, i): return "W" if i & 1 else "B" if i // 2 == m["block"] else "M"            # of subframe i
def lines(m):
    out = []
    for i, s in enumerate(m["subs"]):
        d = slots(s); t = "".join(map(str, d))
        out += ["Preamble " + kind(m, i)] + list(t) + ["Aux 0x%x" % int(t[:24], 2), "Sample 0x%x" % int(t[:24], 2), "Audio 0x%x" % s[0], "E" if s[1] else "V", "S: %d" % s[2], "C: %d" % s[3], "P: %d" % d[27]]
    return out
def rx(m): return [b for i, s in enumerate(m["subs"]) for b in (" BMW".index(kind(m, i)) | sum(x << 4 + j for j, x in enumerate(slots(s)))).to_bytes(4, "little")]
def duration(m): return 10_000 + 64 * UI * len(m["subs"]) + 30_000
# ---- the reference signal: not shown to the program writer ----
PRE = {"B": "11101000", "M": "11100010", "W": "11100100"}
def reference(m):
    ui = []
    for i, s in enumerate(m["subs"]):
        ui += [int(x) for x in PRE[kind(m, i)]]
        for b in slots(s): a = 1 - ui[-1]; ui += [a, a ^ b]
    ui += [1, 1, 1, 0]
    return [(10_000 + i * UI, {"data": x}) for i, x in enumerate(ui) if x != (ui[i - 1] if i else 0)]
