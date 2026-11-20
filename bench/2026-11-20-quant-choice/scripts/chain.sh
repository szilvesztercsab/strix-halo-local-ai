#!/bin/bash
cd "$(dirname "$0")/.."
bash scripts/run.sh ~/Models/qwen3.6/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf /home/user/Models/quant-lab/qwen3.6/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf /home/user/Models/quant-lab/qwen3.6/Qwen3.6-35B-A3B-MXFP4_MOE.gguf /home/user/Models/quant-lab/qwen3.6/Qwen_Qwen3.6-35B-A3B-Q4_K_M.gguf /home/user/Models/quant-lab/qwen3.6/Qwen_Qwen3.6-35B-A3B-Q4_0.gguf
bash scripts/run-qwen38-spec.sh
touch chain.done
