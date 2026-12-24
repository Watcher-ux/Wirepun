#!/bin/sh
# Compiles the chip's own Verilog, unchanged, into libchip.so.  usage: LAB_B=<checkout> practice/build.sh
set -e
cd "$(dirname "$0")"; : "${LAB_B:?set LAB_B to a checkout of lab-b}"
S=$LAB_B/src; M=$LAB_B/test/sram_model
OUT=${OUT:-/tmp/inv_sim2}; rm -rf "$OUT/obj"; mkdir -p "$OUT"
verilator --cc --exe --build -O3 --x-assign 0 --x-initial 0 --no-timing -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY -DSIM -DFUNCTIONAL \
  --top-module tt_um_watcher_protoemu_b --prefix Vchip --Mdir "$OUT/obj" -CFLAGS "-O2 -fPIC" -LDFLAGS "-shared" -o ../libchip.so \
  $S/project.v $S/protoemu_spi.v $S/protoemu_hcore.v $S/protoemu_cluster.v $S/protoemu_engine.v $S/protoemu_probe.v $S/sram_bb.v \
  $M/RM_IHPSG13_1P_256x48_c2_bm_bist.v $M/RM_IHPSG13_1P_core_behavioral_bm_bist.v "$PWD/sim.cc" > "$OUT/build.log" 2>&1 || { tail -20 "$OUT/build.log"; exit 1; }
echo "built $OUT/libchip.so"
