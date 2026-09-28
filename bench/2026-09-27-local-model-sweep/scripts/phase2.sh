#!/usr/bin/env bash
# Phase 2: fix muse-glimmer's out-of-range deep row, restart the router so it
# picks up the six gemma4 sections, then run the gemma4 speed rows.
set -uo pipefail
cd "$(dirname "$0")"

echo "### phase2: muse-glimmer deep re-run at target 78000 (=108325 actual, inside its 131072 ctx)" >&2
curl -s -m 900 http://127.0.0.1:8100/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"muse-glimmer","messages":[{"role":"user","content":"ok"}],"max_tokens":4}' >/dev/null
timeout 3600 python3 speedprobe2.py muse-glimmer 78000 >> speed_matrix.jsonl
echo "### phase2: muse-glimmer deep row done" >&2

echo "### phase2: restarting llama-router to load the gemma4 sections" >&2
systemctl --user restart llama-router.service
for i in $(seq 1 60); do
  sleep 5
  if curl -s -m 5 http://127.0.0.1:8100/v1/models >/dev/null 2>&1; then break; fi
done
echo "### phase2: router models: $(curl -s -m 10 http://127.0.0.1:8100/v1/models | python3 -c 'import json,sys;print(",".join(m["id"] for m in json.load(sys.stdin)["data"]))' 2>&1)" >&2

echo "### phase2: starting gemma4 sweep" >&2
bash sweep_gemma4.sh
echo "### PHASE2 COMPLETE" >&2
