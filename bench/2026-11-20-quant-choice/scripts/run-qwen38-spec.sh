#!/bin/bash
# qwen3.8 27B dense: no draft vs MTP n-max 2 (current) vs z-lab DFlash2 drafter. q8_0 KV as in production. Router must be stopped.
cd "$(dirname "$0")/.."
M=$HOME/Models/qwen3.8/Qwen3.8-27B-UD-Q4_K_M.gguf
D=$HOME/Models/qwen3.8/drafter/Qwen3.8-27B-DFlash2-Q8_0.gguf
KV="--cache-type-k q8_0 --cache-type-v q8_0"
S=scripts/sd.py
{
python3 $S q38-base $M 0.6 20 -- $KV
python3 $S q38-mtp2 $M 0.6 20 -- $KV --spec-type draft-mtp --spec-draft-n-max 2
python3 $S q38-dflash2 $M 0.6 20 -- $KV --spec-type draft-dflash2 --spec-draft-model $D
} > raw/qwen38-spec.txt 2>&1
