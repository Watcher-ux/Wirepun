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

def _encode_p01(data, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["CLK", "DAT"], {"CLK": 0, "DAT": 0})
    per = 400.0 * scale
    half = 200.0 * scale
    check = _crc8(data)
    payload = bytes(data) + bytes([check])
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

def _encode_p02(data, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["R"], {"R": 1})
    check = _fletcher8(data)
    payload = bytes(data) + bytes([check])
    t = 0.0
    # start: 400 low, 200 high
    _add(w, "R", t, 0)
    t += 400.0 * scale
    _add(w, "R", t, 1)
    t += 200.0 * scale
    for by in payload:
        for bit in range(8):
            b = (by >> bit) & 1
            dur = (200.0 if b == 0 else 600.0) * scale
            _add(w, "R", t, 0)
            t += dur
            _add(w, "R", t, 1)
            t += 200.0 * scale
    # end: 1000 low, release high
    _add(w, "R", t, 0)
    t += 1000.0 * scale
    _add(w, "R", t, 1)
    return _apply_jitter(w, jitter, seed)


# ----------------------------------------------------------------------
# P03 encode
# ----------------------------------------------------------------------

def _encode_p03(data, scale=1.0, r=0, s=0, jitter=0, seed=0):
    w = _init_waves(["REQ", "DAT", "ACK"],
                    {"REQ": 1, "DAT": 0, "ACK": 1})
    n = len(data)
    check = _xor8(bytes([n]) + bytes(data))
    payload = bytes([n]) + bytes(data) + bytes([check])
    # start: REQ low 400, high 200
    t = 0.0
    _add(w, "REQ", t, 0)
    t += 400.0 * scale
    _add(w, "REQ", t, 1)
    t += 200.0 * scale
    # bit cycles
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
    # end request, check is correct in encode
    E = t
    _add(w, "DAT", E, 0)
    _add(w, "REQ", E, 0)
    _add(w, "REQ", E + 600.0 * scale, 1)
    _add(w, "ACK", E + r, 0)
    _add(w, "ACK", E + r + 600.0, 1)
    return _apply_jitter(w, jitter, seed)
