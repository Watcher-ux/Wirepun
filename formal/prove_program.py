# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""prove_program.py: a SymbiYosys check of one assembled pasm program on the engine RTL.

    python3 formal/prove_program.py asm/programs/uart.pasm          # check one program
    python3 formal/prove_program.py --all                           # every example program
    python3 formal/prove_program.py asm/programs/uart.pasm --dry    # write files, run nothing

For a program it assembles the source (asm/pasm.py), writes the rows as a memory image and
a harness on the chip's own 4-engine core (src/protoemu_hcore.v, two
blocks of 2 engines, one program image each, fixed fetch turns of 2), and runs three bounded model checks (sby, abc bmc3):

  free   Each running engine (role A, role B, a MON listener) gets its own free pins and
         a free host (FIFO writes and reads at any time, any data). For every input, no
         engine ever drives a lane the program did not declare with .lanes, and the MON
         engine never drives at all.
  pair   A and B share one pulled-up bus (open-drain lanes as the program says), the MON
         engine listens on it, and the host preloads the TX FIFOs (bytes of any value) and
         drains every RX FIFO at once. Checked: no engine raises an error (no mismatch, no
         watchdog timeout, no RX overflow), so the roles agree on the wire and no FIFO
         overruns; the bytes B stores are exactly A's bytes in order, and the bytes A
         stores are exactly B's, nothing more; every transfer has ended by cycle DONE_BY,
         for every byte value and period in range (no stall, no hang); and the
         declared-lanes check again.
  reach  Must FAIL: the transfer does complete inside the depth (so pair is not vacuous).

A TX FIFO can't underrun: `ld` waits for the host (ISA.md section 4). The host here never
reads an empty RX FIFO.

Per-program settings go in comment lines of the program, so the rows don't change:
    ; prove: bytes_a=3 bytes_b=2 p0=4-6 depth=900
Keys: bytes_a, bytes_b (bytes the host preloads; default 1 for a role whose rows load,
else 0), b_from (B stores A's bytes from this index on, default 0), fix_a (fixed values,
e.g. 0:0x80), check_b (compare only B's first N stored bytes; the rest are counted), tail
(B may store more bytes after A has run out: a stream with no framing keeps clocking),
p0, p1, p2 (period ranges lo-hi; p1 and p2 follow p0 unless given), inv
(polarity bits, one hex digit for the 4 lanes), reg15 (NRZI lanes, stuffing, CRC16, as in
the chip's register 15), roles (default A,B,MON; A2 = a second role-A engine), depth,
done_by (default depth - 10), free_depth, skip (a reason: the program is listed, not checked).

Bounded: these are checks of one transfer at short bit times, not proofs for every
period. They are what PLCverif (CERN, model checking of PLC programs) and CoVerIf (checks
of FPGA interface code) do for their own languages: an automatic model check of each
program before it runs.
"""
import argparse
import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "asm"))
import pasm  # noqa: E402
import isa  # noqa: E402

OUT = os.path.join(HERE, "programs")
FL = 1                       # prefetch: FETCH is 1 cycle (a row lasts max(P, need) + 1)


def field(w, name):
    for n, lsb, width in isa.FIELDS:
        if n == name:
            return (w >> lsb) & ((1 << width) - 1)
    raise KeyError(name)


def settings(src):
    s = {}
    for line in src.splitlines():
        m = re.match(r"^\s*;\s*prove:\s*(.*)$", line)
        if m:
            for kv in m.group(1).split():
                k, _, v = kv.partition("=")
                s[k] = v
    return s


def rng(v, default):
    if v is None:
        return default
    lo, _, hi = v.partition("-")
    return int(lo, 0), int(hi or lo, 0)


def analyse(path):
    src = open(path).read()
    prog = pasm.assemble(src)
    st = settings(src)
    fifo = [field(w, "fifo") for w in prog.rows]
    sta = any(field(w, "sta") for w in prog.rows)
    info = {
        "name": os.path.splitext(os.path.basename(path))[0],
        "path": path,
        "prog": prog,
        "settings": st,
        "ld_a": isa.F_LD_A in fifo, "ld_b": isa.F_LD_B in fifo,
        "st_a": isa.F_ST_A in fifo or sta, "st_b": isa.F_ST_B in fifo,
        "declared": [not re.match(r"^L\d$", n) for n in prog.lanes],
    }
    return info


def harness(info, free_depth):
    p = info["prog"]
    st = info["settings"]
    decl = sum(1 << i for i, d in enumerate(info["declared"]) if d)
    od = sum(1 << i for i, o in enumerate(p.opendrain) if o)
    inv = int(st.get("inv", "0"), 16) & 0xF
    reg15 = int(st.get("reg15", "0"), 0)
    lsb = 1 if p.lsb_first else 0
    na = int(st.get("bytes_a", "1" if info["ld_a"] else "0"))
    nb = int(st.get("bytes_b", "1" if info["ld_b"] else "0"))
    bfrom = int(st.get("b_from", "0"))
    p0 = rng(st.get("p0"), (4, 6))
    p1 = rng(st.get("p1"), None)
    p2 = rng(st.get("p2"), None)
    roles = st.get("roles", "A,B,MON").split(",")
    depth = int(st.get("depth", "300"))
    done_by = int(st.get("done_by", str(depth - 10)))
    code = {"A": 0, "A2": 0, "B": 1, "MON": 2}
    run = 0
    role_bits = []
    ev = []
    for e in range(4):
        r = roles[e] if e < len(roles) else None
        if r:
            run |= 1 << e
        rr = code.get(r, 2)
        role_bits.append(rr)
        name = {0: "A", 1: "B", 2: "MON"}[rr]
        ev.append(p.role_errvec.get(name, p.errvec))
    a_idx = roles.index("A") if "A" in roles else None
    b_idx = roles.index("B") if "B" in roles else None
    m_idx = roles.index("MON") if "MON" in roles else None
    fix = {}
    for kv in st.get("fix_a", "").split(","):
        if kv:
            i, _, v = kv.partition(":")
            fix[int(i)] = int(v, 0)
    exp_b = max(0, na - bfrom) if info["st_a"] and b_idx is not None else 0
    exp_a = nb if info["st_b"] and a_idx is not None else 0
    chk_b = int(st.get("check_b", str(exp_b)))

    L = []
    w = L.append
    w("// Generated by formal/prove_program.py from %s: do not edit." % os.path.relpath(info["path"], ROOT))
    w("`default_nettype none")
    w("module fv_prog (input wire clk);")
    w("    localparam NENG = 4;")
    w("    localparam [3:0] DECL = 4'h%x;          // lanes the program declares" % decl)
    w("    localparam [3:0] RUN = 4'h%x;           // engines that run: %s" % (run, ",".join(roles)))
    w("    localparam integer NA = %d, NB = %d, BFROM = %d, EXP_B = %d, EXP_A = %d, CHK_B = %d;" % (
        max(na, 1), max(nb, 1), bfrom, exp_b, exp_a, chk_b))
    w("    localparam integer DONE_BY = %d;             // every transfer has ended by this cycle" % done_by)
    w("    reg [47:0] rom [0:255];")
    w('    initial $readmemh("prog.mem", rom);')
    w("    reg [9:0] step = 0;")
    w("    always @(posedge clk) if (step != 10'h3FF) step <= step + 1'b1;")
    w("    wire rst_n = (step != 0);")
    w("    wire [15:0] prog_addr;                     // hybrid: one image per block, same rows")
    w("    reg [95:0] prog_data = 0;")
    w("    always @(posedge clk) prog_data <= {rom[prog_addr[15:8]], rom[prog_addr[7:0]]};")
    w("    (* anyconst *) wire [15:0] P0, P1, P2;")
    w("    always @* assume (P0 >= 16'd%d && P0 <= 16'd%d);" % p0)
    w("    always @* assume (%s);" % ("P1 == P0" if p1 is None else "P1 >= 16'd%d && P1 <= 16'd%d" % p1))
    w("    always @* assume (%s);" % ("P2 == P0" if p2 is None else "P2 >= 16'd%d && P2 <= 16'd%d" % p2))
    w("    (* anyconst *) wire [8*NA-1:0] xa;       // the bytes A sends, any values")
    w("    (* anyconst *) wire [8*NB-1:0] xb;       // the bytes B sends, any values")
    for i, v in sorted(fix.items()):
        w("    always @* assume (xa[%d +: 8] == 8'h%02x);" % (8 * i, v))
    w("    wire [NENG*4-1:0] lane_val, lane_oe;")
    w("    wire [NENG-1:0] tx_full, rx_empty, err_latched, halted;")
    w("    wire [NENG*8-1:0] rx_data, pc, err_count, valid_count, err_pc;")
    w("    wire [NENG*2-1:0] err_code; wire [NENG*16-1:0] err_tick; wire [NENG*3-1:0] err_lane;")
    w("    wire [7:0] edit_count;")
    w("`ifdef FREE")
    w("    // every engine has its own free pins and a free host")
    w("    (* anyseq *) wire [NENG*4-1:0] lane_in;")
    w("    (* anyseq *) wire [NENG-1:0] tx_wr_f, rx_rd;")
    w("    (* anyseq *) wire [7:0] tx_data;")
    w("    wire [NENG-1:0] tx_wr = tx_wr_f & {4{step >= 10'd1}};")
    w("    wire [NENG-1:0] run = (step >= 10'd2) ? RUN : 4'd0;")
    w("`else")
    w("    // one bus: a lane is low if any running engine drives it low (pull-ups)")
    w("    wire [3:0] bus = (~lane_oe[3:0] | lane_val[3:0]) & (~lane_oe[7:4] | lane_val[7:4]) &")
    w("                     (~lane_oe[11:8] | lane_val[11:8]) & (~lane_oe[15:12] | lane_val[15:12]);")
    w("    wire [NENG*4-1:0] lane_in = {4{bus}};")
    # preload: A's bytes at steps 1..na, B's bytes at na+1..na+nb
    w("    localparam integer PRE = %d;" % (na + nb))
    w("    wire [9:0] k = step - 10'd1;")
    a_e = a_idx if a_idx is not None else 0
    b_e = b_idx if b_idx is not None else 1
    w("    wire wa = (step >= 10'd1) && (k < %d);" % na)
    w("    wire wb = (k >= %d) && (k < %d);" % (na, na + nb))
    w("    wire [NENG-1:0] tx_wr = (wa ? 4'd%d : 4'd0) | (wb ? 4'd%d : 4'd0);" % (1 << a_e, 1 << b_e))
    w("    wire [7:0] tx_data = wa ? xa[k[3:0]*8 +: 8] : xb[(k[3:0] - %d)*8 +: 8];" % na)
    w("    wire [NENG-1:0] run = (step >= PRE + 10'd2) ? RUN : 4'd0;")
    w("    wire [NENG-1:0] rx_rd = ~rx_empty & {4{rst_n}};")
    w("`endif")
    w("    protoemu_hcore #(.DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(1)) cl (")
    w("        .clk(clk), .rst_n(rst_n), .mem_we(2'b0), .mem_waddr(8'd0), .mem_wdata(48'd0),")
    w("        .prog_addr(prog_addr), .prog_data(prog_data), .run(run),")
    w("        .role({2'd%d, 2'd%d, 2'd%d, 2'd%d}), .p0({4{P0}}), .p1({4{P1}}), .p2({4{P2}})," % tuple(reversed(role_bits)))
    w("        .wdt({4{16'd4000}}), .od(16'h%s), .inv(16'h%s), .nrzi(16'h%s), .usbcfg(8'h%02x)," % (
        ("%x" % od) * 4, ("%x" % inv) * 4, ("%x" % (reg15 & 0xF)) * 4,
        ((reg15 >> 4) & 3) * 0x55))
    w("        .lsb_first(4'h%s), .errvec({8'd%d, 8'd%d, 8'd%d, 8'd%d}), .entry(32'd0)," % (
        "f" if lsb else "0", ev[3], ev[2], ev[1], ev[0]))
    w("        .lane_in(lane_in), .lane_val(lane_val), .lane_oe(lane_oe),")
    w("        .bridge(4'd0), .edit_en(1'b0), .edit_m(8'd0), .edit_k(8'd0), .edit_r(8'd0),")
    w("        .edit_clr(1'b0), .edit_count(edit_count),")
    w("        .tx_wr(tx_wr), .tx_data(tx_data), .tx_full(tx_full), .rx_rd(rx_rd), .rx_data(rx_data),")
    w("        .rx_empty(rx_empty), .pc(pc), .err_count(err_count), .valid_count(valid_count),")
    w("        .err_pc(err_pc), .err_latched(err_latched), .halted(halted), .err_code(err_code),")
    w("        .err_tick(err_tick), .err_lane(err_lane));")
    w("    // declared lanes only, every engine; a MON engine never drives")
    w("    genvar e;")
    w("    generate for (e = 0; e < NENG; e = e + 1) begin : g")
    w("        always @* if (rst_n) assert ((lane_oe[e*4 +: 4] & ~DECL) == 4'd0);")
    w("    end endgenerate")
    if m_idx is not None:
        w("    always @* if (rst_n) assert (lane_oe[%d*4 +: 4] == 4'd0);" % m_idx)
    w("`ifndef FREE")
    w("    // per engine: bytes popped so far")
    w("    reg [4:0] nrx [0:NENG-1];")
    w("    generate for (e = 0; e < NENG; e = e + 1) begin : c")
    w("        initial nrx[e] = 0;")
    w("        always @(posedge clk) if (rx_rd[e]) nrx[e] <= nrx[e] + 1'b1;")
    w("    end endgenerate")
    b_e2 = b_idx if b_idx is not None else 1
    w("    wire done = (nrx[%d] >= EXP_B) && (nrx[%d] >= EXP_A);" % (b_e2, a_e))
    w("`ifndef REACH")
    w("    always @* if (rst_n) begin")
    w("        assert ((err_latched & RUN) == 4'd0);          // the roles agree; no RX overflow")
    if exp_b:
        bound = "1'b1" if st.get("tail") else "nrx[%d] < EXP_B" % b_idx
        w("        if (rx_rd[%d]) assert (%s && (nrx[%d] >= CHK_B || rx_data[%d*8 +: 8] == xa[(nrx[%d] + BFROM)*8 +: 8]));" % (b_idx, bound, b_idx, b_idx, b_idx))
    elif b_idx is not None:
        w("        assert (!rx_rd[%d]);                        // B stores nothing" % b_idx)
    if exp_a:
        w("        if (rx_rd[%d]) assert (nrx[%d] < EXP_A && rx_data[%d*8 +: 8] == xb[nrx[%d]*8 +: 8]);" % (a_e, a_e, a_e, a_e))
    elif a_idx is not None:
        w("        assert (!rx_rd[%d]);                        // A stores nothing" % a_e)
    w("        if (step >= DONE_BY) assert (done);          // no stall: every transfer ends in time")
    w("    end")
    w("`else")
    w("    always @* if (rst_n) assert (!done);   // must FAIL: the transfer completes")
    w("`endif")
    w("`endif")
    w("endmodule")
    w("`default_nettype wire")
    sby = """# Generated by formal/prove_program.py: do not edit.
[tasks]
free
pair
reach

[options]
mode bmc
free: depth %d
pair: depth %d
reach: depth %d
reach: expect fail
reach: aigsmt none
multiclock off

[engines]
abc bmc3

[script]
read_verilog -formal protoemu_engine.v protoemu_cluster.v protoemu_hcore.v
free: read_verilog -formal -DFREE fv_prog.v
pair: read_verilog -formal fv_prog.v
reach: read_verilog -formal -DREACH fv_prog.v
prep -top fv_prog
async2sync
memory_map
opt_clean
techmap
opt -fast
setundef -zero

[files]
%s/src/protoemu_engine.v
%s/src/protoemu_cluster.v
%s/src/protoemu_hcore.v
fv_prog.v
prog.mem
""" % (free_depth, int(st.get("depth", "300")), int(st.get("depth", "300")), ROOT, ROOT, ROOT)
    return "\n".join(L) + "\n", sby, {"exp_a": exp_a, "exp_b": exp_b, "na": na, "nb": nb,
                                      "roles": roles}


def write(info, out_root=OUT):
    st = info["settings"]
    d = os.path.join(out_root, info["name"])
    os.makedirs(d, exist_ok=True)
    rows = info["prog"].rows + [0] * (256 - len(info["prog"].rows))
    with open(os.path.join(d, "prog.mem"), "w") as f:
        f.write("".join("%012x\n" % r for r in rows))
    v, sby, meta = harness(info, int(st.get("free_depth", "80")))
    with open(os.path.join(d, "fv_prog.v"), "w") as f:
        f.write(v)
    with open(os.path.join(d, "prog.sby"), "w") as f:
        f.write(sby)
    return d, meta


def run(d, tasks=("free", "pair", "reach"), jobs=None):
    cmd = ["sby", "-f", "prog.sby"] + list(tasks)
    if jobs:
        cmd[1:1] = ["-j", str(jobs)]
    r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
    res = {}
    for t in tasks:
        status = os.path.join(d, "prog_" + t, "status")
        res[t] = open(status).read().split()[0] if os.path.exists(status) else "ERROR"
        log = os.path.join(d, "prog_" + t, "logfile.txt")
        if res[t] == "ERROR" and os.path.exists(log) and "returned FAIL" in open(log).read():
            res[t] = "FAIL"                  # the check failed; only the trace replay broke
    why = ""
    for t in ("free", "pair"):
        log = os.path.join(d, "prog_" + t, "logfile.txt")
        if res.get(t) == "FAIL" and os.path.exists(log):
            m = re.findall(r"failed assertion .*? at (fv_prog\.v:\d+)\S* step (\d+)", open(log).read())
            if m:
                ln = int(m[-1][0].split(":")[1])
                src = open(os.path.join(d, "fv_prog.v")).read().splitlines()[ln - 1].strip()
                why += "%s: step %s: %s\n" % (t, m[-1][1], src)
    return res, why, r.returncode


def verdict(res):
    ok = res.get("free") == "PASS" and res.get("pair") == "PASS" and res.get("reach") == "FAIL"
    return "PASS" if ok else "FAIL"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("programs", nargs="*")
    ap.add_argument("--all", action="store_true", help="every program in asm/programs")
    ap.add_argument("--dry", action="store_true", help="write the files only")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("-j", type=int, default=None, help="sby jobs per program")
    ap.add_argument("--expect-fail", action="store_true",
                    help="deliberately bad programs: succeed only if every one fails")
    a = ap.parse_args()
    paths = a.programs or []
    if a.all:
        paths += sorted(glob.glob(os.path.join(ROOT, "asm", "programs", "*.pasm")))
    if not paths:
        ap.error("give a program, or --all")
    bad = missed = 0
    for p in paths:
        info = analyse(p)
        st = info["settings"]
        if "skip" in st:
            print("%-14s SKIP  %s" % (info["name"], st["skip"].replace("_", " ")))
            continue
        d, meta = write(info, a.out)
        if a.dry:
            print("%-14s wrote %s" % (info["name"], os.path.relpath(d, ROOT)))
            continue
        res, why, _ = run(d, jobs=a.j)
        v = verdict(res)
        bad += v != "PASS"
        # a bad program is caught only if a check really failed; a tool error proves nothing
        caught = "ERROR" not in res.values() and "FAIL" in (res["free"], res["pair"])
        missed += not caught
        print("%-14s %s  free %s, pair %s, reach %s (must FAIL); A sends %d, B sends %d; checks %d + %d stored bytes" % (
            info["name"], v, res["free"], res["pair"], res["reach"], meta["na"], meta["nb"],
            meta["exp_b"], meta["exp_a"]))
        if why:
            print("    " + why.strip().replace("\n", "\n    "))
        sys.stdout.flush()
    if a.expect_fail:
        print("every program failed, as it must" if not missed else
              "%d program(s) were not shown to fail (passed, or a tool error)" % missed)
        sys.exit(1 if missed else 0)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
