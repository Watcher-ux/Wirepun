"""Hands a recording to sigrok-cli and returns what it reads. sigrok is an outside program and knows nothing about the chip."""
import json, subprocess, tempfile
CLI = "sigrok-cli"


def samples(log, wires, end, k):
    """The wires' levels, one byte pair per k clocks; wires[i] becomes sigrok channel i."""
    out, pos = bytearray(), 0
    def word(w):
        v = 0
        for i, x in enumerate(wires): v |= (w >> x & 1) << i
        return v.to_bytes(2, "little")
    for i, (t, w) in enumerate(log):
        nxt = log[i + 1][0] if i + 1 < len(log) else end
        n = (nxt + k - 1) // k                      # sample j is taken at clock j*k
        if n > pos: out += word(w) * (n - pos); pos = n
    return bytes(out)


def pulses(log, wire, end):
    """(level, start clock, length) of every finished level on one wire; the first and last are left out."""
    runs = []
    for t, w in log:
        x = w >> wire & 1
        if not runs or runs[-1][0] != x: runs.append((x, t))
    return [(runs[i][0], runs[i][1], runs[i + 1][1] - runs[i][1]) for i in range(1, len(runs) - 1)]


def read(log, wires, names, end, hz, stack, show, limit=30_000_000):
    """stack: sigrok's -P text, with channel names as {name}. Returns the annotation lines, without the decoder prefix."""
    if callable(stack):                             # an own reader: gets [(ns, {wire name: level})] and the end in ns
        t = 1e9 / hz; return stack([(c * t, {n: w >> x & 1 for n, x in zip(names, wires)}) for c, w in log], end * t)
    if stack.startswith("rtl_433 "): return read_radio(log, wires[0], end, hz, stack[8:], show)
    short = min([p[2] for w in wires for p in pulses(log, w, end)] or [1])
    k = max(1, short // 10, -(-end // limit))
    if k > 1 and short // k < 4: raise SystemExit("recording too long for its shortest pulse: use a slower chip clock")
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(samples(log, wires, end, k)); f.flush()
        cmd = [CLI, "-i", f.name, "-I", "binary:numchannels=16:samplerate=%d" % round(hz / k),
               "-P", stack.format(**{n: i for i, n in enumerate(names)}), "-A", show]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode: raise SystemExit("sigrok-cli failed: " + r.stderr[-500:])
    return [l.split(": ", 1)[1] for l in r.stdout.splitlines() if ": " in l]


def read_radio(log, wire, end, hz, args, keys):
    """The same for rtl_433: args is "ook ..." or "fsk ..." plus rtl_433's own options. The wire is what would key the
    transmitter: 1 = carrier on, or the upper of two frequencies. Returns the values of the given JSON keys, a line a message.
    ook goes in as pulse lengths. For fsk this makes the radio samples themselves, because rtl_433 takes no fsk pulse lists."""
    kind, *opt = args.split(); us = 1e6 / hz
    if kind == "ook":
        z = end + round(hz * .1)                    # a clean stop: 100 ms of nothing, then one last blip that is not used
        runs = pulses(log + [(end, 0), (z, 1 << wire), (z + 9, 0), (z + 99, 1 << wire)], wire, z + 199)
        while runs and not runs[0][0]: runs.pop(0)
        pairs = [(round(runs[i][2] * us), round(runs[i + 1][2] * us)) for i in range(0, len(runs) - 3, 2)]
        data = (";pulse data\n;version 1\n;timescale 1us\n;ook %d pulses\n" % len(pairs) + "".join("%d %d\n" % p for p in pairs) + ";end\n").encode(); ext = ".ook"
    else:
        import numpy as np
        fs, dev = 1_000_000, 40_000; edges = pulses(log + [(end, 0)], wire, end)
        first, last = edges[0][1] - hz / 2000 if edges else 0, edges[-1][1] + edges[-1][2] + hz / 2000 if edges else 1    # carrier on 0.5 ms before and after
        n = int((last - first) * fs / hz); up = np.zeros(n, bool)
        for lev, t, d in edges:
            if lev: up[int((t - first) * fs / hz):int((t + d - first) * fs / hz)] = True
        ph = np.cumsum(np.where(up, dev, -dev)) * 2 * np.pi / fs; quiet = np.zeros(fs // 20); on = np.concatenate([quiet, np.full(n, 90.0), quiet])
        ph = np.concatenate([quiet, ph, quiet]); rnd = np.random.default_rng(1); iq = np.empty(2 * len(on))
        iq[0::2], iq[1::2] = on * np.cos(ph), on * np.sin(ph); data = np.clip(iq + 127.5 + rnd.normal(0, 1.5, len(iq)), 0, 255).astype(np.uint8).tobytes()
        ext = ".cu8"; opt = ["-s", str(fs), "-Y", "minmax"] + opt
    with tempfile.TemporaryDirectory() as d:        # a plain fixed file name: rtl_433 takes settings from the name of the file
        open(d + "/x" + ext, "wb").write(data)
        r = subprocess.run(["rtl_433", "-r", "x" + ext, "-F", "json"] + opt, capture_output=True, text=True, timeout=60, cwd=d)
    return [" ".join("%s=%s" % (k, json.loads(l).get(k)) for k in keys.split(",")) for l in r.stdout.splitlines() if l.startswith("{")]
