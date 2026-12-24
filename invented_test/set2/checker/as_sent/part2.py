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
    if pid in ("P02", "P10"):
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
