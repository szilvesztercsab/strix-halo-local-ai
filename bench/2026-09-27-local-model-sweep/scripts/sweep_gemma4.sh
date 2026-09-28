#!/usr/bin/env bash
# gemma4 speed rows. Run AFTER the router has been restarted with the new sections.
set -uo pipefail
cd "$(dirname "$0")"
OUT=speed_matrix_gemma4.jsonl; : > "$OUT"

# MTP changes generation, not prefill -- two depths are enough to price it.
depths_for() {
  case "$1" in
    *-mtp) echo "1000,32000" ;;
    *)     echo "1000,8000,32000,120000" ;;
  esac
}

for M in gemma4-moe gemma4-moe-q8 gemma4-moe-mtp gemma4-dense gemma4-dense-mtp gemma4-dense-q5; do
  if ! grep -q "^\[$M\]$" /home/user/.config/llama-router/models.ini; then
    echo "### skip $M (no section)" >&2; continue
  fi
  MODELPATH=$(sed -n "/^\[$M\]\$/,/^\[/{s/^model = //p}" /home/user/.config/llama-router/models.ini | head -1)
  if [ ! -f "$MODELPATH" ]; then echo "### skip $M (weights missing)" >&2; continue; fi

  echo "### loading $M" >&2
  LOAD=$(curl -s -m 1200 -w '\n%{http_code}' http://127.0.0.1:8100/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"ok\"}],\"max_tokens\":4}")
  CODE=$(tail -1 <<<"$LOAD")
  if [ "$CODE" != "200" ]; then
    echo "### FAILED to load $M (http $CODE)" >&2
    echo "$LOAD" | head -c 400 >&2; echo >&2
    echo "{\"model\":\"$M\",\"error\":\"load failed http $CODE\"}" >> "$OUT"
    # a bad draft model can take the child server down -- make sure the router is still up
    curl -s -m 10 http://127.0.0.1:8100/v1/models >/dev/null || {
      echo "### router unresponsive, restarting" >&2
      systemctl --user restart llama-router.service; sleep 20; }
    continue
  fi

  timeout 5400 python3 speedprobe2.py "$M" "$(depths_for "$M")" >> "$OUT"
  echo "### done $M" >&2
done
echo "### GEMMA4 SWEEP COMPLETE" >&2
