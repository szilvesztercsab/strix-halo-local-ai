#!/bin/bash
# K2 Horizon MoVA 36B-A4B: KV cache type x quant, decode at depth 0/10k/32k. llama-bench, 1 rep, production ub/b 2048. Stops and restarts the router.
cd "$(dirname "$0")/.."
Q0=$HOME/Models/k2-horizon/K2-Horizon-MoVA-36B-A4B-Q4_0.gguf
KM=$HOME/Models/k2-horizon/K2-Horizon-MoVA-36B-A4B-Q4_K_M.gguf
systemctl --user stop llama-router; sleep 5
run() { echo "### $1 | $2 | k=$3 v=$4"; llama-bench -m "$2" -fa 1 -ngl 999 -b 2048 -ub 2048 -ctk $3 -ctv $4 -p 0 -n 64 -d 0,10000,32000 -r 1 2>&1 | grep -E "^\||error|failed"; }
{
run Q4_0 $Q0 f16 f16
run Q4_0 $Q0 q8_0 q8_0
run Q4_0 $Q0 q8_0 q4_0
run Q4_K_M $KM f16 f16
} > raw/bench.txt 2>&1
systemctl --user start llama-router
touch done
