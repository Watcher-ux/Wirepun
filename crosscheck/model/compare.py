# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Hold the model against the chip's Verilog, clock by clock.

    python3 crosscheck/model/compare.py [--random 15000] [--seed 1] [--jobs 4]

Runs every example program, then random ones, on both. Needs Icarus Verilog. Exit code 0 only if
nothing differs. A mismatch is cut down to the smallest program that shows it.
"""
import argparse
import glob
import multiprocessing
import os
import re
from collections import Counter

from harness import Case, build_simulator, run_cases
from random_cases import random_cases
from scenarios import ROOT, all_scenarios
from shrink import describe, shrink

BATCH = 50


def compare_batch(job):
    """(cases, clocks compared, engine clocks, the cases that differ)"""
    vvp, seed, first, count = job
    cases = list(random_cases(seed, count, first=first))
    clocks = engine_clocks = 0
    differ = []
    for case, difference in run_cases(cases, vvp, tag="b%d" % first):
        clocks += case.compared
        engine_clocks += case.compared * sum(c is not None for c in case.configs)
        if difference:
            differ.append((case, difference))
    return len(cases), clocks, engine_clocks, differ


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--random", type=int, default=15000)
    p.add_argument("--seed", default="1")
    p.add_argument("--jobs", type=int, default=os.cpu_count())
    a = p.parse_args()
    vvp = build_simulator(ROOT, "chip")
    failed = 0

    examples = [Case.from_scenario(s) for s in all_scenarios()]
    clocks = 0
    for case, difference in run_cases(examples, vvp, tag="examples"):
        clocks += case.compared
        if difference:
            failed += 1
            print("%s: %s" % (case.name, difference))
    files = {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(ROOT, "asm/programs/*.pasm"))}
    covered = {re.sub("_(inverted|cpol[01])$", "", c.name) for c in examples}
    if files != covered:
        raise SystemExit("no set-up for: %s" % ", ".join(sorted(files ^ covered)))
    print("example programs: %d in %d set-ups, %d clocks, %d mismatches"
          % (len(files), len(examples), clocks, failed), flush=True)

    jobs = [(vvp, a.seed, n, min(BATCH, a.random - n)) for n in range(0, a.random, BATCH)]
    total = Counter()
    differ = []
    with multiprocessing.get_context("fork").Pool(a.jobs) as pool:
        for n, c, ec, d in pool.imap_unordered(compare_batch, jobs):
            total.update(cases=n, clocks=c, engine_clocks=ec)
            differ += d
    print("random programs: %d, %d clocks (%d engine clocks): %d match, %d mismatches"
          % (total["cases"], total["clocks"], total["engine_clocks"],
             total["cases"] - len(differ), len(differ)))
    for case, difference in differ[:3]:
        case, difference = shrink(case, difference, vvp)
        print("\n%s  %s\n%s" % (case.name, difference, describe(case)))
    raise SystemExit(bool(failed or differ))


if __name__ == "__main__":
    main()
