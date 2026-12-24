"""The simulated chip. The host side is the repo's own board driver (driver/protoemu.py), unchanged."""
import ctypes, os, sys
LAB = os.environ.get("LAB_B") or sys.exit("set LAB_B to a checkout of lab-b")
sys.path[:0] = [LAB + "/asm", LAB + "/driver"]
import pasm, protoemu
L = ctypes.CDLL(os.environ.get("CHIP_LIB", "/tmp/inv_sim2/libchip.so"))
V, U64, I = ctypes.c_void_p, ctypes.c_uint64, ctypes.c_int
for name, res, args in (("new", V, [ctypes.c_char_p]), ("free", None, [V]), ("time", U64, [V]), ("clash", U64, [V]), ("used", ctypes.c_uint32, [V]),
                        ("partner", None, [V, I, V, V, ctypes.c_double]), ("partner_left", I, [V]), ("event", None, [V, U64, I, I]), ("run", U64, [V, U64, I]), ("xfer", None, [V, V, V, I]), ("log", U64, [V, V, U64]), ("own", U64, [V, V, U64]), ("pair", None, [V, V, I, V, V, ctypes.c_double, ctypes.c_double, ctypes.c_double])):
    f = getattr(L, "chip_" + name); f.restype, f.argtypes = res, args


class Chip:
    """Wires: 0-7 the uio pads (pull-ups), 8-11 ui_in[4..7] (inputs only), 12-15 uo_out[4..7] (outputs only)."""
    def __init__(s, clock_hz, dump=None):
        s.p, s.hz, s.drv, s.val = L.chip_new(dump.encode() if dump else None), clock_hz, 0, 0
        s.d = protoemu.ProtoEmu(s)              # s has set() and xfer(), which is all the driver needs
        s.d.check_id()
    def close(s): L.chip_free(s.p)
    def set(s, **_): pass
    def xfer(s, data):
        a = (ctypes.c_uint8 * len(data))(*data); b = (ctypes.c_uint8 * len(data))()
        L.chip_xfer(s.p, a, b, len(data)); return list(b)
    @property
    def t(s): return L.chip_time(s.p)
    @property
    def clash(s): return L.chip_clash(s.p)
    @property
    def used(s): return L.chip_used(s.p)
    def run(s, n, stop=False): return L.chip_run(s.p, n, int(stop))
    def drive(s, clock, levels):
        """From this clock on the outside drives {wire: 0, 1 or None (let go)}. Clocks must not go back."""
        for w, x in levels.items():
            s.drv = s.drv & ~(1 << w) | ((x is not None) << w); s.val = s.val & ~(1 << w) | (int(bool(x)) << w)
        L.chip_event(s.p, clock, s.drv, s.val)
    def partner(s, table, lead):
        """The other side, reacting. table: [(mine, ref, mask, pad, val, visible, dt, jitter)], times in clocks."""
        k = [int(x) for r in table for x in r[:6]]; d = [float(x) for r in table for x in r[6:]]
        L.chip_partner(s.p, len(table), (I * len(k))(*k), (ctypes.c_double * len(d))(*d), lead)
    def left(s): return L.chip_partner_left(s.p)
    def log(s):
        n = L.chip_log(s.p, None, 0); a = (U64 * n)(); L.chip_log(s.p, a, n)
        return [(v >> 16, v & 0xFFFF) for v in a]
    def own(s):
        """Which pads this chip drives, and to what: [(clock, drive mask, levels)]."""
        n = L.chip_own(s.p, None, 0); a = (U64 * n)(); L.chip_own(s.p, a, n)
        return [(v >> 16, v & 255, v >> 8 & 255) for v in a]
    def pair(s, o, mine, theirs, pa, pb, phase=0.0):
        """Wires pad mine[i] of this chip to pad theirs[i] of the other; pa, pb = the clock periods."""
        B = ctypes.c_uint8 * len(mine); L.chip_pair(s.p, o.p, len(mine), B(*mine), B(*theirs), pa, pb, phase)
    def setup(s, engines, where):
        """engines: the list from setup.json. Assembles, loads (one image per memory) and configures."""
        img = {0: {}, 1: {}}; todo = []
        for e in engines:
            base = e.get("base", 0); pr = pasm.assemble_file(os.path.join(where, e["file"]), base)
            if base + len(pr.rows) > 256: raise SystemExit("program does not fit: %d rows" % (base + len(pr.rows)))
            for i, w in enumerate(pr.rows):
                if img[e["engine"] // 2].setdefault(base + i, w) != w: raise SystemExit("two programs share row %d" % (base + i))
            todo.append((e, pr, base))
        for m in (0, 1):
            if img[m]:
                s.d.write_regs(0x7F, [1 << m]); r = img[m]
                for a in sorted(r): s.d.write_rows(a, [r[a]])
        for e, pr, base in todo:                # "entry" is a label of the program
            p = [e.get(k, pr.periods.get(k.upper(), 1)) for k in ("p0", "p1", "p2")]; role = e["role"]
            s.d.config(e["engine"], role, *p, od=sum(1 << i for i, x in enumerate(pr.opendrain) if x), inv=e.get("inv", 0),
                       lsb_first=int(pr.lsb_first), errvec=pr.role_errvec.get(role, pr.errvec) + base, entry=pr.labels[e["entry"]],
                       wdt=e.get("wdt", 0), pin_mode=e.get("pin_mode", 0), lane_offset=e.get("lane_offset", 0), nrzi=e.get("line_code", 0))
        return sum(len(v) for v in img.values())
