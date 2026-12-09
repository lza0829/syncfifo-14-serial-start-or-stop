#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

iverilog -g2012 -I rtl -o "$OUT/tb_level_marks.vvp" \
  rtl/fifo_mem.v rtl/fifo_ptr.v rtl/fifo_flags.v rtl/sync_fifo.v \
  tb/tb_level_marks.v
vvp "$OUT/tb_level_marks.vvp" | tee "$OUT/marks.log"
grep -q "MARKS_PASS" "$OUT/marks.log"
