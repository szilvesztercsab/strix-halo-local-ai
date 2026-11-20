#!/bin/bash
# usage: run.sh <gguf>...   router must be stopped. Speed only: prefill 2048 / decode 64 at depth 0, 2 reps.
cd "$(dirname "$0")/.."
rm -f done trip; bash scripts/watchdog.sh & W=$!
for f in "$@"; do
  n=$(basename $f .gguf)
  llama-bench -m $f -fa 1 -ngl 999 -p 2048 -n 64 -r 2 -o md > raw/bench-$n.md 2>&1
  [ -f trip ] && { echo TRIPPED at $n; break; }
done
touch done; wait $W
