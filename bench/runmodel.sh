#!/usr/bin/env bash
# runmodel.sh <model-id> <thinking> <tag>
#
# Router topology (since 2026-09-25): ONE unit, `llama-router.service` on :8100,
# models declared as sections in ~/.config/llama-router/models.ini. There is no
# per-model unit and no per-model port any more -- switching model is a `model`
# field in the request, and `--models-max 1` evicts the previous one first.
#
# Old signature was <unit> <port> <provider> <model> <thinking> <tag>.
set -uo pipefail
MODEL=$1; THINKING=$2; TAG=$3
PORT=8100
PROVIDER=llama-router
cd "$(dirname "$0")"

echo "### [$TAG] router health"
systemctl --user is-active llama-router.service || { echo "### router not active"; exit 1; }

echo "### [$TAG] evicting whatever is resident (a request for \$MODEL does this)"
START_TS=$(date '+%Y-%m-%d %H:%M:%S')
curl -s -m 600 "http://127.0.0.1:$PORT/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"ok\"}],\"max_tokens\":4}" \
  >/dev/null || { echo "### [$TAG] FAILED to load $MODEL"; exit 1; }
echo "### [$TAG] $MODEL loaded"

echo "### [$TAG] load report:"
journalctl --user -u llama-router.service --no-pager --since "$START_TS" 2>/dev/null \
  | grep -iE 'load_tensors|offloaded|buffer size|n_ctx|KV self|model size|model params|model type|n_expert|Vulkan0|compute buffer|cannot be used' \
  | sed 's/^.*llama-server\[[0-9]*\]: //' | head -30 | tee "loadreport_$TAG.txt"

echo "### [$TAG] memory with model resident:"
free -g | sed -n 2p
awk '{printf "GTT used: %.1f GiB\n", $1/1024/1024/1024}' /sys/class/drm/card1/device/mem_info_gtt_used
# the router spawns a child llama-server per model; take the largest-RSS one
P=$(pgrep -x llama-server | sort -k1 -n | while read -r p; do
      echo "$(awk '/VmRSS/{print $2}' "/proc/$p/status" 2>/dev/null) $p"; done | sort -rn | head -1 | cut -d' ' -f2)
[ -n "$P" ] && awk '/VmRSS|VmSwap/{printf "%s %.1f GiB\n", $1, $2/1024/1024}' "/proc/$P/status"
[ -n "$P" ] && awk '{printf "major faults so far: %s\n", $12}' "/proc/$P/stat"

echo "### [$TAG] throughput + probes"
python3 probes.py "$PORT" "$MODEL" "res_$TAG.json" --runs 2 2>&1 | tee "log_$TAG.txt"

echo "### [$TAG] hard probes (round 2 -- the discriminating set)"
python3 hardprobes.py "$PORT" "$MODEL" "results/hard_$TAG.json" --runs 2 2>&1 | tee "loghard_$TAG.txt"

echo "### [$TAG] agentic (seven-machine, thinking=$THINKING)"
python3 agentic.py "$PROVIDER" "$MODEL" "$THINKING" "agentic_$TAG" 2>&1 | tee "logagentic_$TAG.txt"

[ -n "$P" ] && awk '{printf "### major faults after run: %s\n", $12}' "/proc/$P/stat"
echo "### [$TAG] COMPLETE"
