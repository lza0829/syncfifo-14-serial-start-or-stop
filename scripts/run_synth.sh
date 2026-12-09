#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

# 1) Original synchronous FIFO stack top (parallel whole-word port).
yosys -Q -p "
  read_verilog -I rtl rtl/fifo_mem.v rtl/fifo_ptr.v rtl/fifo_flags.v rtl/sync_fifo.v
  hierarchy -check -top sync_fifo
  proc; opt; fsm; opt; memory; opt
  check -assert
  stat
" 2>&1 | tee "$OUT/synth.log"

# 2) Serial commit packer + integrated serial queue top (two authorities share
#    the same clocked structure; the authority is a runtime input mux).
yosys -Q -p "
  read_verilog -I rtl rtl/serial_commit_rx.v rtl/fifo_mem.v rtl/fifo_ptr.v \
    rtl/fifo_flags.v rtl/sync_fifo.v rtl/serial_fifo_top.v
  hierarchy -check -top serial_fifo_top
  proc; opt; fsm; opt; memory; opt
  check -assert
  stat
" 2>&1 | tee -a "$OUT/synth.log"

if grep -E "\\\$_DLATCH|\\\$dlatch" "$OUT/synth.log" >/dev/null 2>&1; then
  echo "SYNTH_FAIL latch_markers_present" | tee -a "$OUT/synth.log"
  exit 1
fi

# Positive latch wording without an explicit zero-latch excuse.
if grep -Ei "inferred latch|latches were inferred" "$OUT/synth.log" >/dev/null 2>&1; then
  echo "SYNTH_FAIL inferred_latch_wording" | tee -a "$OUT/synth.log"
  exit 1
fi

echo "SYNTH_PASS no_latch_markers (sync_fifo + serial_fifo_top)" | tee -a "$OUT/synth.log"
