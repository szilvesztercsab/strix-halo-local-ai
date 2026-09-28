#!/usr/bin/env bash
# Phase 4: re-price multi-token prediction on REAL text.
# Phase 2 measured 1.83x at 1.4k with 98% draft acceptance -- but on filler that
# repeats one sentence thousands of times with end-of-sequence suppressed, which
# is the best case a draft head can ever see. This A/B re-runs the same depths
# against the repo's own prose so the acceptance rate means something.
set -uo pipefail
cd "$(dirname "$0")"
OUT=speed_matrix_prose.jsonl; : > "$OUT"
for M in gemma4-moe gemma4-moe-mtp gemma4-dense gemma4-dense-mtp; do
  grep -q "^\[$M\]$" /home/user/.config/llama-router/models.ini || { echo "### skip $M" >&2; continue; }
  echo "### prose: loading $M" >&2
  curl -s -m 1200 http://127.0.0.1:8100/v1/chat/completions -H 'Content-Type: application/json' \
    -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"ok\"}],\"max_tokens\":4}" >/dev/null
  timeout 3600 python3 speedprobe3.py "$M" 1000,8000,32000 >> "$OUT"
  echo "### prose: done $M" >&2
done
echo "### PHASE4 COMPLETE" >&2
