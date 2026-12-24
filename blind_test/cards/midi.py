"""MIDI 1.0 on its serial cable, 31250 baud 8N1: one message is one MIDI message (a note, a controller, a program change, a system exclusive message ...), or a chord of 2 or 3 notes that share one status byte.

Documents: MIDI 1.0 Detailed Specification, from general knowledge: 31.25 kbaud +-1 %, start bit, 8 data bits, stop bit, the messages, running status. The message formats are also in sigrok's midi decoder, and the names of notes, controllers
and makers are taken from its table.

WIRE  tx, from the sender's UART; rests at 1. (In the cable a 0 is current through the receiver's opto-coupler; the wire here is the logic level on either side of that.) Driven by the sender only, nothing is ever answered.
BYTES  start bit 0, 8 data bits least significant first, stop bit 1; 32 us a bit, 320 us a byte. Allowed: each level at least 0.98 bits; clocks may differ by 1 %. Bytes may follow each other at once; rests between them are allowed (keep
  them under 1 ms).
MESSAGE  a status byte (80 to FF), then its data bytes (00 to 7F). n = channel - 1, all numbers hex.
    8n key velocity       note off                          9n key velocity   note on; velocity 0 means note off
    An key pressure       pressure on one key               Bn number value   controller 00 to 77, channel mode 78 to 7F
    Cn program            program change                    Dn pressure       pressure on all keys
    En low high           pitch bend, 14 bits, low 7 bits first (middle: 00 40)
    F0 maker data.. F7    system exclusive: maker's number 01 to 7F, or 00 and two more bytes; 1 to 8 data bytes here; F7 ends it
    F1 piece              time code quarter frame, piece = 0nnndddd       F2 low high   song position       F3 number   song select       F6   tune request
    F8 clock, FA start, FB continue, FC stop, FE active sensing, FF reset: one byte alone
  Running status: when channel messages with the same status byte follow each other, the status byte may be left out from the second on. So a chord of 2 or 3 notes is 9n key velocity key velocity (key velocity).
  There is no length and no checksum: the status byte tells how many bytes follow, F7 ends a system exclusive message.

m = [all bytes of the message as they go over the wire]: 1 to 13.
TALK    the chip is the sender (a keyboard).          LISTEN  the chip is the receiver (a synthesizer).
rx = the same bytes, status bytes and F7 included, in order.
    Example: chord C4 E4 on channel 1, velocities 64 and 60: 90 3C 40 40 3C. rx = 90 3C 40 40 3C.
READER  sigrok's uart decoder prints every byte in hex and framing errors, its midi decoder says in words what the message means and complains of bytes that belong to none."""
import importlib.util
ID, WIRES, IDLE = "midi", ["tx"], {"tx": 1}
STACK, SHOW = "uart:tx={tx}:baudrate=31250,midi", "uart=tx-data:tx-warnings,midi"
BIT = 32_000
LIMITS = [("tx", 0, BIT * .98, BIT * 9.2), ("tx", 1, BIT * .98, None)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
def message(rng):
    r = rng.randrange; d = lambda n: [r(128) for _ in range(n)]; k = rng.random(); ch = r(16)
    if k < .25: return [0x90 | ch] + d(2)
    if k < .40: return [0x90 | ch] + d(2 * rng.randint(2, 3))
    if k < .85: s = rng.choice([8, 8, 10, 11, 11, 11, 12, 12, 13, 14, 14]); return [s << 4 | ch] + d(1 if s in (12, 13) else 2)
    if k < .93: return [0xF0] + ([0] + d(2) if r(2) else [rng.randint(1, 127)]) + d(rng.randint(1, 8)) + [0xF7]
    s = rng.choice([0xF1, 0xF2, 0xF3, 0xF6, 0xF8, 0xFA, 0xFB, 0xFC, 0xFE, 0xFF]); return [s] + d({0xF1: 1, 0xF2: 2, 0xF3: 1}.get(s, 0))
def bits(m): return 8 * len(m)
def rx(m): return m
_s = importlib.util.spec_from_file_location("midi_names", "/usr/share/libsigrokdecode/decoders/midi/lists.py"); N = importlib.util.module_from_spec(_s); _s.loader.exec_module(N)       # only names
def words(s, d):
    """What sigrok says of one message: status byte and its data bytes."""
    t = lambda x: N.status_bytes[x][0]
    if s == 0xF0:
        maker, d = (tuple(d[:3]), d[3:-1]) if d[0] == 0 else (tuple(d[:1]), d[1:-1])
        return "%s: for '%s' with payload %s" % (t(s), N.sysex_manufacturer_ids.get(maker, "undefined (%s)" % " ".join("0x%02x" % x for x in maker)), "".join("0x%02x " % x for x in d))
    if s >= 0xF8: return "System Realtime: " + t(s)
    if s > 0xF0:
        g = "System Common: " + t(s)
        if s == 0xF1: n, v = d[0] >> 4, d[0] & 15; return g + " of %s, value 0x%x" % (N.quarter_frame_type[n][0], v) + (" for " + N.smpte_type[v >> 1 & 3] if n == 7 else "")
        return g + (" 0x%02x 0x%02x (%d)" % (d[0], d[1], d[1] << 7 | d[0]) if s == 0xF2 else " number %d" % d[0] if s == 0xF3 else "")
    k, ch = s & 0xF0, (s & 15) + 1; note = lambda n: N.chromatic_notes[n] if ch != 10 else "assuming " + N.percussion_notes.get(n, "undefined"); c = "Channel %d: " % ch
    if k < 0xA0: return c + "%s (note = %d '%s', velocity = %d)" % (t(0x80 if d[1] == 0 else k), d[0], note(d[0]), d[1])
    if k == 0xA0: return c + "%s of %d for note = %d '%s'" % (t(k), d[1], d[0], note(d[0]))
    if k == 0xC0: return c + "%s to %s %d (assuming %s)" % (t(k), "drum kit" if ch == 10 else "instrument", d[0] + 1, (N.drum_kit if ch == 10 else N.gm_instruments).get(d[0] + 1, "undefined"))
    if k == 0xD0: return c + "%s %d" % (t(k), d[0])
    if k == 0xE0: return c + "%s 0x%02x 0x%02x (%d)" % (t(k), d[0], d[1], d[1] << 7 | d[0])
    n, v = d; c += "%s '%s'" % (t(k), N.control_functions[n][0] if n in N.control_functions else "undefined 0x%02x" % n if n < 120 else "undefined"); odd = "(non-standard param value of 0x%02x)" % v
    if n >= 120: return c + " " + ({0: "off", 127: "on"}.get(v, odd) if n == 122 else "(%d channels)" % v if n == 126 and v else "(channels 'basic' through 16)" if n == 126 else odd if v else "")
    return c + (" = " + ("legato" if v > 63 else "normal") if n == 0x44 else " (source note = %d / %s)" % (v, note(v)) if n == 0x54 else " (param = 0x%02x)" % v)
def lines(m):
    step = 2 if m[0] >> 4 == 9 else max(1, len(m) - 1); out = ["%02X" % m[0]]
    if len(m) == 1: return [words(m[0], [])] + out
    for i in range(1, len(m), step):
        d = m[i:i + step]; out += ["%02X" % x for x in d[:-1]] + [words(m[0], d), "%02X" % d[-1]]
    return out
def duration(m): return BIT * (10 * len(m) + 12) + 1_000_000
# ---- the reference signal: not shown to the program writer ----
def reference(m): return [((5 + i) * BIT, {"tx": x}) for i, x in enumerate(x for v in m for x in [0] + [v >> i & 1 for i in range(8)] + [1])]
