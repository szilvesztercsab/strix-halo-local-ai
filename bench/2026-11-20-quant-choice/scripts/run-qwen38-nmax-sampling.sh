#!/bin/bash
# qwen3.8 27B Q4_0 + DFlash2 drafter: spec-draft-n-max 3/5/7 x draft sampling greedy/probabilistic. q8_0 KV as in production. Two passes, second reversed. Stops and restarts the router.
cd "$(dirname "$0")/.."
M=$HOME/Models/qwen3.8/Qwen3.8-27B-Q4_0.gguf
D=$HOME/Models/qwen3.8/drafter/Qwen3.8-27B-DFlash2-Q8_0.gguf
KV="--cache-type-k q8_0 --cache-type-v q8_0"
S=scripts/sd.py
run() { python3 $S "q38-n$1-$2-p$3" $M 0.6 20 -- $KV --spec-type draft-dflash2 --spec-draft-model $D --spec-draft-n-max $1 --spec-draft-sampling $2; }
systemctl --user stop llama-router; sleep 5
{
for c in "3 greedy" "5 greedy" "7 greedy" "3 probabilistic" "5 probabilistic" "7 probabilistic"; do run $c 1; done
for c in "7 probabilistic" "5 probabilistic" "3 probabilistic" "7 greedy" "5 greedy" "3 greedy"; do run $c 2; done
} > raw/qwen38-nmax-sampling.txt 2>&1
systemctl --user start llama-router
touch nmax.done
