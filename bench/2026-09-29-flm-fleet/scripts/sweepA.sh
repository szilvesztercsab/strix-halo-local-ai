#!/bin/bash
D=/tmp/scratch
cd "$D" || exit 1
./runfleet.sh gemma4-it:12b gemma4-it:e4b gemma4-it:e2b
./runflash.sh gemma4e-flash:e2b gemma4e-flash:e4b qwen3vl-flash:4b
./runfleet.sh qwen3.6-moe:35b-a3b gpt-oss:20b qwen3.5:9b deepseek-r1-0528:8b qwen3.5:4b \
              qwen3vl-it:4b phi4-mini-it:4b nanbeige4.1:3b qwen3.5:2b llama3.2:3b \
              llama3.2:1b qwen3.5:0.8b lfm2.5-it:1.2b lfm2.5-tk:1.2b
echo "SWEEPADONE"
