# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Check usb_ls and usb_token for every packet there is: 16,777,216 each (3 free bytes).

    python3 crosscheck/usb_packets/check.py                 # both programs, all packets
    python3 crosscheck/usb_packets/check.py usb_ls          # one of them
    python3 crosscheck/usb_packets/check.py --controls      # can it fail?

This is the `pair` check of formal/prove_program.py, for the two programs that take the solver hours
to days. It takes the harness that prove_program.py writes, with the same assertions, turns it into
a list of gates with yosys, and runs that list for every packet instead of solving it (allpackets.cc).

Needs yosys (the OSS CAD Suite has it) and g++; --controls also needs Icarus Verilog. Everything is
written to a temporary folder. Exit code 0 only if everything came out as it should.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "formal"))
import prove_program                                                 # noqa: E402

RTL = [os.path.join(ROOT, "src", "protoemu_%s.v" % f) for f in ("engine", "cluster", "hcore")]
SYNC = 0x80                    # byte 0 of every packet: the USB sync pattern, fixed in the harness too
FREE_BITS = 24

# The only changes to the harness. The solver's "any constant" bytes become an input that is held for
# the whole run, and what the harness assumes (P0 = P1 = P2 = 4, byte 0 = SYNC) is put in as a value.
EDITS = [
    ("module fv_prog (input wire clk);", "module fv_prog (input wire clk, input wire [31:0] xa);"),
    ("(* anyconst *) wire [15:0] P0, P1, P2;", "wire [15:0] P0 = 16'd4, P1 = 16'd4, P2 = 16'd4;"),
    ("always @* assume (P0 >= 16'd4 && P0 <= 16'd4);", ""),
    ("always @* assume (P1 == P0);", ""),
    ("always @* assume (P2 == P0);", ""),
    ("(* anyconst *) wire [8*NA-1:0] xa;", ""),
    ("(* anyconst *) wire [8*NB-1:0] xb;", "wire [8*NB-1:0] xb = 0;"),
    ("always @* assume (xa[0 +: 8] == 8'h80);", ""),
]


def replace_once(text, old, new):
    if text.count(old) != 1:
        sys.exit("the harness has changed: %r is there %d times" % (old, text.count(old)))
    return text.replace(old, new)


def harness(name, work, change=None, wipe_row=None):
    """Write the harness of one program into its own folder; returns (folder, clocks)."""
    info = prove_program.analyse(os.path.join(ROOT, "asm", "programs", name + ".pasm"))
    folder, meta = prove_program.write(info, tempfile.mkdtemp(prefix=name + "_", dir=work))
    if (meta["na"], meta["nb"], meta["roles"]) != (4, 0, ["A", "B", "MON"]):
        sys.exit("%s: this check is for programs that send 4 bytes from A" % name)
    path = os.path.join(folder, "fv_prog.v")
    with open(path) as f:
        text = f.read()
    for old, new in EDITS + ([change] if change else []):
        text = replace_once(text, old, new)
    if "assume" in text or "anyconst" in re.sub(r"`ifdef FREE.*?`else", "", text, flags=re.S):
        sys.exit("%s: the harness has an assumption this check doesn't know" % name)
    with open(path, "w") as f:
        f.write(text)
    if wipe_row is not None:
        with open(os.path.join(folder, "prog.mem")) as f:
            rows = f.read().split()
        rows[wipe_row] = "0" * 12
        with open(os.path.join(folder, "prog.mem"), "w") as f:
            f.write("\n".join(rows) + "\n")
    return folder, int(info["settings"]["depth"])


def gates(folder):
    """The harness and the chip's Verilog as one and-inverter graph. The steps up to `setundef` are
    those of the solver's own script (prog.sby)."""
    script = "; ".join(["read_verilog -formal " + " ".join('"%s"' % f for f in RTL),
                        "read_verilog -formal fv_prog.v", "prep -flatten -top fv_prog", "async2sync",
                        "dffunmap", "memory_map", "opt_clean", "techmap", "opt -fast", "setundef -zero",
                        "delete -output", "dffunmap", "aigmap", "opt_clean",
                        "write_aiger -ascii -I -B -map graph.map graph.aag"])
    r = subprocess.run(["yosys", "-q", "-p", script], cwd=folder, capture_output=True, text=True)
    if r.returncode:
        sys.exit("yosys failed:\n" + r.stdout[-2000:] + r.stderr[-2000:])


def run(simulator, folder, clocks, jobs, packets=None):
    """Returns (packets that break an assertion, everything printed)."""
    command = [simulator, "graph.aag", "graph.map", str(clocks), str(SYNC), str(FREE_BITS), str(jobs)]
    if packets:
        command += [str(packets), "list"]
    r = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    if r.returncode not in (0, 1):
        sys.exit(r.stderr)
    if "for every packet" in r.stdout:
        return packets or 1 << FREE_BITS, r.stdout
    return int(re.search(r": (\d+) break", r.stdout).group(1)), r.stdout


def full(names, simulator, work, jobs):
    failed = 0
    for name in names:
        folder, clocks = harness(name, work)
        gates(folder)
        print("%s: running every packet ..." % name, flush=True)
        broken, text = run(simulator, folder, clocks, jobs)
        print("  " + text.strip().replace("\n", "\n  "))
        print("%s: %s" % (name, "FAIL" if broken else "PASS"), flush=True)
        failed += bool(broken)
    return failed


def controls(simulator, work, jobs):
    """Break something on purpose, on 512 packets, and see that the check notices."""
    late = "DONE_BY = %d;"
    cases = [("usb_ls, nothing broken", "usb_ls", {}, 0),
             ("usb_token, nothing broken", "usb_token", {}, 0),
             ("usb_ls, deadline far too early", "usb_ls", {"change": (late % 370, late % 150)}, 512),
             ("usb_token, deadline far too early", "usb_token", {"change": (late % 470, late % 150)}, 512),
             ("usb_ls, deadline a little early", "usb_ls", {"change": (late % 370, late % 180)}, None),
             ("usb_ls, one engine's lane not NRZI", "usb_ls",
              {"change": (".nrzi(16'h3333)", ".nrzi(16'h3332)")}, 512),
             ("usb_ls, the data row wiped", "usb_ls", {"wipe_row": 6}, None)]

    def try_case(case):
        what, name, how, expected = case
        folder, clocks = harness(name, work, **how)
        gates(folder)
        broken, text = run(simulator, folder, clocks, 1, packets=512)
        replay = os.path.join(folder, "replay")
        subprocess.run(["iverilog", "-g2012", "-s", "replay", "-Preplay.CLOCKS=%d" % clocks,
                        "-o", replay, os.path.join(HERE, "replay.v"), "fv_prog.v"] + RTL, cwd=folder, check=True)
        out = subprocess.run(["vvp", "-n", replay], cwd=folder, capture_output=True, text=True).stdout
        mine, icarus = (set(re.findall(r"broken: (\w+)", s)) for s in (text, out))
        same = len(icarus) == 512 if "for every packet" in text else mine == icarus
        ok = same and (broken == expected if expected is not None else 0 < broken <= 512)
        return ok, "%-36s %3d of 512 fail here, %3d in Icarus Verilog, %s%s" % (
            what, broken, len(icarus), "the same packets" if same else "NOT the same packets",
            "" if ok else "   <-- WRONG")

    wrong = 0
    with ThreadPoolExecutor(jobs) as pool:
        for ok, line in pool.map(try_case, cases):
            wrong += not ok
            print(line, flush=True)
    print("controls: %s" % ("%d wrong" % wrong if wrong else "all as they should be"))
    return wrong


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("programs", nargs="*", metavar="usb_ls|usb_token")
    p.add_argument("--controls", action="store_true", help="break the harness on purpose instead")
    p.add_argument("--jobs", type=int, default=os.cpu_count())
    a = p.parse_args()
    if set(a.programs) - {"usb_ls", "usb_token"}:
        p.error("only usb_ls and usb_token")
    with tempfile.TemporaryDirectory(prefix="usb_packets_") as work:
        simulator = os.path.join(work, "allpackets")
        subprocess.run(["g++", "-O3", "-march=native", "-std=c++17", "-Wno-psabi", "-pthread",
                        os.path.join(HERE, "allpackets.cc"), "-o", simulator], check=True)
        if a.controls:
            bad = controls(simulator, work, a.jobs)
        else:
            bad = full(a.programs or ["usb_ls", "usb_token"], simulator, work, a.jobs)
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
