# ----------------------------------------------------------------------
# FIXED P01, P02, P03 encoders (take check as 2nd arg)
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
# FIXED _compute_check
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
