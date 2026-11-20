#!/bin/bash
# qwen3.6 Q4_0 target, production KV (q8_0): MTP n-max 2/3/4 and DFlash2 drafter, two passes each. Router must be stopped.
cd "$(dirname "$0")/.."
M=$HOME/Models/qwen3.6/Qwen_Qwen3.6-35B-A3B-Q4_0.gguf
D=$HOME/Models/qwen3.6/drafter/Qwen3.6-35B-A3B-DFlash2-Q8_0.gguf
KV="--cache-type-k q8_0 --cache-type-v q8_0"
S=scripts/sd.py
{
for pass in 1 2; do
python3 $S q36-mtp2-p$pass $M 0.6 20 -- $KV --spec-type draft-mtp --spec-draft-n-max 2
python3 $S q36-mtp3-p$pass $M 0.6 20 -- $KV --spec-type draft-mtp --spec-draft-n-max 3
python3 $S q36-mtp4-p$pass $M 0.6 20 -- $KV --spec-type draft-mtp --spec-draft-n-max 4
python3 $S q36-mtp2dkv-p$pass $M 0.6 20 -- $KV --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-type-k q8_0 --spec-draft-type-v q8_0
python3 $S q36-dflash2-p$pass $M 0.6 20 -- $KV --spec-type draft-dflash2 --spec-draft-model $D
done
} > raw/qwen36-spec-ab.txt 2>&1
touch ab36.done
