#!/usr/bin/env bash
# Phase 5: the thinking-effort axis, in strict descending order of value so that
# stopping early still leaves the most informative cells done.
#
#  1. The degeneration re-test. gemma4's MoE was retired 2026-09-25 after one
#     phrase repeated 621x, filling all 16,384 reasoning tokens (upstream #28827).
#     DRY was applied but 21 reproduction attempts failed, so the fix is UNPROVEN.
#     Q4 and Q8_0 at `high`: if both loop it was never a quant problem; if only
#     Q4 loops, it was. This is the single highest-value cell in the matrix.
#  2. The thinking curve on the seat that actually drives pi (tiel-coder).
#  3..5. The same curve on the rest, for cross-model shape.
set -uo pipefail
cd "$(dirname "$0")"
OUT=thinking_matrix.jsonl; : > "$OUT"

cell() {  # cell <model> <level>
  echo "### thinking: $1 @ $2" >&2
  timeout 5400 python3 matrix.py "$1" "$2" >> "$OUT" 2>>phase5.err || \
    echo "{\"model\":\"$1\",\"thinking\":\"$2\",\"error\":\"runner failed\"}" >> "$OUT"
  echo "### thinking: done $1 @ $2" >&2
}

echo "### PHASE5: priority 1 -- degeneration re-test" >&2
cell gemma4-moe    high
cell gemma4-moe-q8 high

echo "### PHASE5: priority 2 -- thinking curve on the default seat" >&2
for L in off low medium high max; do cell tiel-coder "$L"; done

echo "### PHASE5: priority 3 -- qwen3.6" >&2
for L in off low medium high max; do cell qwen3.6 "$L"; done

echo "### PHASE5: priority 4 -- gemma4 MoE full curve" >&2
for L in off low medium max; do cell gemma4-moe "$L"; done

echo "### PHASE5: priority 5 -- qwen3.8 (slowest, last)" >&2
for L in off low medium high max; do cell qwen3.8 "$L"; done

echo "### PHASE5 COMPLETE" >&2
