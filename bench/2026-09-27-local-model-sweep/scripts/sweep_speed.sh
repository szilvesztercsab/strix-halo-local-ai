#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")"
OUT=speed_matrix.jsonl; : > "$OUT"
for M in tiel-coder qwen3.6 qwen3.8 muse-glimmer; do
  echo "### loading $M" >&2
  curl -s -m 900 http://127.0.0.1:8100/v1/chat/completions -H 'Content-Type: application/json' \
    -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"ok\"}],\"max_tokens\":4}" >/dev/null
  # muse-glimmer caps at 131072; others 262144
  D=1000,8000,32000,120000
  timeout 3600 python3 speedprobe.py "$M" "$D" >> "$OUT"
  echo "### done $M" >&2
done
echo "### SWEEP COMPLETE" >&2
