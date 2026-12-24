#!/bin/sh
# Checks the fast simulator against Icarus Verilog on one judged talk run.   compare_icarus.sh <card.py> <program folder>
set -e
J=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); S=$LAB_B/src; M=$LAB_B/test/sram_model
python3 "$J/judge.py" "$1" "$2" --rounds 1 --dump "$T/pins.txt" > "$T/r.json"
iverilog -g2012 -DSIM -DFUNCTIONAL -o "$T/tb" "$J/tb_replay.v" $S/project.v $S/protoemu_spi.v $S/protoemu_hcore.v $S/protoemu_cluster.v $S/protoemu_engine.v $S/protoemu_probe.v $S/sram_bb.v $M/*.v
vvp -n "$T/tb" "+pins=$T/pins.txt"
