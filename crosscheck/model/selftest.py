# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
"""Check the model on its own, with no simulator: every example program must carry its bytes
from talker to listener and checker with no errors.

    python3 crosscheck/model/selftest.py
"""
from scenarios import all_scenarios


def problems(scenario, chip):
    out = []
    for e, engine in enumerate(chip.engines):
        if engine.undefined:
            out.append("engine %d: %s" % (e, engine.undefined))
        if engine.errors:
            out.append("engine %d: %d errors, first (code, pc, tick, lane) = %s"
                       % (e, engine.errors, engine.first_error))
    for e, want in (scenario.expect or {}).items():
        got = chip.engines[e].rx
        if got[:len(want)] != want:
            out.append("engine %d received %s, expected %s" % (e, got, want))
    return out


if __name__ == "__main__":
    bad = 0
    scenarios = all_scenarios()
    for s in scenarios:
        for p in problems(s, s.run()):
            bad += 1
            print("%-18s %s" % (s.name, p))
    print("%d set-ups: %s" % (len(scenarios), "%d problems" % bad if bad else "all correct"))
    raise SystemExit(bool(bad))
