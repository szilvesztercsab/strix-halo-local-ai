#!/usr/bin/env bash
# n-max sweep for the MTP-capable models. Improves on ab.sh: warms with the REAL
# prompt before measuring, so every recorded run is decode over a cached prefix
# rather than one prefill-contaminated sample.
set -uo pipefail
PORT=8199
HERE="$(cd "$(dirname "$0")" && pwd)"
REPS=3

start() {  # start <label> <model> <sampling...> -- <spec args...>
  local label="$1" model="$2"; shift 2
  pkill -f "port $PORT" 2>/dev/null; sleep 2
  /usr/bin/llama-server -m "$model" --host 127.0.0.1 --port $PORT \
    --ctx-size 65536 --flash-attn 1 --gpu-layers 999 --parallel 1 \
    --batch-size 2048 --ubatch-size 2048 --metrics --jinja "$@" \
    > "$HERE/srv.$label.log" 2>&1 &
  for _ in $(seq 1 240); do curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && return 0; sleep 2; done
  echo "  !! $label failed to start"; tail -4 "$HERE/srv.$label.log"; return 1
}
gen() {
  local pf="$1" n="$2" body t0 t1 out ct
  body=$(python3 -c "
import json,sys
print(json.dumps({'model':'x','messages':[{'role':'user','content':open(sys.argv[1]).read()}],
                  'max_tokens':int(sys.argv[2]),'stream':False}))" "$pf" "$n")
  t0=$(date +%s.%N)
  out=$(curl -s -m 1800 "http://127.0.0.1:$PORT/v1/chat/completions" -H 'Content-Type: application/json' -d "$body")
  t1=$(date +%s.%N)
  ct=$(echo "$out" | python3 -c "import json,sys;print(json.load(sys.stdin)['usage']['completion_tokens'])" 2>/dev/null || echo 0)
  python3 -c "print(f'{$ct/($t1-$t0):.2f}')"
}
acc() { curl -s "http://127.0.0.1:$PORT/metrics" 2>/dev/null \
  | awk '/spec_decode_num_accepted_tokens_total/{a=$2} /spec_decode_num_draft_tokens_total/{d=$2} END{if(d>0) printf "%.1f%%", 100*a/d; else printf "n/a"}'; }

printf 'Write a detailed technical explanation of how B-trees work, including node splits, rebalancing on delete, and why databases prefer them over binary search trees. Be thorough.\n' > "$HERE/p_shallow.txt"
head -c 64000 /home/user/Downloads/gmktecevox2/bench/2026-09-29-agentic-efficiency/run/haystack.log > "$HERE/p_deep.txt"
printf '\n\nSummarise the operational log above: list the distinct hostnames, the distinct systemd units, and the seq range. Then explain what such a log is used for.\n' >> "$HERE/p_deep.txt"

sweep() {  # sweep <nice-name> <model> <draft-or-empty> <sampling...>
  local nice="$1" model="$2" draft="$3"; shift 3
  local sampling=("$@")
  echo "===== $nice ====="
  for cfg in base n2 n3 n4; do
    local spec=()
    case $cfg in
      base) spec=() ;;
      n*)   spec=(--spec-type draft-mtp --spec-draft-n-max "${cfg#n}")
            [ -n "$draft" ] && spec=(--model-draft "$draft" "${spec[@]}") ;;
    esac
    start "$nice-$cfg" "$model" "${sampling[@]}" "${spec[@]}" || continue
    for depth in shallow deep; do
      local pf="$HERE/p_$depth.txt" vals=()
      gen "$pf" 1 >/dev/null                      # warm with the REAL prompt
      for r in $(seq 1 $REPS); do vals+=("$(gen "$pf" 256)"); done
      printf "  %-5s %-8s %s  mean=%s  acc=%s\n" "$cfg" "$depth" "${vals[*]}" \
        "$(python3 -c "import sys;v=[float(x) for x in sys.argv[1:]];print(f'{sum(v)/len(v):.2f}')" "${vals[@]}")" "$(acc)"
    done
    pkill -f "port $PORT" 2>/dev/null; sleep 3
  done
}

echo "=== stopping router ==="; systemctl --user stop llama-router.service; sleep 3
sweep gemma4-dense /home/user/Models/gemma4-31b/gemma-4-31B-it-qat-UD-Q4_K_XL.gguf \
      /home/user/Models/gemma4-31b/MTP/mtp-gemma-4-31B-it-Q8_0.gguf \
      --temp 1.0 --top-p 0.95 --top-k 64 --min-p 0
sweep gemma4-moe /home/user/Models/gemma4-26b-a4b/gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf \
      /home/user/Models/gemma4-26b-a4b/MTP/mtp-gemma-4-26B-A4B-it-Q8_0.gguf \
      --temp 1.0 --top-p 0.95 --top-k 64 --min-p 0
echo "=== restoring router ==="; systemctl --user start llama-router.service; sleep 6
systemctl --user is-active llama-router.service
echo "### SWEEP COMPLETE"
