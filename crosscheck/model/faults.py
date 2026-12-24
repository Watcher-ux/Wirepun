# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Can the comparison fail? Break a copy of the chip in one place at a time and check that the
model notices.

    python3 crosscheck/model/faults.py

The repo is only read: every broken copy lives in a temporary folder.
"""
import multiprocessing
import os
import shutil
import tempfile

from harness import Case, build_simulator, run_cases, run_model
from random_cases import random_cases
from scenarios import ROOT, all_scenarios

FORK = multiprocessing.get_context("fork")
ENGINE, HCORE, TOP = "protoemu_engine.v", "protoemu_hcore.v", "project.v"
FAULTS = [
    ("nothing broken (must match)", ENGINE, "", ""),
    ("rising edge taken for falling", ENGINE, "wire [3:0] e_r = cur & ~prv;", "wire [3:0] e_r = ~cur & prv;"),
    ("samples one clock late", ENGINE, "? half : 16'd0;", "? half + 16'd1 : 16'd0;"),
    ("obs=half one clock too long", ENGINE, "half + 16'd1 : 16'd1;", "half + 16'd2 : 16'd1;"),
    ("re-centring edge at the sample ignored", ENGINE, "trk_hit && (cnt <= sample_at)", "trk_hit && (cnt < sample_at)"),
    ("tracked row doesn't end early", ENGINE, "trk_hit && (cnt >  sample_at)", "1'b0"),
    ("watchdog one clock late", ENGINE, "(cnt + 16'd1 >= wdt)", "(cnt >= wdt)"),
    ("watchdog ignores nowdt", ENGINE, "(wdt != 16'd0) && !r_nowdt &&", "(wdt != 16'd0) &&"),
    ("soft check raises an error", ENGINE, "if (chk && cur[i] != exp_v) begin\n                if (r_soft)",
     "if (chk && cur[i] != exp_v) begin\n                if (1'b0)"),
    ("readback off", ENGINE, "chk = !me(role, own_of(row, i)) || r_rb;", "chk = !me(role, own_of(row, i));"),
    ("polarity not applied to inputs", ENGINE, "wire [3:0] cur = s1 ^ pol;", "wire [3:0] cur = s1;"),
    ("odd parity sent as even", ENGINE, "par_a ^ (r_ctl == K_PARO)", "par_a"),
    ("parity not cleared by ldc", ENGINE, "wire par_a_nx = (par_clr || ", "wire par_a_nx = ("),
    ("NRZI inverted for listeners", ENGINE, "(~(cur ^ nl) & nz)", "((cur ^ nl) & nz)"),
    ("stuffed bit after five 1s", ENGINE, "(ones == 3'd6)", "(ones == 3'd5)"),
    ("CRC16 polynomial wrong", ENGINE, "16'h8005", "16'h8001"),
    ("CRC5 residual wrong", ENGINE, "5'h0C", "5'h0D"),
    ("sender checks the CRC too", ENGINE, "!stf && !i_town && !crc_ok", "!stf && !crc_ok"),
    ("listener shifts the wrong way", ENGINE, "me(role, 1'b1) ? 1'b0 : inbit_b_eff, lsb_first)", "me(role, 1'b1) ? 1'b0 : inbit_b_eff, ~lsb_first)"),
    ("jnz c1 counts c0", ENGINE, "wire [7:0] c1_dec = c1 - 8'd1;", "wire [7:0] c1_dec = c0 - 8'd1;"),
    ("full receive FIFO not noticed", ENGINE, "(st_do || sta_do) && (rx_n == DEPTH);", "1'b0;"),
    ("empty send FIFO not waited for", ENGINE, "end_now && ld_me && (tx_n == 0);", "1'b0;"),
    ("first error overwritten by later ones", ENGINE, "if (!err_latched) begin", "begin"),
    ("prefetch hands over a row too early", ENGINE, "(stab >= NBW) ? stab", "(stab >= NBW - 1) ? stab"),
    ("two engines on a pad: high wins", TOP, "if (e % 2 == 0) pull_n0 = pull_n0 | pulls", "if (e % 2 == 0) pull_n0 = pull_n0 ^ pulls"),
    ("lane offset off by one", TOP, "lane_in[e*4 +: 4] = rotr4(ui_in[7:4], lsh[e*2 +: 2]);", "lane_in[e*4 +: 4] = rotr4(ui_in[7:4], lsh[e*2 +: 2] + 2'd1);"),
    ("probe misses falling edges", "protoemu_probe.v", "end else if (s2 != s3) begin", "end else if (s2 && !s3) begin"),
    ("bridge drops the host's turn", HCORE, "!tx_full[2] && !(|tx_wr[3:2])", "!tx_full[2] && !tx_wr[2]"),
    ("edit rule ignores its mask", HCORE, "((xs1 & edit_k) == (edit_m & edit_k))", "(xs1 == edit_m)"),
]


def prepare():
    """The cases and the model's answers, worked out once for all the faults."""
    examples = [Case.from_scenario(s) for s in all_scenarios()]
    everything = examples + list(random_cases("mutants", 240))
    with FORK.Pool() as pool:
        answers = pool.map(run_model, everything, 4)
    return len(examples), everything, answers


def try_fault(job):
    n, (name, file, old, new) = job
    with tempfile.TemporaryDirectory() as copy:
        for d in ("src", os.path.join("test", "sram_model")):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(copy, d))
        if old:
            path = os.path.join(copy, "src", file)
            with open(path) as f:
                text = f.read()
            if text.count(old) != 1:
                return name, "NOT PLANTED: found %d times" % text.count(old), None, None
            with open(path, "w") as f:
                f.write(text.replace(old, new))
        vvp = build_simulator(copy, "fault%d" % n)
        caught = [d is not None for _, d in run_cases(CASES, vvp, "f%d" % n, models=ANSWERS)]
        os.remove(vvp)
        return name, sum(caught[:EXAMPLES]), sum(caught[EXAMPLES:]), len(caught) - EXAMPLES


def main():
    global EXAMPLES, CASES, ANSWERS
    EXAMPLES, CASES, ANSWERS = prepare()
    missed = 0
    with FORK.Pool() as pool:
        for n, (name, examples, bad, cases) in enumerate(pool.imap(try_fault, enumerate(FAULTS))):
            if bad is None:
                verdict, missed = examples, missed + 1
            else:
                verdict = "example programs %2d of 25, random %3d of %d" % (examples, bad, cases)
                caught = bool(examples or bad)
                if caught != (n > 0):
                    verdict, missed = verdict + "   <-- WRONG", missed + 1
            print("%-42s %s" % (name, verdict), flush=True)
    print("%d faults planted, %d not caught" % (len(FAULTS) - 1, missed))
    raise SystemExit(bool(missed))


if __name__ == "__main__":
    main()
