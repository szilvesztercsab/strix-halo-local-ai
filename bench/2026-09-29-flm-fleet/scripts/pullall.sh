#!/bin/bash
# newest-per-family generalist candidates, smallest first
set -u
LIST="lfm2.5-it:1.2b lfm2.5-tk:1.2b llama3.2:1b qwen3.5:0.8b llama3.2:3b nanbeige4.1:3b qwen3.5:2b phi4-mini-it:4b qwen3vl-it:4b qwen3.5:4b deepseek-r1-0528:8b qwen3.5:9b gpt-oss:20b qwen3.6-moe:35b-a3b"
for m in $LIST; do
  echo "=== PULL $m  $(date +%H:%M:%S)"
  timeout 3600 flm pull "$m" </dev/null 2>&1 | tail -3
  echo "--- rc=$? free=$(df -h /home | tail -1 | awk '{print $4}')"
done
echo "PULLALLDONE"
