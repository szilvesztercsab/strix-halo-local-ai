#!/usr/bin/env bash
cd "$(dirname "$0")/.."
until [ -f results/chain.done ]; do sleep 20; done
python3 -u run/depth_sweep.py tiel-coder,qwen3.6,gemma4-moe-mtp,laguna-xs,gpt-oss,lfm2.5,nemotron-lightning,north-mini-code,holo4,minicpm-v-4.7,qwen3.8,gemma4-dense-mtp,muse-glimmer > results/depth.log 2>&1
echo depth-complete > results/depth.done
