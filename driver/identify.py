# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Identify an unknown signal on the sniff pads (idea 2, "several listeners at once").

Wire the unknown lines to ui_in[4..7] (pads 0-3 here). identify() then:

1. Survey: points the chip's edge probe at each pad in turn and reads how many edges it
   saw and the shortest gap between two edges (in chip clocks). Pads with edges are the
   active lines; the shortest gap gives the bit time (UART) or the clock half period
   (SPI SCK, I2C SCL). After switching pads the probe is cleared a second time, because
   the change from the old pad's level to the new one can count as an edge.
2. Listen: builds guesses from the survey and runs up to four at once, one per engine,
   each as a passive listener (role MON, pin mode 2, never drives):
       UART 8N1 and 8E1 on every active pad, at the bit time the probe measured
       SPI modes 0-3 (CS, SCK, MOSI on three pads in a row, one byte per CS frame); CPOL
         is the SCK lane's polarity bit, so two programs cover the four modes
       I2C (SCL, SDA on two pads in a row): any length, repeated START, ACK and NACK
   Every engine counts clean frames and errors on chip. The host only reads the counts.
3. Decide (decide() below): a guess is clean when it has frames and no error after it
   settled (one late resync error restarts its count once). Clean guesses are ranked by
   how many active pads they explain (a UART listener on an SPI CS line can decode clean
   bytes, but SPI explains CS and SCK both), then by frames. If another clean guess
   explains as many pads, the report says "ambiguous" and lists it, instead of picking
   one: this covers different protocols, UART 8N1 against 8E1 (a byte with an odd number
   of 1s fits both), and SPI on other lines. The two SPI clock phases on the same lines
   are always both clean, so the phase comes from their bytes instead (see _phase), and
   is reported as unknown when the bytes fit both phases.

Never confidently wrong (formal/identify.sby, P14, plus test_identify_decide): the chip
proves that the listener of the true protocol never logs an error, so if the true guess
is among those identify runs and sees a frame, any other guess that is also clean ties
with it or explains fewer pads, and a tie is reported as ambiguous. Scope: one protocol
on the pads, listeners start while its lines are idle, and the probe saw one bit time
(UART) or the clock (SPI, I2C); README.md (Identify an unknown signal) has the full statement.

Same rules as protoemu.py: plain Python that MicroPython runs unchanged. The chip does
the listening and checking; this file only picks guesses and reads counters.

    from identify import identify, format_report
    rep = identify(pe, 60_000_000, time.sleep_us)
    print(format_report(rep))

Pin order matters for the multi-line protocols: SPI lines must be CS, SCK, MOSI on
consecutive pads (wrapping 3 -> 0), I2C lines SCL then SDA. Any starting pad works.
"""

from protoemu import FL, NENG, PIN_SNIFF, relocate
from programs import PROGRAMS

STANDARD_BAUDS = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400,
                  460800, 921600, 1000000, 1500000, 2000000, 3000000)

# guess kinds: program, protocol, framing text, lines (pad roles from the offset), polarity
# mask (SPI CPOL = the SCK lane's polarity bit, so modes 2 and 3 reuse the mode 0/1 rows)
_KINDS = {
    "uart":     ("uart", "UART", "8N1", ("line",), 0),
    "uart_8e1": ("uart_8e1", "UART", "8E1", ("line",), 0),
    "spi0":     ("spi_mosi", "SPI", "mode 0 (CPOL 0, CPHA 0), 8 bits per CS frame",
                 ("cs", "sck", "mosi"), 0),
    "spi1":     ("spi_mosi1", "SPI", "mode 1 (CPOL 0, CPHA 1), 8 bits per CS frame",
                 ("cs", "sck", "mosi"), 0),
    "spi2":     ("spi_mosi", "SPI", "mode 2 (CPOL 1, CPHA 0), 8 bits per CS frame",
                 ("cs", "sck", "mosi"), 2),
    "spi3":     ("spi_mosi1", "SPI", "mode 3 (CPOL 1, CPHA 1), 8 bits per CS frame",
                 ("cs", "sck", "mosi"), 2),
    "i2c":      ("i2c_sniff", "I2C", "any length, repeated START, ACK and NACK",
                 ("scl", "sda"), 0),
}
_IMAGE = ("uart", "uart_8e1", "spi_mosi", "spi_mosi1", "i2c_sniff")
_PHASE_TWIN = {"spi0": "spi1", "spi1": "spi0", "spi2": "spi3", "spi3": "spi2"}


def pad_name(k):
    return "ui_in[%d]" % (4 + (k & 3))


def _quiet(rows):
    """The same rows without RX stores: a listener then only counts frames and errors,
    so its RX FIFO never fills and a slow host can't cause overflow errors."""
    out = []
    for w in rows:
        if (w >> 22) & 7 in (3, 4):          # st.A / st.B
            w &= ~(7 << 22)
        out.append(w)
    return out


def _load_image(pe):
    """Load the quiet copy (no RX stores) of every listener program into one image.
    Returns {program: base row} and the first free row, where _capture() puts the
    winner's normal copy."""
    bases, base = {}, 0
    for name in _IMAGE:
        rows = _quiet(relocate(PROGRAMS[name]["rows"], base))
        pe.write_rows(base, rows)
        bases[name] = base
        base += len(rows)
    return bases, base


def survey(pe, sleep_us, survey_us, pads=(0, 1, 2, 3)):
    """Edge probe on each pad: {pad: (edges, shortest gap in clocks or None)}."""
    out = {}
    for k in pads:
        pe.probe(12 + k)                     # probe pads 12-15 = ui_in[4..7]
        sleep_us(1)
        pe.probe(12 + k)                     # clear again: the switch from the old pad's
        sleep_us(survey_us)                  # level can count as an edge
        r = pe.probe_result()
        out[k] = (r["edges"], r["shortest_gap"])
    return out


def _guesses(act, gaps):
    """Guesses from the active pads, multi-line protocols first."""
    g = []
    for o in range(4):
        if o in act and (o + 1) & 3 in act:
            g += [("spi0", o), ("spi1", o), ("spi2", o), ("spi3", o)]
    for o in range(4):
        if o in act and (o + 1) & 3 in act:
            g.append(("i2c", o))
    for k in act:
        if gaps[k] is not None and gaps[k] - FL >= 5:   # fast branch: a branch row is P + 1 only from P = 5
            g.append(("uart", k))
            g.append(("uart_8e1", k))
    return g


def _pads_of(kind, off):
    return [(off + i) & 3 for i in range(len(_KINDS[kind][3]))]


def _counts(pe, e):
    s = pe.read_regs(0x80 + 0x20 * e + 1, 2)
    return s[0], s[1]                        # err_count, valid frames (both saturate at 255)


def _setup(pe, e, base, kind, off, gaps):
    p0 = 4                                   # edge-timed listeners: short rows, then wait
    if kind in ("uart", "uart_8e1"):
        p0 = gaps[off] - FL                  # one row per bit: P0 + FL clocks
    pe.setup_engine(e, PROGRAMS[_KINDS[kind][0]], base, "MON", p0, pin_mode=PIN_SNIFF,
                    lane_offset=off, inv=_KINDS[kind][4], run=False)


def _run_round(pe, sleep_us, bases, round_, gaps, settle_us, slice_us, min_frames,
               max_slices):
    pe.stop_all()
    mask = 0
    for e, (kind, off) in enumerate(round_):
        _setup(pe, e, bases[_KINDS[kind][0]], kind, off, gaps)
        mask |= 1 << e
    pe.start(mask)
    sleep_us(settle_us)                      # listeners started mid-stream resync here
    res = []
    for e in range(len(round_)):
        err, val = _counts(pe, e)            # baseline: what happened while settling
        res.append({"kind": round_[e][0], "offset": round_[e][1], "err0": err,
                    "val0": val, "errors": 0, "frames": 0, "bytes": [], "restarts": 0})
    for _ in range(max_slices):
        sleep_us(slice_us)
        done = True
        for e, r in enumerate(res):
            if r["errors"]:
                continue                     # failed twice: no need to read it again
            err, val = _counts(pe, e)
            if err != r["err0"] and not r["restarts"] and r["frames"] < min_frames:
                # one late resync error is allowed (a listener started mid-stream can
                # lock onto a data edge for a frame or two): count again from here
                r["restarts"], r["err0"], r["val0"] = 1, err, val
                r["frames"] = 0
                done = False
                continue
            r["errors"] = err - r["err0"]
            r["frames"] = val - r["val0"]
            if r["errors"] == 0 and r["frames"] < min_frames and val < 255:
                done = False
        if done:
            break
    pe.stop_all()
    return res


def _capture(pe, sleep_us, free, kind, off, gaps, settle_us, slice_us, keep_bytes):
    """Run the winning guess once more, normal copy with RX stores, keep its first bytes."""
    pe.stop_all()
    pe.load(PROGRAMS[_KINDS[kind][0]], free)
    _setup(pe, 0, free, kind, off, gaps)
    pe.start(1)
    sleep_us(settle_us)
    pe.read_all(0)                           # drop what arrived while settling
    sleep_us(slice_us)
    got = pe.read_all(0, keep_bytes)
    pe.stop_all()
    return got


def _phase_rel(b0, b1):
    """Which clock phase the two listeners' bytes fit. b0 is the leading-edge sampler's
    (CPHA 0 listener), b1 the trailing-edge sampler's (CPHA 1 listener). On CPHA 1
    traffic both sample the same bits, so b1 == b0. On CPHA 0 traffic the trailing
    sampler sees the next bit, so b1 is b0 shifted left by one (its low bit unknown):
    b1 >> 1 == b0 & 0x7f. At one alignment both fit only if every byte is 00 or ff, so a
    window with any other byte fits at most one phase there. The FIFOs are read at
    different times, so every alignment is tried; returns (fits CPHA 1, fits CPHA 0)."""
    e = s = False
    for sh in range(-12, 13):
        x, y = (b0[sh:], b1) if sh >= 0 else (b0, b1[-sh:])
        n = min(len(x), len(y))
        if n < 4 or all(b in (0, 0xFF) for b in x[:n]):
            continue
        if x[:n] == y[:n]:
            e = True
        if all((y[i] >> 1) == (x[i] & 0x7F) for i in range(n)):
            s = True
    return e, s


def _phase(pe, sleep_us, free, kind, off, gaps, settle_us, slice_us):
    """SPI clock phase. Error counts can't tell CPHA 0 from 1 (both listeners see clean
    8-bit frames), but their bytes can: each listener samples a few clocks after its edge,
    see _phase_rel. Returns (kind, bytes), or (None, bytes) when the bytes fit both phases
    or neither (every byte 00 or ff, too few bytes, or no alignment): then the report says
    the phase is unknown rather than guess."""
    k0 = kind if kind in ("spi0", "spi2") else _PHASE_TWIN[kind]   # CPHA 0 guess
    k1 = _PHASE_TWIN[k0]
    pe.stop_all()
    pe.load(PROGRAMS["spi_mosi"], free)
    pe.load(PROGRAMS["spi_mosi1"], free + len(PROGRAMS["spi_mosi"]["rows"]))
    _setup(pe, 0, free, k0, off, gaps)
    _setup(pe, 1, free + len(PROGRAMS["spi_mosi"]["rows"]), k1, off, gaps)
    pe.start(3)
    sleep_us(settle_us)
    pe.read_all(0)
    pe.read_all(1)
    sleep_us(slice_us)
    b0 = pe.read_all(0, 16)
    b1 = pe.read_all(1, 16)
    pe.stop_all()
    e, s = _phase_rel(b0, b1)
    if e and not s:
        return k1, b1
    if s and not e:
        return k0, b0
    return None, b0


def _rate(kind, off, gaps, clock_hz):
    if kind in ("uart", "uart_8e1"):
        g = gaps[off]
        baud = clock_hz / g
        best = None
        for b in STANDARD_BAUDS:
            if abs(baud - b) <= 0.04 * b:
                best = b
        return {"value": best or int(baud + 0.5), "unit": "baud", "measured": int(baud + 0.5),
                "standard": best is not None, "clocks": g}
    clk_pad = (off + 1) & 3 if kind.startswith("spi") else off
    g = gaps[clk_pad]
    if g is None:
        return None
    f = clock_hz / (2 * g)
    return {"value": int(f + 0.5), "unit": "Hz " + ("SCK" if kind.startswith("spi") else "SCL (at most)"),
            "measured": int(f + 0.5), "standard": False, "clocks": g}


def _score(r, act):
    cover = len([p for p in _pads_of(r["kind"], r["offset"]) if p in act])
    return (cover, -r["restarts"], r["frames"])


def _can_stop(results, rest, act, min_frames):
    """Stop running rounds early: a clean guess with min_frames frames already explains
    every active pad, and no guess still to run (rest) explains them all, so none of
    those could tie with it or beat it."""
    def full(kind, off):
        return all(p in _pads_of(kind, off) for p in act)
    return any(r["errors"] == 0 and r["frames"] >= min_frames and full(r["kind"], r["offset"])
               for r in results) and not any(full(k, o) for k, o in rest)


def decide(results, act, min_frames):
    """The decision rule, kept apart so test_identify_decide can check it on every case.
    results: the scoring results (kind, offset, errors, frames, restarts). Returns
    (winner, confidence, tied): winner is the top clean guess or None; tied lists every
    other clean guess that explains as many active pads, except the winner's SPI clock
    phase twin on the same lines (told apart later by its bytes). confidence is
    "ambiguous" when tied is not empty, "low" when the winner has fewer than min_frames
    frames, "medium" when a clean guess of another protocol explains fewer pads, else
    "high". So a wrong guess is named with high or medium confidence only if the true
    guess was not run, saw no frame, or logged an error, and P14 proves it never errs."""
    clean = [r for r in results if r["errors"] == 0 and r["frames"] > 0]
    if not clean:
        return None, "none", []
    clean.sort(key=lambda r: _score(r, act), reverse=True)
    w = clean[0]
    top = _score(w, act)[0]
    twin = _PHASE_TWIN.get(w["kind"])
    tied = [r for r in clean[1:] if _score(r, act)[0] == top and
            not (r["kind"] == twin and r["offset"] == w["offset"])]
    if tied:
        conf = "ambiguous"
    elif w["frames"] < min_frames:
        conf = "low"
    elif any(_KINDS[r["kind"]][1] != _KINDS[w["kind"]][1] for r in clean[1:]):
        conf = "medium"
    else:
        conf = "high"
    return w, conf, tied


def _desc(r):
    k = _KINDS[r["kind"]]
    lines = ", ".join("%s on %s" % (n, pad_name(p)) for n, p in
                      zip(k[3], _pads_of(r["kind"], r["offset"])))
    return "%s %s; %s" % (k[1], k[2].split(",")[0], lines)


def identify(pe, clock_hz, sleep_us, survey_us=20000, settle_us=None, slice_us=None,
             min_frames=8, max_slices=16, keep_bytes=8, pads=(0, 1, 2, 3)):
    """Find what is on the sniff pads. Returns a report dict (see format_report).

    clock_hz: the chip's clock. sleep_us(us): a blocking sleep. survey_us: probe time per
    pad (long enough to see a few frames). settle_us / slice_us: by default from the
    fastest edge spacing (60 and 120 of the shortest gap). The scoring listeners store
    nothing, so a slow host can't overflow a FIFO; it only reads two counters per engine.
    """
    sv = survey(pe, sleep_us, survey_us, pads)
    gaps = {k: sv[k][1] for k in sv}
    act = [k for k in pads if sv[k][0] >= 4 and sv[k][1] is not None]
    rep = {"survey": sv, "active": act, "results": [], "winner": None,
           "confidence": "none", "tied": [], "clock_hz": clock_hz}
    if not act:
        return rep
    unit = min(gaps[k] for k in act)
    us = 1000000.0 / clock_hz
    if settle_us is None:
        settle_us = max(1, int(60 * unit * us + 0.5))
    if slice_us is None:
        slice_us = max(1, int(120 * unit * us + 0.5))
    pe.stop_all()
    bases, free = _load_image(pe)
    todo = _guesses(act, gaps)
    for i in range(0, len(todo), NENG):
        res = _run_round(pe, sleep_us, bases, todo[i:i + NENG], gaps, settle_us, slice_us,
                         min_frames, max_slices)
        rep["results"] += res
        if _can_stop(rep["results"], todo[i + NENG:], act, min_frames):
            break
    w, conf, tied = decide(rep["results"], act, min_frames)
    if w is None:
        return rep
    kind = w["kind"]
    note = ""
    phase_bytes = None
    clean = [r for r in rep["results"] if r["errors"] == 0 and r["frames"] > 0]
    twin = _PHASE_TWIN.get(kind)
    if twin and any(r["kind"] == twin and r["offset"] == w["offset"] for r in clean):
        k, phase_bytes = _phase(pe, sleep_us, free, kind, w["offset"], gaps, settle_us,
                                slice_us)
        if k is None:
            note = "clock phase (CPHA) unknown: the bytes fit both phases (or every byte was 00 or ff)"
        else:
            kind = k
            w = [r for r in clean if r["kind"] == k and r["offset"] == w["offset"]][0]
    prog, proto, framing, lines, _inv = _KINDS[kind]
    if note:
        framing = "CPOL %d, clock phase unknown, 8 bits per CS frame" % (1 if _inv else 0)
        if conf != "ambiguous":
            conf = "low"
    if phase_bytes is not None:
        w["bytes"] = phase_bytes[:keep_bytes]
    elif keep_bytes:
        w["bytes"] = _capture(pe, sleep_us, free, kind, w["offset"], gaps, settle_us,
                              slice_us, keep_bytes)
    rep["winner"] = {"protocol": proto, "framing": framing, "kind": kind,
                     "lines": dict((lines[i], pad_name(p)) for i, p in
                                   enumerate(_pads_of(kind, w["offset"]))),
                     "rate": _rate(kind, w["offset"], gaps, clock_hz),
                     "frames": w["frames"], "errors": w["errors"], "bytes": w["bytes"],
                     "note": note}
    rep["confidence"] = conf
    rep["tied"] = [_desc(r) for r in tied]
    return rep


def format_report(rep):
    """The report as plain text lines."""
    out = []
    sv = rep["survey"]
    for k in sorted(sv):
        e, g = sv[k]
        out.append("%s: %d edges, shortest gap %s clocks" % (pad_name(k), e, "-" if g is None else g))
    w = rep["winner"]
    if w is None:
        out.append("no guess decoded cleanly" if rep["active"] else "no activity on the sniff pads")
    else:
        r = w["rate"]
        rate = ""
        if r:
            if r["unit"] == "baud":
                rate = ", about %d baud" % r["value"]
                if r["standard"] and r["measured"] != r["value"]:
                    rate += " (measured %d)" % r["measured"]
            else:
                rate = ", %d %s" % (r["value"], r["unit"])
        lines = ", ".join("%s on %s" % (n, p) for n, p in w["lines"].items())
        out.append("%s %s%s; %s" % (w["protocol"], w["framing"], rate, lines))
        out.append("%d clean frames, %d errors; first bytes: %s" % (
            w["frames"], w["errors"], " ".join("%02x" % b for b in w["bytes"]) or "-"))
        if w.get("note"):
            out.append(w["note"])
        out.append("confidence: %s" % rep["confidence"])
        for t in rep.get("tied", []):
            out.append("  also fits: %s" % t)
    for x in rep["results"]:
        out.append("  guess %s at %s: %d frames, %d errors" % (
            _KINDS[x["kind"]][1] + " " + _KINDS[x["kind"]][2].split(" (")[0].split(",")[0],
            pad_name(x["offset"]),
            x["frames"], x["errors"]))
    return "\n".join(out)
