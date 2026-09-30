#!/usr/bin/env bash
# qwen3.8 built-in MTP head: A/B on a spare port.
# Lesson 12: a bad spec config takes the server DOWN, not just slower -- never
# run this on the unit someone is using, and check spec_decode_num_drafts_total
# before believing any number (--spec-type defaults to none = silent no-op).
set -uo pipefail
PORT=8199
M=/home/user/Models/qwen3.8/Qwen3.8-27B-UD-Q4_K_M.gguf
HERE="$(cd "$(dirname "$0")" && pwd)"
LOG="$HERE/server.log"

start() {                     # start <label> <extra args...>
  local label="$1"; shift
  pkill -f "port $PORT" 2>/dev/null; sleep 2
  /usr/bin/llama-server -m "$M" --host 127.0.0.1 --port $PORT \
    --ctx-size 65536 --flash-attn 1 --gpu-layers 999 --parallel 1 \
    --batch-size 2048 --ubatch-size 2048 --metrics --jinja \
    --temp 0.6 --top-p 0.95 --top-k 20 --min-p 0 "$@" \
    > "$LOG.$label" 2>&1 &
  for _ in $(seq 1 180); do
    curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && return 0
    sleep 2
  done
  echo "  !! $label failed to come up"; tail -5 "$LOG.$label"; return 1
}

gen() {                       # gen <prompt-file> <ntok> -> "tok/s tokens wall"
  local pf="$1" n="$2"
  local body; body=$(python3 -c "
import json,sys
p=open(sys.argv[1]).read()
print(json.dumps({'model':'x','messages':[{'role':'user','content':p}],
                  'max_tokens':int(sys.argv[2]),'temperature':0.6,'stream':False}))" "$pf" "$n")
  local t0 t1 out ct
  t0=$(date +%s.%N)
  out=$(curl -s -m 1200 "http://127.0.0.1:$PORT/v1/chat/completions" -H 'Content-Type: application/json' -d "$body")
  t1=$(date +%s.%N)
  ct=$(echo "$out" | python3 -c "import json,sys; print(json.load(sys.stdin)['usage']['completion_tokens'])" 2>/dev/null || echo 0)
  python3 -c "print(f'{$ct/($t1-$t0):.2f} {$ct} {($t1-$t0):.1f}')"
}

drafts() { curl -s "http://127.0.0.1:$PORT/metrics" 2>/dev/null \
  | grep -E '^llamacpp:spec_decode_(num_drafts_total|num_accepted_tokens_total|num_drafted_tokens_total)' \
  | awk '{printf "%s=%s ", $1, $2}'; }

# prompts: shallow and ~16k deep
printf 'Write a detailed technical explanation of how B-trees work, including node splits, rebalancing on delete, and why databases prefer them over binary search trees. Be thorough.\n' > "$HERE/p_shallow.txt"
head -c 64000 /home/user/Downloads/gmktecevox2/bench/2026-09-29-agentic-efficiency/run/haystack.log > "$HERE/p_deep.txt"
printf '\n\nSummarise the operational log above: list the distinct hostnames, the distinct systemd units, and the range of seq numbers you can see. Then explain in detail what a log like this is typically used for.\n' >> "$HERE/p_deep.txt"

run_set() {
  local label="$1"; shift
  echo "### $label"
  start "$label" "$@" || return 1
  for depth in shallow deep; do
    local pf="$HERE/p_$depth.txt"
    curl -s "http://127.0.0.1:$PORT/v1/chat/completions" -H 'Content-Type: application/json' \
      -d '{"model":"x","messages":[{"role":"user","content":"hi"}],"max_tokens":1}' >/dev/null  # warm
    for r in 1 2; do
      read -r tps ntok wall <<<"$(gen "$pf" 256)"
      printf "  %-8s r%s  %7s tok/s  (%s tok, %ss)\n" "$depth" "$r" "$tps" "$ntok" "$wall"
    done
    echo "    metrics: $(drafts)"
  done
  pkill -f "port $PORT" 2>/dev/null; sleep 3
}

echo "=== stopping router for the test window ==="
systemctl --user stop llama-router.service; sleep 3

run_set baseline
run_set mtp-n2 --spec-type draft-mtp --spec-draft-n-max 2
run_set mtp-n3 --spec-type draft-mtp --spec-draft-n-max 3
run_set mtp-n4 --spec-type draft-mtp --spec-draft-n-max 4

echo "=== restoring router ==="
systemctl --user start llama-router.service; sleep 6
systemctl --user is-active llama-router.service
echo "### AB COMPLETE"
