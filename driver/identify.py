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
       SPI mode 0 (CS, SCK, MOSI on three pads in a row, one byte per CS frame)
       I2C (SCL, SDA on two pads in a row, two-byte writes, every ACK checked)
   Every engine counts clean frames and errors on chip. The host only reads the counts.
3. Decide: a guess is clean when it has frames and no error after it settled (one late
   resync error restarts its count once; it then needs min_frames clean frames in a row,
   so a wrong guess that errs now and then doesn't pass). Among clean
   guesses the one that explains the most active pads wins (a UART listener on an SPI CS
   line can decode clean 0xFF bytes, but SPI explains CS and SCK both), then the most
   frames.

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

# guess kinds: program name, protocol, framing text, lines (pad roles from the offset)
_KINDS = {
    "uart":     ("uart", "UART", "8N1", ("line",)),
    "uart_8e1": ("uart_8e1", "UART", "8E1", ("line",)),
    "spi":      ("spi_mosi", "SPI", "mode 0, 8 bits per CS frame", ("cs", "sck", "mosi")),
    "i2c":      ("i2c_write", "I2C", "2-byte writes, ACKs checked", ("scl", "sda")),
}
_IMAGE = ("uart", "uart_8e1", "spi_mosi", "i2c_write")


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
    """Load every listener program twice into one image: quiet copies (no RX stores) for
    scoring, normal copies to capture a few bytes. Returns {(program, quiet): base row}."""
    bases, base = {}, 0
    for quiet in (True, False):
        for name in _IMAGE:
            rows = PROGRAMS[name]["rows"]
            rows = _relocate_q(rows, base, quiet)
            pe.write_rows(base, rows)
            bases[(name, quiet)] = base
            base += len(rows)
    return bases


def _relocate_q(rows, base, quiet):
    rows = relocate(rows, base)
    return _quiet(rows) if quiet else rows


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
            g.append(("spi", o))
    for o in range(4):
        if o in act and (o + 1) & 3 in act:
            g.append(("i2c", o))
    for k in act:
        if gaps[k] is not None and gaps[k] - FL >= 4:
            g.append(("uart", k))
            g.append(("uart_8e1", k))
    return g


def _pads_of(kind, off):
    return [(off + i) & 3 for i in range(len(_KINDS[kind][3]))]


def _counts(pe, e):
    s = pe.read_regs(0x80 + 0x20 * e + 1, 2)
    return s[0], s[1]                        # err_count, valid frames (both saturate at 255)


def _setup(pe, e, bases, kind, off, gaps, quiet):
    name = _KINDS[kind][0]
    p0 = 4                                   # edge-timed listeners: short rows, then wait
    if kind in ("uart", "uart_8e1"):
        p0 = gaps[off] - FL                  # one row per bit: P0 + FL clocks
    pe.setup_engine(e, PROGRAMS[name], bases[(name, quiet)], "MON", p0, pin_mode=PIN_SNIFF,
                    lane_offset=off, run=False)


def _run_round(pe, sleep_us, bases, round_, gaps, settle_us, slice_us, min_frames,
               max_slices):
    pe.stop_all()
    mask = 0
    for e, (kind, off) in enumerate(round_):
        _setup(pe, e, bases, kind, off, gaps, True)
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


def _capture(pe, sleep_us, bases, kind, off, gaps, settle_us, slice_us, keep_bytes):
    """Run the winning guess once more with RX stores and keep its first bytes."""
    pe.stop_all()
    _setup(pe, 0, bases, kind, off, gaps, False)
    pe.start(1)
    sleep_us(settle_us)
    pe.read_all(0)                           # drop what arrived while settling
    sleep_us(slice_us)
    got = pe.read_all(0, keep_bytes)
    pe.stop_all()
    return got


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
    clk_pad = (off + 1) & 3 if kind == "spi" else off
    g = gaps[clk_pad]
    if g is None:
        return None
    f = clock_hz / (2 * g)
    return {"value": int(f + 0.5), "unit": "Hz " + ("SCK" if kind == "spi" else "SCL (at most)"),
            "measured": int(f + 0.5), "standard": False, "clocks": g}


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
           "confidence": "none", "clock_hz": clock_hz}
    if not act:
        return rep
    unit = min(gaps[k] for k in act)
    us = 1000000.0 / clock_hz
    if settle_us is None:
        settle_us = max(1, int(60 * unit * us + 0.5))
    if slice_us is None:
        slice_us = max(1, int(120 * unit * us + 0.5))
    pe.stop_all()
    bases = _load_image(pe)
    todo = _guesses(act, gaps)
    for i in range(0, len(todo), NENG):
        res = _run_round(pe, sleep_us, bases, todo[i:i + NENG], gaps, settle_us, slice_us,
                         min_frames, max_slices)
        rep["results"] += res
        if any(r["errors"] == 0 and r["frames"] >= min_frames and
               all(p in _pads_of(r["kind"], r["offset"]) for p in act) for r in res):
            break                            # a clean guess already explains every line
    clean = [r for r in rep["results"] if r["errors"] == 0 and r["frames"] > 0]
    if not clean:
        return rep

    def score(r):
        cover = len([p for p in _pads_of(r["kind"], r["offset"]) if p in act])
        return (cover, -r["restarts"], r["frames"])
    clean.sort(key=score, reverse=True)
    w = clean[0]
    kind = w["kind"]
    prog, proto, framing, lines = _KINDS[kind]
    rivals = [r for r in clean[1:] if score(r)[0] == score(w)[0] and
              _KINDS[r["kind"]][1] != proto]
    if w["frames"] < min_frames:
        conf = "low"
    elif rivals:
        conf = "low"
    elif len(clean) > 1 and any(_KINDS[r["kind"]][1] != proto for r in clean[1:]):
        conf = "medium"
    else:
        conf = "high"
    if keep_bytes:
        w["bytes"] = _capture(pe, sleep_us, bases, kind, w["offset"], gaps, settle_us,
                              slice_us, keep_bytes)
    rep["winner"] = {"protocol": proto, "framing": framing, "kind": kind,
                     "lines": dict((lines[i], pad_name(p)) for i, p in
                                   enumerate(_pads_of(kind, w["offset"]))),
                     "rate": _rate(kind, w["offset"], gaps, clock_hz),
                     "frames": w["frames"], "errors": w["errors"], "bytes": w["bytes"]}
    rep["confidence"] = conf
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
        out.append("confidence: %s" % rep["confidence"])
    for x in rep["results"]:
        out.append("  guess %s at %s: %d frames, %d errors" % (
            _KINDS[x["kind"]][1] + " " + _KINDS[x["kind"]][2].split(",")[0], pad_name(x["offset"]),
            x["frames"], x["errors"]))
    return "\n".join(out)
