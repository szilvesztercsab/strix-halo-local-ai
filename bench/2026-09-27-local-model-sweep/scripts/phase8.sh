#!/usr/bin/env bash
# Phase 8: measure the NOISE FLOOR of the thinking axis.
#
# Phase 5 ran one cell per (model, level) and found no monotonic relationship
# between requested effort and reasoning volume. That design CANNOT distinguish
# "the setting does nothing" from "the setting does something that run-to-run
# variance drowns out" -- because it never ran the same level twice.
#
# This does: 3 repeats at `low` and 3 at `high` on tiel-coder, the fastest model
# (~40-55 s/run, so ~5 min total). If the within-level spread is as large as the
# between-level spread, the axis is noise and phase 5's cells mean nothing. If
# within-level is tight and between-level is wide, the setting works and phase 5
# was simply underpowered.
set -uo pipefail
cd "$(dirname "$0")"
OUT=noise_floor.jsonl; : > "$OUT"
for REP in 1 2 3; do
  for L in low high; do
    echo "### noise: tiel-coder @ $L rep $REP" >&2
    timeout 5400 python3 matrix.py tiel-coder "$L" >> "$OUT" 2>>phase8.err || \
      echo "{\"model\":\"tiel-coder\",\"thinking\":\"$L\",\"rep\":$REP,\"error\":\"runner failed\"}" >> "$OUT"
    # matrix.py overwrites matrix_results/<tag>.json per run, so stash each repeat
    cp matrix_results/tiel-coder_$L.json "matrix_results/noise_tiel-coder_${L}_rep${REP}.json" 2>/dev/null || true
  done
done
echo "### PHASE8 COMPLETE" >&2
