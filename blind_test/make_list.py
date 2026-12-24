#!/usr/bin/env python3
"""Writes LIST1.tsv and LIST2.tsv from the two installed packages. Every entry of both catalogues is in, also the ones that are out.
   python3 -I make_list.py            needs: apt install sigrok-cli rtl-433 (Ubuntu 24.04)"""
import importlib, os, re, subprocess, sys, types, warnings
warnings.filterwarnings("ignore"); sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); D = "/usr/share/libsigrokdecode/decoders"
sr = types.ModuleType("sigrokdecode"); sr.Decoder = type("Decoder", (), {}); sr.SRD_CONF_SAMPLERATE = 10000
sr.OUTPUT_ANN, sr.OUTPUT_PYTHON, sr.OUTPUT_BINARY, sr.OUTPUT_META = range(4); sys.modules["sigrokdecode"] = sr; sys.path.insert(0, D)

TOOL = "measures or filters a signal, is not a protocol"
RUN = "the repo already runs it, so it can't be blind"
OUT = {**{k: TOOL for k in "counter guess_bitrate jitter timing signature i2cdemux i2cfilter ook_vis".split()},
       **{k: RUN for k in "uart i2c spi ps2 usb_signalling usb_packet".split()},
       "gpib": "16 wires, the chip reaches 12 at most", "ieee488": "the same bus as gpib (16 wires); its serial form is listed as iec",
       "mcs48": "14 wires, the chip reaches 12 at most", "z80": "28 bus wires (8 data, 16 address, 4 control), the chip reaches 12 at most"}
CAP = {"ac97": "clock fixed at 12.288 MHz, 41 ns a level; the chip needs 50 ns", "lpc": "clock fixed at 33 MHz, 15 ns a level; the chip needs 50 ns"}
SIMPLE = "graycode parallel pwm seven_segment stepper_motor".split()          # bare signals, with no message of their own
WIRES = {"ac97": 5, "graycode": 2, "parallel": 9, "sdcard_sd": 6, "microwire": 4, "tlc5620": 4, "usb_power_delivery": 1}   # else sigrok's required ones
UNDER = {"uart": 1, "i2c": 2, "spi": 4, "jtag": 4, "mdio": 2, "microwire": 4, "onewire_link": 1, "onewire_network": 1, "ook": 1, "usb_packet": 2, "usb_signalling": 2}
rows = []
for d in sorted(os.listdir(D)):
    if d == "common": continue
    c = importlib.import_module(d).Decoder; own = c.inputs == ["logic"]
    group = "message" if not own else "simple" if d in SIMPLE else "signal"
    w = WIRES.get(d) or (len(getattr(c, "channels", ())) if own else UNDER[c.inputs[0]])
    if d in OUT: group, state, why = "-", "out", OUT[d]
    else: state, why = ("slow only", CAP[d]) if d in CAP else ("in", "")
    if d not in OUT and w > 12: raise SystemExit("no reason given for " + d)
    rows.append((d, c.longname, group, "" if own else c.inputs[0], str(w) if d not in OUT else "", state, why))
with open(HERE + "/LIST1.tsv", "w") as f:
    f.write("id\tname\tgroup\truns on\twires\tstate\treason\n" + "".join("\t".join(r) + "\n" for r in rows))
txt = subprocess.run(["rtl_433", "-R", "help"], capture_output=True, text=True); n2 = 0
with open(HERE + "/LIST2.tsv", "w") as f:
    f.write("id\tname\tswitched off by default\n")
    for m in re.finditer(r"^\s*\[(\d+)\](\*?)\s+(.*?)\s*$", txt.stdout + txt.stderr, re.M): f.write("r%s\t%s\t%s\n" % (m[1], m[3], "yes" if m[2] else "")); n2 += 1
def n(**k): return sum(all(r[{"group": 2, "state": 5}[a]] == b for a, b in k.items()) for r in rows)
print("list 1: %d entries, %d out, %d fit" % (len(rows), n(state="out"), len(rows) - n(state="out")))
for r in sorted({r[6] for r in rows if r[5] == "out"}): print("   out:", sum(x[6] == r for x in rows), r)
for g in ("signal", "simple", "message"): print("   %-8s %d (of these slow only: %d)" % (g, n(group=g), n(group=g, state="slow only")))
print("list 2: %d entries" % n2)
