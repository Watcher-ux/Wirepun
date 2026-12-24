#!/usr/bin/env python3
import random
import math

PROTOCOLS = ["P01", "P02", "P03", "P04", "P05",
             "P06", "P07", "P08", "P09", "P10"]


def _crc8(data):
    crc = 0x00
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) & 0xFF) ^ 0x07
            else:
                crc = (crc << 1) & 0xFF
    return crc & 0xFF


def _fletcher8(data):
    A = 0
    B = 0
    for x in data:
        A = (A + x) % 255
        B = (B + A) % 255
    F = (B << 8) | A
    return (F & 0xFF) ^ ((F >> 8) & 0xFF)


def _xor8(data):
    v = 0
    for x in data:
        v ^= x
    return v & 0xFF


def _init_waves(names, initials):
    return {n: {"initial": int(initials[n]), "edges": []} for n in names}


def _add(w, name, t, level):
    t = int(round(t))
    level = int(level)
    e = w[name]["edges"]
    if e and t == e[-1][0]:
        if e[-1][1] == level:
            return
        e[-1] = (t, level)
        return
    last = w[name]["initial"] if not e else e[-1][1]
    if level == last:
        return
    if e and t < e[-1][0]:
        raise ValueError("edge order")
    e.append((t, level))


def _apply_jitter(waves, jitter, seed):
    if not jitter:
        return waves
    rng = random.Random(seed)
    for name, wv in waves.items():
        new_edges = []
        for t, level in wv["edges"]:
            dt = rng.randint(-int(jitter), int(jitter))
            nt = max(0, int(t) + dt)
            new_edges.append((nt, level))
        new_edges.sort(key=lambda x: x[0])
        # remove non-transitions caused by reordering/same-level
        cleaned = []
        cur = wv["initial"]
        for t, level in new_edges:
            if level == cur:
                continue
            if cleaned and t == cleaned[-1][0]:
                cleaned[-1] = (t, level)
                cur = level
            else:
                cleaned.append((t, level))
                cur = level
        wv["edges"] = cleaned
    return waves


def _level_at(waves, name, t):
    lvl = waves[name]["initial"]
    for et, el in waves[name]["edges"]:
        if et <= t:
            lvl = el
        else:
            break
    return lvl


def _edges(waves, name):
    return waves[name]["edges"]


def _falling_edges(waves, name):
    out = []
    prev = waves[name]["initial"]
    for t, l in waves[name]["edges"]:
        if prev == 1 and l == 0:
            out.append(t)
        prev = l
    return out


def _rising_edges(waves, name):
    out = []
    prev = waves[name]["initial"]
    for t, l in waves[name]["edges"]:
        if prev == 0 and l == 1:
            out.append(t)
        prev = l
    return out


def _pulse_durations(waves, name, want_level):
    """Return (start_time, duration) for pulses at want_level."""
    out = []
    cur = waves[name]["initial"]
    start = None
    for t, l in waves[name]["edges"]:
        if cur != want_level and l == want_level:
            start = t
        if cur == want_level and l != want_level and start is not None:
            out.append((start, t - start))
            start = None
        cur = l
    return out


# ----------------------------------------------------------------------
# MESSAGES
# ----------------------------------------------------------------------

def _make_messages():
    msgs = []
    msgs.append(bytes([0x00]))
    msgs.append(bytes([0xFF]))
    msgs.append(bytes([0x55]))
    msgs.append(bytes([0xAA]))
    msgs.append(bytes([0x00] * 16))
    msgs.append(bytes([0xFF] * 16))
    msgs.append(bytes([0x55] * 16))
    msgs.append(bytes([0xAA] * 16))
    msgs.append(bytes([0x01] * 8))
    msgs.append(bytes([0x80] * 8))
    msgs.append(bytes(range(1, 17)))
    msgs.append(bytes(range(16, 0, -1)))
    msgs.append(bytes([0x0F, 0xF0] * 8))
    msgs.append(bytes([0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE, 0xF0]))
    msgs.append(bytes([0xF0, 0xDE, 0xBC, 0x9A, 0x78, 0x56, 0x34, 0x12]))
    rng = random.Random(20241224)
    while len(msgs) < 100:
        n = rng.randint(1, 16)
        msgs.append(bytes(rng.randrange(256) for _ in range(n)))
    return msgs[:100]


MESSAGES = _make_messages()


# ----------------------------------------------------------------------
# P01 encode
# ----------------------------------------------------------------------

def _encode_p01(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["CLK", "DAT"], {"CLK": 0, "DAT": 0})
    per = 400.0 * scale
    half = 200.0 * scale
    payload = bytes(data) + bytes([check & 0xFF])
    seq = [1, 1, 1]
    for by in payload:
        for bit in range(8):
            b = (by >> bit) & 1
            if b == 0:
                seq.extend([0, 1])
            else:
                seq.extend([1, 0])
    seq.extend([0, 0, 0])
    for k in range(len(seq)):
        _add(w, "CLK", k * per, 1)
        _add(w, "CLK", k * per + half, 0)
    _add(w, "DAT", 0, seq[0])
    for k in range(1, len(seq)):
        if seq[k] != seq[k - 1]:
            _add(w, "DAT", k * per, seq[k])
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P02 encode
# ----------------------------------------------------------------------

def _encode_p02(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["R"], {"R": 1})
    payload = bytes(data) + bytes([check & 0xFF])
    t = 0.0
    _add(w, "R", t, 0); t += 400.0 * scale
    _add(w, "R", t, 1); t += 200.0 * scale
    for by in payload:
        for bit in range(8):
            b = (by >> bit) & 1
            dur = (200.0 if b == 0 else 600.0) * scale
            _add(w, "R", t, 0); t += dur
            _add(w, "R", t, 1); t += 200.0 * scale
    _add(w, "R", t, 0); t += 1000.0 * scale
    _add(w, "R", t, 1)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P03 encode
# ----------------------------------------------------------------------

def _encode_p03(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["REQ", "DAT", "ACK"],
                    {"REQ": 1, "DAT": 0, "ACK": 1})
    n = len(data)
    payload = bytes([n]) + bytes(data) + bytes([check & 0xFF])
    t = 0.0
    _add(w, "REQ", t, 0); t += 400.0 * scale
    _add(w, "REQ", t, 1); t += 200.0 * scale
    for by in payload:
        for bit in range(8):
            b = (by >> bit) & 1
            T = t
            _add(w, "DAT", T, b)
            F = T + 200.0 * scale
            _add(w, "REQ", F, 0)
            req_high = F + 200.0 * scale
            _add(w, "REQ", req_high, 1)
            ack_dur = 200.0 if b == 0 else 400.0
            ack_start = F + r
            ack_end = ack_start + ack_dur
            _add(w, "ACK", ack_start, 0)
            _add(w, "ACK", ack_end, 1)
            t = max(req_high, ack_end) + 200.0 * scale
    E = t
    _add(w, "DAT", E, 0)
    _add(w, "REQ", E, 0)
    _add(w, "REQ", E + 600.0 * scale, 1)
    _add(w, "ACK", E + r, 0)
    _add(w, "ACK", E + r + 600.0, 1)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P04 encode
# ----------------------------------------------------------------------

def _encode_p04(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["A", "B"], {"A": 0, "B": 0})
    payload = bytes(data) + bytes([check])
    cell = 400.0 * scale

    def set_state(st, tt):
        # S0=00, S1=01, S2=11, S3=10
        a = 1 if st in (2, 3) else 0
        b = 1 if st in (1, 2) else 0
        _add(w, "A", tt, a)
        _add(w, "B", tt, b)

    _add(w, "A", 0, 1)
    _add(w, "B", 0, 1)
    t = 600.0 * scale
    state = 2
    for by in payload:
        for bit in range(8):
            b = (by >> bit) & 1
            state = (state + (1 if b == 0 else -1)) % 4
            set_state(state, t)
            t += cell
    _add(w, "A", t, 0)
    _add(w, "B", t, 0)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P05 encode
# ----------------------------------------------------------------------

def _encode_p05(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["R"], {"R": 1})
    payload = bytes(data) + bytes([check])
    t = 0.0
    _add(w, "R", t, 0)
    t += 800.0 * scale
    _add(w, "R", t, 1)
    t += 200.0 * scale
    for by in payload:
        for bit in range(8):
            b = (by >> bit) & 1
            if b == 0:
                half = 200.0 * scale
                for i in range(8):
                    _add(w, "R", t, 0 if i % 2 == 0 else 1)
                    t += half
            else:
                half = 400.0 * scale
                for i in range(4):
                    _add(w, "R", t, 0 if i % 2 == 0 else 1)
                    t += half
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P06 encode
# ----------------------------------------------------------------------

def _encode_p06(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["D0", "D1", "STR", "ACK"],
                    {"D0": 0, "D1": 0, "STR": 0, "ACK": 1})
    payload = bytes(data) + bytes([check])
    _add(w, "D0", 0, 1)
    _add(w, "D1", 0, 1)
    _add(w, "STR", 0, 1)
    _add(w, "STR", 600.0 * scale, 0)
    t = 600.0 * scale
    cell = 800.0 * scale
    for by in payload:
        for k in range(4):
            pair = (by >> (6 - 2 * k)) & 3
            hi = (pair >> 1) & 1
            lo = pair & 1
            _add(w, "D1", t, hi)
            _add(w, "D0", t, lo)
            _add(w, "STR", t + 200.0 * scale, 1)
            _add(w, "STR", t + 400.0 * scale, 0)
            ack_start = t + 400.0 * scale + r
            _add(w, "ACK", ack_start, 0)
            _add(w, "ACK", ack_start + 200.0, 1)
            t += cell + r
    _add(w, "D0", t, 0)
    _add(w, "D1", t, 0)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P07 encode
# ----------------------------------------------------------------------

def _encode_p07(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["R"], {"R": 1})
    n = len(data)
    payload = bytes([n]) + bytes(data) + bytes([check])
    t = 0.0
    _add(w, "R", t, 0)
    t += 800.0 * scale
    _add(w, "R", t, 1)
    t += 200.0 * scale
    for by in payload:
        for bit in range(8):
            b = (by >> bit) & 1
            dur = (200.0 if b == 0 else 400.0) * scale
            _add(w, "R", t, 0)
            t += dur
            _add(w, "R", t, 1)
            t += 200.0 * scale
    _add(w, "R", t, 0)
    t += 600.0 * scale
    _add(w, "R", t, 1)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P08 encode
# ----------------------------------------------------------------------

def _encode_p08(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["REQ", "DAT", "CHK", "ACK"],
                    {"REQ": 1, "DAT": 0, "CHK": 0, "ACK": 1})
    _add(w, "DAT", 0, 0)
    _add(w, "CHK", 0, 0)
    _add(w, "REQ", 0, 0)
    _add(w, "REQ", 400.0 * scale, 1)
    T = 600.0 * scale
    seq = [(by, 0) for by in data] + [(check, 1)]
    for by, chk in seq:
        for bit in range(8):
            b = (by >> bit) & 1
            _add(w, "DAT", T, b)
            _add(w, "CHK", T, chk)
            F = T + 200.0 * scale
            _add(w, "REQ", F, 0)
            ack_start = F + r
            _add(w, "ACK", ack_start, 0)
            _add(w, "ACK", ack_start + 200.0, 1)
            req_high = ack_start + 200.0 + s
            _add(w, "REQ", req_high, 1)
            T = req_high + 200.0 * scale
    E = T
    _add(w, "DAT", E, 0)
    _add(w, "CHK", E, 0)
    _add(w, "REQ", E, 0)
    _add(w, "REQ", E + 600.0 * scale, 1)
    _add(w, "ACK", E + r, 0)
    _add(w, "ACK", E + r + 600.0, 1)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P09 encode
# ----------------------------------------------------------------------

def _encode_p09(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["A", "B", "CHK"], {"A": 0, "B": 0, "CHK": 0})
    payload = bytes(data) + bytes([check])
    _add(w, "A", 0, 1)
    _add(w, "B", 0, 1)
    _add(w, "A", 600.0 * scale, 0)
    _add(w, "B", 600.0 * scale, 0)
    T = 800.0 * scale
    cell = 800.0 * scale
    nbits = len(payload) * 8
    for idx in range(nbits):
        by = payload[idx // 8]
        bit = (by >> (idx % 8)) & 1
        if idx == nbits - 8:
            _add(w, "CHK", T, 1)
        if bit == 0:
            _add(w, "A", T, 1)
            _add(w, "B", T + 200.0 * scale, 1)
        else:
            _add(w, "B", T, 1)
            _add(w, "A", T + 200.0 * scale, 1)
        _add(w, "A", T + 400.0 * scale, 0)
        _add(w, "B", T + 400.0 * scale, 0)
        T += cell
    last_fall = 800.0 * scale + (nbits - 1) * cell + 400.0 * scale
    _add(w, "CHK", last_fall, 0)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P10 encode
# ----------------------------------------------------------------------

def _encode_p10(data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["REQ", "DAT", "TOK"],
                    {"REQ": 1, "DAT": 0, "TOK": 1})
    n = len(data)
    payload = bytes([n]) + bytes(data) + bytes([check])

    def cycle(T, b):
        _add(w, "DAT", T, b)
        F = T + 200.0 * scale
        _add(w, "REQ", F, 0)
        _add(w, "REQ", F + 200.0 * scale, 1)
        tok_start = F + r
        _add(w, "TOK", tok_start, 0)
        _add(w, "TOK", tok_start + 200.0, 1)
        return T + 600.0 * scale + r

    T = cycle(0.0, 0)
    for by in payload:
        for bit in range(8):
            b = (by >> bit) & 1
            T = cycle(T, b)
    E = T
    _add(w, "DAT", E, 0)
    _add(w, "REQ", E, 0)
    _add(w, "REQ", E + 600.0 * scale, 1)
    _add(w, "TOK", E + r, 0)
    _add(w, "TOK", E + r + 600.0, 1)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# check computation and public encode
# ----------------------------------------------------------------------

def _compute_check(pid, data):
    data = bytes(data)
    if pid in ("P03", "P07"):
        return _xor8(bytes([len(data)]) + data)
    if pid == "P02":
        return _fletcher8(data)
    if pid == "P10":
        return _fletcher8(bytes([len(data)]) + data)
    if pid in ("P01", "P04", "P05", "P06", "P08", "P09"):
        return _crc8(data)
    raise ValueError("unknown protocol " + str(pid))


_RAW_ENCODERS = {
    "P01": _encode_p01,
    "P02": _encode_p02,
    "P03": _encode_p03,
    "P04": _encode_p04,
    "P05": _encode_p05,
    "P06": _encode_p06,
    "P07": _encode_p07,
    "P08": _encode_p08,
    "P09": _encode_p09,
    "P10": _encode_p10,
}


def _encode_raw(pid, data, check, scale=1.0, r=0, s=0, jitter=0, seed=0):
    if pid not in _RAW_ENCODERS:
        raise ValueError("unknown protocol " + str(pid))
    data = bytes(data)
    if not (1 <= len(data) <= 16):
        raise ValueError("data length must be 1..16 bytes")
    if not (0.99 <= scale <= 1.01):
        raise ValueError("scale must be 0.99..1.01")
    if not (0 <= r <= 200):
        raise ValueError("r must be 0..200")
    if not (0 <= s <= 200):
        raise ValueError("s must be 0..200")
    if not (0 <= jitter <= 40):
        raise ValueError("jitter must be 0..40")
    return _RAW_ENCODERS[pid](data, int(check) & 0xFF, scale, r, s, jitter, seed)


def encode(pid, data, scale=1.0, r=0, s=0, jitter=0, seed=0):
    data = bytes(data)
    check = _compute_check(pid, data)
    return _encode_raw(pid, data, check, scale, r, s, jitter, seed)


# ----------------------------------------------------------------------
# Decoders
# ----------------------------------------------------------------------

def _decode_p01(waves):
    errors = []
    clk_falls = _falling_edges(waves, "CLK")
    if not clk_falls:
        return {"ok": False, "data": b"", "check_ok": False,
                "errors": ["no CLK falls"]}
    samples = [_level_at(waves, "DAT", t) for t in clk_falls]
    if len(samples) < 6:
        return {"ok": False, "data": b"", "check_ok": False,
                "errors": ["too short"]}
    if samples[0:3] != [1, 1, 1]:
        found = False
        for i in range(len(samples) - 2):
            if samples[i:i + 3] == [1, 1, 1]:
                samples = samples[i:]
                found = True
                break
        if not found:
            return {"ok": False, "data": b"", "check_ok": False,
                    "errors": errors + ["no start"]}
    idx = 3
    bits = []
    end_found = False
    while idx + 1 < len(samples):
        a, b = samples[idx], samples[idx + 1]
        if a == 0 and b == 0:
            if idx + 2 < len(samples) and samples[idx + 2] == 0:
                end_found = True
                break
            errors.append("invalid glyph 00 at %d" % idx)
            idx += 2
            continue
        if a == 0 and b == 1:
            bits.append(0)
        elif a == 1 and b == 0:
            bits.append(1)
        else:
            errors.append("invalid glyph at %d" % idx)
        idx += 2
    if not end_found:
        errors.append("no end marker")
    if len(bits) % 8 != 0 or len(bits) < 8:
        errors.append("bit count bad")
        return {"ok": False, "data": b"", "check_ok": False, "errors": errors}
    nbytes = len(bits) // 8
    raw = bytearray()
    for i in range(nbytes):
        v = 0
        for j in range(8):
            v |= bits[i * 8 + j] << j
        raw.append(v)
    data = bytes(raw[:-1])
    check = raw[-1]
    check_ok = (_crc8(data) == check)
    if not check_ok:
        errors.append("check mismatch")
    return {"ok": len(errors) == 0, "data": data, "check_ok": check_ok,
            "errors": errors}


def _decode_p02(waves):
    errors = []
    pulses = _pulse_durations(waves, "R", 0)
    if not pulses:
        return {"ok": False, "data": b"", "check_ok": False,
                "errors": ["no pulses"]}
    if abs(pulses[0][1] - 400) > 100:
        errors.append("start pulse not 400")
    bits = []
    ended = False
    for st, dur in pulses[1:]:
        if dur > 800:
            ended = True
            break
        if dur < 300:
            bits.append(0)
        else:
            bits.append(1)
    if not ended:
        errors.append("no end")
    if len(bits) % 8 != 0 or len(bits) < 8:
        errors.append("bit count bad")
        return {"ok": False, "data": b"", "check_ok": False, "errors": errors}
    nbytes = len(bits) // 8
    raw = bytearray()
    for i in range(nbytes):
        v = 0
        for j in range(8):
            v |= bits[i * 8 + j] << j
        raw.append(v)
    data = bytes(raw[:-1])
    check = raw[-1]
    check_ok = (_fletcher8(data) == check)
    if not check_ok:
        errors.append("check mismatch")
    return {"ok": len(errors) == 0, "data": data, "check_ok": check_ok,
            "errors": errors}


def _decode_p03(waves):
    errors = []
    req_pulses = _pulse_durations(waves, "REQ", 0)
    if not req_pulses:
        return {"ok": False, "data": b"", "check_ok": False,
                "errors": ["no REQ pulses"]}
    if abs(req_pulses[0][1] - 400) > 100:
        errors.append("start pulse not 400")
    bits = []
    end_pulse = None
    for st, dur in req_pulses[1:]:
        if dur > 500:
            end_pulse = (st, dur)
            break
        bits.append(_level_at(waves, "DAT", st))
    if end_pulse is None:
        errors.append("no end")
        return {"ok": False, "data": b"", "check_ok": False, "errors": errors}
    if len(bits) % 8 != 0 or len(bits) < 8:
        errors.append("bit count bad")
        return {"ok": False, "data": b"", "check_ok": False, "errors": errors}
    nbytes = len(bits) // 8
    raw = bytearray()
    for i in range(nbytes):
        v = 0
        for j in range(8):
            v |= bits[i * 8 + j] << j
        raw.append(v)
    if len(raw) < 2:
        return {"ok": False, "data": b"", "check_ok": False,
                "errors": errors + ["too short"]}
    count = raw[0]
    if count < 1 or count > 16:
        errors.append("bad count")
        return {"ok": False, "data": b"", "check_ok": False, "errors": errors}
    if len(raw) != count + 2:
        errors.append("byte count mismatch")
        return {"ok": False, "data": b"", "check_ok": False, "errors": errors}
    data = bytes(raw[1:1 + count])
    check = raw[-1]
    check_ok = (_xor8(bytes([count]) + data) == check)
    if not check_ok:
        errors.append("check mismatch")
    return {"ok": len(errors) == 0, "data": data, "check_ok": check_ok,
            "errors": errors}


def _decode_p04(waves):
    errors = []
    edges = []
    for name in ("A", "B"):
        for t, l in waves[name]["edges"]:
            edges.append((t, name))
    edges.sort(key=lambda x: x[0])
    groups = []
    i = 0
    while i < len(edges):
        t = edges[i][0]
        wires = [edges[i][1]]
        j = i + 1
        while j < len(edges) and edges[j][0] == t:
            wires.append(edges[j][1])
            j += 1
        groups.append((t, wires))
        i = j

    def s_ab(a, b):
        if a == 0 and b == 0: return 0
        if a == 0 and b == 1: return 1
        if a == 1 and b == 1: return 2
        return 3

    state = s_ab(waves["A"]["initial"], waves["B"]["initial"])
    bits = []
    seen_start = False
    ended = False
    for t, wires in groups:
        a = _level_at(waves, "A", t)
        b = _level_at(waves, "B", t)
        ns = s_ab(a, b)
        if len(wires) == 2:
            if ns == 2 and not seen_start:
                seen_start = True
            elif ns == 0 and seen_start:
                ended = True
                break
            else:
                errors.append("unexpected dual transition at %d" % t)
        elif len(wires) == 1:
            if not seen_start:
                state = ns
                continue
            diff = (ns - state) % 4
            if diff == 1:
                bits.append(0)
            elif diff == 3:
                bits.append(1)
            else:
                errors.append("bad transition %d->%d at %d" % (state, ns, t))
        state = ns
    if not seen_start:
        errors.append("no start")
    if not ended:
        errors.append("no end")
    if len(bits) % 8 != 0 or len(bits) < 8:
        errors.append("bit count bad")
        return {"ok": False, "data": b"", "check_ok": False, "errors": errors}
    nbytes = len(bits) // 8
    raw = bytearray()
    for i in range(nbytes):
        v = 0
        for j in range(8):
            v |= bits[i * 8 + j] << j
        raw.append(v)
    data = bytes(raw[:-1])
    check = raw[-1]
    check_ok = (_crc8(data) == check)
    if not check_ok:
        errors.append("check mismatch")
    return {"ok": len(errors) == 0, "data": data, "check_ok": check_ok,
            "errors": errors}


def _decode_p05(waves):
    errors = []
    pulses = _pulse_durations(waves, "R", 0)
    if not pulses:
        return {"ok": False, "data": b"", "check_ok": False,
                "errors": ["no pulses"]}
    start_t, start_dur = pulses[0]
    if abs(start_dur - 800) > 200:
        errors.append("start not 800")
    scale_est = start_dur / 800.0
    if scale_est < 0.5:
        scale_est = 1.0
    all_edges = sorted([t for t, l in waves["R"]["edges"]])
    if not all_edges:
        return {"ok": False, "data": b"", "check_ok": False,
                "errors": ["no edges"]}
    last_edge = max(all_edges)
    window_start = start_t + start_dur + 200.0 * scale_est
    win_size = 1600.0 * scale_est
    bits = []
    t = window_start
    guard = 0
    while t <= last_edge + 100:
        guard += 1
        if guard > 1000:
            errors.append("loop guard")
            break
        end_w = t + win_size
        cnt = sum(1 for et in all_edges if t < et < end_w)
        if cnt >= 6:
            bits.append(0)
        elif cnt <= 4:
            bits.append(1)
        else:
            errors.append("ambiguous window at %d" % t)
        t = end_w
    if len(bits) % 8 != 0 or len(bits) < 8:
        errors.append("bit count bad")
        return {"ok": False, "data": b"", "check_ok": False, "errors": errors}
    nbytes = len(bits) // 8
    raw = bytearray()
    for i in range(nbytes):
        v = 0
        for j in range(8):
            v |= bits[i * 8 + j] << j
        raw.append(v)
    data = bytes(raw[:-1])
    check = raw[-1]
    check_ok = (_crc8(data) == check)
    if not check_ok:
        errors.append("check mismatch")
    return {"ok": len(errors) == 0, "data": data, "check_ok": check_ok,
            "errors": errors}
