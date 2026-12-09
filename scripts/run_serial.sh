#!/bin/sh
# Serial commit-policy differential gate:
#   fixed bitstream -> two authorities (start-commit / stop-commit)
#   -> RTL traces + VCD markers -> Python oracle 对拍 -> latch-free synth.
set -e

ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

RTL_FIFO="rtl/fifo_mem.v rtl/fifo_ptr.v rtl/fifo_flags.v rtl/sync_fifo.v"
RTL_SERIAL="rtl/serial_commit_rx.v $RTL_FIFO rtl/serial_fifo_top.v"

# 1) Single-source canonical fixture + per-policy expected traces.
python3 harness/serial_model.py gen

# 2) Compile the serial differential testbench once.
iverilog -g2012 -I rtl -o "$OUT/tb_serial_commit.vvp" \
  $RTL_SERIAL tb/tb_serial_commit.v

# 3) Pour the same fixed bitstream under each commit authority (two pours each).
vvp "$OUT/tb_serial_commit.vvp" +COMMIT_MODE=0 > "$OUT/serial_start.log" 2>&1
grep -q "SERIAL_TB_PASS" "$OUT/serial_start.log"

vvp "$OUT/tb_serial_commit.vvp" +COMMIT_MODE=1 > "$OUT/serial_stop.log" 2>&1
grep -q "SERIAL_TB_PASS" "$OUT/serial_stop.log"

# 4) Synthesize the serial queue top; reject any latch trace.
yosys -Q -p "
  read_verilog -I rtl $RTL_SERIAL
  hierarchy -check -top serial_fifo_top
  proc; opt; fsm; opt; memory; opt
  check -assert
  stat
" 2>&1 | tee "$OUT/serial_synth.log"

if grep -E "\\\$_DLATCH|\\\$dlatch" "$OUT/serial_synth.log" >/dev/null 2>&1; then
  echo "SERIAL_SYNTH_FAIL latch_markers_present" | tee -a "$OUT/serial_synth.log"
  exit 1
fi
if grep -Ei "inferred latch|latches were inferred" "$OUT/serial_synth.log" >/dev/null 2>&1; then
  echo "SERIAL_SYNTH_FAIL inferred_latch_wording" | tee -a "$OUT/serial_synth.log"
  exit 1
fi
echo "SERIAL_SYNTH_PASS no_latch_markers" | tee -a "$OUT/serial_synth.log"

# 5) Independent differential check against the policy oracle + cross invariants.
python3 harness/serial_check.py verify

echo "SERIAL_SUITE_PASS start_commit+stop_commit differential gate"
