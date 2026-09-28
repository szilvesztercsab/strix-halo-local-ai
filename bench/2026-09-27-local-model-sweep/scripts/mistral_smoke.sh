#!/bin/bash
for L in off high low; do
  printf "%-6s " "$L"
  OUT=$(timeout 900 pi --provider llama-router --model mistral-small4 --thinking "$L" \
        --print --no-session --no-context-files -- 'Reply with exactly: OK' 2>&1 | tail -2 | tr '\n' ' ')
  echo "-> ${OUT:0:150}"
done
echo "### MISTRAL SMOKE DONE"
