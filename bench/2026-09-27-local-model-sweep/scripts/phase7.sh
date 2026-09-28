#!/usr/bin/env bash
# Phase 7: benchmark the two new arrivals -- Laguna-XS-2.1 (33.4B MoE, 256e/top-8)
# and gpt-oss-20b (20.9B MoE, 32e/top-4) -- on the same axes as everything else.
#
# Both use sliding-window attention (512 and 128), the architecture family that
# tripped the amdgpu 2-second compute watchdog on gemma4, so both sections ship
# pinned to ubatch 512 rather than rediscovering the crash.
set -uo pipefail
cd "$(dirname "$0")"

OUT=speed_matrix_new.jsonl;  : > "$OUT"
PROSE=speed_matrix_new_prose.jsonl; : > "$PROSE"
THINK=thinking_matrix_new.jsonl;    : > "$THINK"

echo "### phase7: finalising mistral section (sharded weights)" >&2
./finalize_mistral.sh >&2 || true

echo "### phase7: restarting router for the new sections" >&2
systemctl --user restart llama-router.service
for i in $(seq 1 60); do sleep 5; curl -s -m 5 http://127.0.0.1:8100/v1/models >/dev/null 2>&1 && break; done
echo "### phase7: roster = $(curl -s -m 10 http://127.0.0.1:8100/v1/models | python3 -c 'import json,sys;print(",".join(m["id"] for m in json.load(sys.stdin)["data"]))' 2>&1)" >&2

load() {  # load <model> -> 0 ok, 1 fail
  CODE=$(curl -s -m 1200 -o /dev/null -w '%{http_code}' http://127.0.0.1:8100/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -d "{\"model\":\"$1\",\"messages\":[{\"role\":\"user\",\"content\":\"ok\"}],\"max_tokens\":4}")
  [ "$CODE" = "200" ]
}

### 1. synthetic speed sweep
for M in laguna-xs laguna-xs-q8 gpt-oss gpt-oss-eagle mistral-small4; do
  P=$(sed -n "/^\[$M\]\$/,/^\[/{s/^model = //p}" /home/user/.config/llama-router/models.ini | head -1)
  [ -f "$P" ] || { echo "### phase7: skip $M (weights missing)" >&2; continue; }
  # gpt-oss caps at 131072, so its deep row uses 80000 (=111k actual), not 120000
  case "$M" in
    gpt-oss|mistral-small4) D=1000,8000,32000,80000 ;;
    gpt-oss-eagle) D=1000,32000 ;;
    *)             D=1000,8000,32000,120000 ;;
  esac
  echo "### phase7: loading $M" >&2
  if ! load "$M"; then
    echo "### phase7: FAILED to load $M" >&2
    echo "{\"model\":\"$M\",\"error\":\"load failed\"}" >> "$OUT"
    curl -s -m 10 http://127.0.0.1:8100/v1/models >/dev/null || { systemctl --user restart llama-router.service; sleep 25; }
    continue
  fi
  timeout 5400 python3 speedprobe2.py "$M" "$D" >> "$OUT"
  echo "### phase7: done $M" >&2
done

### 2. real-prose rows, incl. the EAGLE3 speculation A/B
for M in laguna-xs gpt-oss gpt-oss-eagle mistral-small4; do
  P=$(sed -n "/^\[$M\]\$/,/^\[/{s/^model = //p}" /home/user/.config/llama-router/models.ini | head -1)
  [ -f "$P" ] || continue
  echo "### phase7: prose $M" >&2
  load "$M" || { echo "### phase7: prose load failed $M" >&2; continue; }
  timeout 3600 python3 speedprobe3.py "$M" 1000,8000,32000 >> "$PROSE"
  echo "### phase7: prose done $M" >&2
done

### 3. thinking curve, same five levels as the rest of the grid
for M in laguna-xs gpt-oss mistral-small4; do
  P=$(sed -n "/^\[$M\]\$/,/^\[/{s/^model = //p}" /home/user/.config/llama-router/models.ini | head -1)
  [ -f "$P" ] || continue
  for L in off low medium high max; do
    echo "### phase7-think: $M @ $L" >&2
    timeout 5400 python3 matrix.py "$M" "$L" >> "$THINK" 2>>phase7.err || \
      echo "{\"model\":\"$M\",\"thinking\":\"$L\",\"error\":\"runner failed\"}" >> "$THINK"
    echo "### phase7-think: done $M @ $L" >&2
  done
done

echo "### PHASE7 COMPLETE" >&2
