#!/usr/bin/env bash
# Six models on the normalized config.
# Pass 1 is the scored set; pass 2 is s4_deep, which is informational only
# (BENCHMARKING lesson 17) and is run last so a time overrun costs the
# unscored scenario rather than a scored one.
cd "$(dirname "$0")"
ROSTER="tiel-coder gemma4-moe-mtp gemma4-dense-mtp laguna-xs qwen3.6 qwen3.8"
echo "### START $(date '+%F %T')"
for M in $ROSTER; do
  echo "--- pass1 $M ---"
  python3 runner.py "$M" --reps 3 --only s1_discover --timeout 600 2>&1
  python3 runner.py "$M" --reps 3 --only s3_absent   --timeout 600 2>&1
  python3 runner.py "$M" --reps 3 --only s2_render   --timeout 600 2>&1
done
echo "### PASS 1 COMPLETE $(date '+%F %T')"
for M in $ROSTER; do
  echo "--- pass2 $M ---"
  python3 runner.py "$M" --reps 2 --only s4_deep --timeout 1200 2>&1
done
echo "### FULL RUN COMPLETE $(date '+%F %T')"
