# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""On-board assembler: the protoemu assembly language turned into rows on the RP2350.

The same language and the same rows as asm/pasm.py (the PC assembler, which stays the
reference); test/test.py checks that both give identical results for every program in
asm/programs. Written for MicroPython: no re, no dataclasses, no typing.

    import pasm_mp, protoemu
    prog = pasm_mp.assemble_file("uart.pasm")      # or pasm_mp.assemble(text)
    pe.load(prog, 0)                               # the driver's normal load()
    pe.setup_engine(0, prog, 0, "A", 520)

assemble() returns the same dict as an entry of programs.PROGRAMS (rows, od, lsb,
errvec, role_errvec, lanes, periods), so everything in the driver takes it unchanged.
"""

# lane ops, parties, edges, observer modes, FIFO and control codes (asm/isa.py)
OPS = {"-": 0, "0": 1, "1": 2, "D": 3}
PARTY = {"A": 0, "B": 1}
EDGES = {"rise": 1, "fall": 2, "any": 3}
OMODE = {"edge": 0, "full": 1, "half": 2, "track": 3}
TSEL = {"P0": 0, "P1": 1, "P2": 2, "1": 3}
FIFO = {"ld.A": 1, "ld.B": 2, "st.A": 3, "st.B": 4}
K_JMP, K_JNZ0, K_LDC0, K_JF, K_JNF, K_HALT, K_PARO, K_PARE = 1, 2, 4, 6, 7, 8, 9, 10
FLAGS = ("shift", "soft", "frame", "nowdt", "rb", "crc", "crcout", "crcclr", "crcchk", "sta")
CTLS = ("jmp", "jnz", "ldc", "jf", "jnf", "halt", "parodd", "pareven")
# row fields: name -> (lsb, width), as asm/isa.py FIELDS
FIELDS = (("lanes", 0, 12), ("shift", 12, 1), ("sync_lane", 13, 2), ("sync_edge", 15, 2),
          ("towner", 17, 1), ("tsel", 18, 2), ("omode", 20, 2), ("fifo", 22, 3),
          ("soft", 25, 1), ("frame", 26, 1), ("ctl", 27, 4), ("target", 31, 8),
          ("nowdt", 39, 1), ("rb", 40, 1), ("crc", 41, 1), ("crcout", 42, 1),
          ("crcclr", 43, 1), ("crcchk", 44, 1), ("sta", 45, 1))


class AsmError(Exception):
    pass


def _is_word(s):
    if not s:
        return False
    for c in s:
        if not (c.isalpha() or c.isdigit() or c == "_"):
            return False
    return True


def _is_ident(s):
    return _is_word(s) and (s[0].isalpha() or s[0] == "_")


def _int(s):
    t = s.lower()
    neg = t.startswith("-")
    if neg:
        t = t[1:]
    if t.startswith("0x"):
        v = int(t[2:], 16)
    elif t.startswith("0b"):
        v = int(t[2:], 2)
    elif t.startswith("0o"):
        v = int(t[2:], 8)
    else:
        if not t.isdigit() or (len(t) > 1 and t[0] == "0"):
            raise ValueError(s)
        v = int(t)
    return -v if neg else v


def _new_row():
    return {"ops": [0, 0, 0, 0], "own": [0, 0, 0, 0], "shift": 0, "sync_lane": 0,
            "sync_edge": 0, "towner": 0, "tsel": 3, "omode": 0, "fifo": 0, "soft": 0,
            "frame": 0, "ctl": 0, "target": 0, "nowdt": 0, "rb": 0, "crc": 0, "crcout": 0,
            "crcclr": 0, "crcchk": 0, "sta": 0}


def _encode(r):
    lanes = 0
    for i in range(4):
        lanes |= ((r["ops"][i] & 3) | ((r["own"][i] & 1) << 2)) << (3 * i)
    w = 0
    for name, lsb, width in FIELDS:
        v = lanes if name == "lanes" else r[name]
        if v < 0 or v >= (1 << width):
            raise AsmError("field %s out of range" % name)
        w |= v << lsb
    return w


def _lane_item(it):
    """'name=op@party' -> (name, op, party); 'name=-' -> (name, None, None); else None."""
    eq = it.find("=")
    if eq <= 0 or not _is_word(it[:eq]):
        return None
    name, rest = it[:eq], it[eq + 1:]
    if rest == "-":
        return (name, None, None)
    if len(rest) == 3 and rest[0] in "-01D" and rest[1] == "@" and rest[2] in "AB":
        return (name, rest[0], rest[2])
    return None


def assemble(text, base=0):
    lanes = ["L0", "L1", "L2", "L3"]
    od = [False] * 4
    lsb = False
    periods = {}
    errvec_label = None
    role_errvec = {}
    parsed = []
    labels = {}
    ln = 0
    for raw in text.split("\n"):
        ln += 1
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        if line.startswith("."):
            t = line.split()
            d = t[0]
            if d == ".lanes":
                names = t[1:]
                if len(names) > 4:
                    raise AsmError("line %d: at most 4 lanes" % ln)
                lanes = names + ["L%d" % i for i in range(len(names), 4)]
            elif d == ".opendrain":
                for n in t[1:]:
                    if n not in lanes:
                        raise AsmError("line %d: unknown lane %s" % (ln, n))
                    od[lanes.index(n)] = True
            elif d == ".bitorder":
                lsb = t[1] == "lsb"
            elif d == ".period":
                periods[t[1]] = int(t[2])
            elif d == ".errvec":
                errvec_label = t[1]
            elif d.startswith(".errvec."):
                role_errvec[d.split(".")[2]] = t[1]
            else:
                raise AsmError("line %d: unknown directive %s" % (ln, d))
            continue
        c = line.find(":")
        if c > 0 and _is_ident(line[:c]):
            label, line = line[:c], line[c + 1:].strip()
            if label in labels:
                raise AsmError("line %d: duplicate label %s" % (ln, label))
            labels[label] = base + len(parsed)
        if not line:
            raise AsmError("line %d: label without a row" % ln)
        parsed.append((ln, line.replace(", ", ",").split()))
    if len(parsed) + base > 256:
        raise AsmError("program exceeds 256 rows")

    def target(ln, s):
        if s in labels:
            return labels[s]
        try:
            v = _int(s)
        except ValueError:
            raise AsmError("line %d: unknown label %s" % (ln, s))
        if not 0 <= v < 256:
            raise AsmError("line %d: value out of range %s" % (ln, s))
        return v

    rows = []
    for ln, items in parsed:
        r = _new_row()
        ctl_seen = False
        i = 0
        while i < len(items):
            it = items[i]
            lane = _lane_item(it)
            if lane:
                name, op, party = lane
                if name not in lanes:
                    raise AsmError("line %d: unknown lane %s" % (ln, name))
                k = lanes.index(name)
                if op is not None:
                    r["ops"][k] = OPS[op]
                    r["own"][k] = PARTY[party]
            elif it in FLAGS:
                r[it] = 1
            elif it.startswith("sync="):
                ln_e = it[5:].split(":", 1)
                if len(ln_e) != 2 or ln_e[0] not in lanes or ln_e[1] not in EDGES:
                    raise AsmError("line %d: bad sync %s" % (ln, it))
                r["sync_lane"], r["sync_edge"] = lanes.index(ln_e[0]), EDGES[ln_e[1]]
            elif it.startswith("by="):
                if it[3:] not in PARTY:
                    raise AsmError("line %d: bad timing owner %s" % (ln, it))
                r["towner"] = PARTY[it[3:]]
            elif it.startswith("t="):
                if it[2:] not in TSEL:
                    raise AsmError("line %d: bad period %s" % (ln, it))
                r["tsel"] = TSEL[it[2:]]
            elif it.startswith("obs="):
                if it[4:] not in OMODE:
                    raise AsmError("line %d: bad observer mode %s" % (ln, it))
                r["omode"] = OMODE[it[4:]]
            elif it in FIFO:
                if r["fifo"]:
                    raise AsmError("line %d: one FIFO op per row" % ln)
                r["fifo"] = FIFO[it]
            elif it in CTLS:
                if ctl_seen:
                    raise AsmError("line %d: one control op per row" % ln)
                ctl_seen = True
                if it == "halt":
                    r["ctl"] = K_HALT
                elif it in ("parodd", "pareven"):
                    r["ctl"] = K_PARO if it == "parodd" else K_PARE
                else:
                    i += 1
                    if i >= len(items):
                        raise AsmError("line %d: %s needs an argument" % (ln, it))
                    arg = items[i]
                    if it in ("jnz", "ldc"):
                        parts = arg.split(",", 1)
                        if parts[0] not in ("c0", "c1") or len(parts) != 2:
                            raise AsmError("line %d: counter must be c0/c1" % ln)
                        r["ctl"] = (K_JNZ0 if it == "jnz" else K_LDC0) + int(parts[0][1])
                        r["target"] = target(ln, parts[1])
                    else:
                        r["ctl"] = {"jmp": K_JMP, "jf": K_JF, "jnf": K_JNF}[it]
                        r["target"] = target(ln, arg)
            else:
                raise AsmError("line %d: cannot parse '%s'" % (ln, it))
            i += 1
        if r["shift"] and 3 not in r["ops"]:
            raise AsmError("line %d: shift without a D lane" % ln)
        rows.append(_encode(r))
    for lab in [errvec_label] + list(role_errvec.values()):
        if lab is not None and lab not in labels:
            raise AsmError("unknown error-vector label %s" % lab)
    ev = labels[errvec_label] - base if errvec_label else 0
    rev = {}
    for k in sorted(role_errvec):
        rev[k] = labels[role_errvec[k]] - base
    per = {}
    for k in sorted(periods):
        per[k] = periods[k]
    return {"rows": rows, "od": sum(1 << i for i in range(4) if od[i]), "lsb": 1 if lsb else 0,
            "errvec": ev, "role_errvec": rev, "lanes": lanes, "periods": per}


def assemble_file(path, base=0):
    with open(path) as f:
        return assemble(f.read(), base)
