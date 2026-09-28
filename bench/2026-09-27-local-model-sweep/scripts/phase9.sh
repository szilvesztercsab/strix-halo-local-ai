#!/usr/bin/env bash
# Phase 9: re-run any new-model row that phase 7 missed because its weights were
# still downloading. Phase 7 checked only that the file EXISTS -- but hf leaves a
# small stub at the final path while the real bytes sit in .cache/.../*.incomplete,
# so an in-flight shard looks present and the load fails.
# This waits for the downloads to actually finish, then redoes the missing rows.
set -uo pipefail
cd "$(dirname "$0")"

echo "### phase9: waiting for hf downloads to finish" >&2
while pgrep -f 'hf download' >/dev/null 2>&1; do sleep 60; done
echo "### phase9: downloads done" >&2
find /home/user/Models/{laguna-xs-q8,mistral-small4} -name '*.gguf' -printf '%10.2f GiB  %p\n' 2>/dev/null \
  | awk '{printf "    %8.2f GiB  %s\n", $1/1073741824, $3}' >&2 || true

# which models produced no usable speed row?
MISSING=$(python3 - <<'INNER'
import json, os, pathlib
want = ["laguna-xs","laguna-xs-q8","gpt-oss","gpt-oss-eagle","mistral-small4"]
got = set()
p = pathlib.Path("speed_matrix_new.jsonl")
if p.exists():
    for l in p.open():
        try: r = json.loads(l)
        except Exception: continue
        if "error" not in r and r.get("prefill_tok_s"):
            got.add(r["model"])
print(" ".join(m for m in want if m not in got))
INNER
)
echo "### phase9: rows to redo: ${MISSING:-<none>}" >&2
[ -z "$MISSING" ] && { echo "### PHASE9 COMPLETE (nothing missing)" >&2; exit 0; }

systemctl --user restart llama-router.service
for i in $(seq 1 60); do sleep 5; curl -s -m 5 http://127.0.0.1:8100/v1/models >/dev/null 2>&1 && break; done

for M in $MISSING; do
  case "$M" in
    gpt-oss|mistral-small4) D=1000,8000,32000,80000 ;;
    gpt-oss-eagle)          D=1000,32000 ;;
    *)                      D=1000,8000,32000,120000 ;;
  esac
  echo "### phase9: loading $M" >&2
  CODE=$(curl -s -m 1800 -o /dev/null -w '%{http_code}' http://127.0.0.1:8100/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"ok\"}],\"max_tokens\":4}")
  if [ "$CODE" != "200" ]; then
    echo "### phase9: FAILED to load $M (http $CODE)" >&2
    echo "{\"model\":\"$M\",\"error\":\"load failed http $CODE (phase9)\"}" >> speed_matrix_new.jsonl
    curl -s -m 10 http://127.0.0.1:8100/v1/models >/dev/null || { systemctl --user restart llama-router.service; sleep 25; }
    continue
  fi
  timeout 5400 python3 speedprobe2.py "$M" "$D" >> speed_matrix_new.jsonl
  timeout 3600 python3 speedprobe3.py "$M" 1000,8000,32000 >> speed_matrix_new_prose.jsonl
  # Full 5-level sweep restored. Rank correlation on the original grid shows the
  # effect is real but INCONSISTENT: tiel-coder tau=+0.60 (8 concordant pairs vs 2),
  # qwen3.6 tau=0.00, gemma4 tau=-0.20, qwen3.8 tau=-0.40. Two models run backwards.
  # "Not monotonic" was never the same as "no effect" -- that inference was wrong.
  for L in off low medium high max; do
    timeout 5400 python3 matrix.py "$M" "$L" >> thinking_matrix_new.jsonl 2>>phase9.err || \
      echo "{\"model\":\"$M\",\"thinking\":\"$L\",\"error\":\"runner failed\"}" >> thinking_matrix_new.jsonl
  done
  echo "### phase9: done $M" >&2
done
echo "### PHASE9 COMPLETE" >&2
