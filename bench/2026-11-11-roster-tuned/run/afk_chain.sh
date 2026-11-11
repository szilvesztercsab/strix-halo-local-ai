#!/usr/bin/env bash
# decode top-up -> finalists round -> default-seat test. Logs to results/.
cd "$(dirname "$0")/.."
python3 -u run/decode_topup.py lfm2.5,gpt-oss,laguna-xs,gemma4-moe-mtp,nemotron-lightning,nemotron-lightning-mtp,north-mini-code,tiel-coder,qwen3.6,holo4,minicpm-v-4.7,qwen3.8,gemma4-dense-mtp,muse-glimmer > results/topup.log 2>&1
nice -n 10 python3 -u run/orchestrate.py --round 2 --models tiel-coder,qwen3.6,gemma4-moe-mtp,laguna-xs --slot 1380 --deadline-h 1.2 --log run2.log > results/console2.log 2>&1
python3 -u run/seat.py tiel-coder,qwen3.6,gemma4-moe-mtp --tasks 2 --timeout 300 > results/seat.log 2>&1
echo chain-complete > results/chain.done
