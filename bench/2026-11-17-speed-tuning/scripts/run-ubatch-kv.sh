#!/bin/bash
cd /tmp/scratch
systemctl --user stop llama-router; sleep 5
B="llama-bench -fa 1 -ngl 999 -r 2 -o md"
echo "## A ubatch" > resA.md
for m in qwen3.6/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf tiel-coder/Tiel-Coder-35B-A3B-MTP-UD-Q4_K_XL.gguf; do
 echo "### $m" >> resA.md; $B -m /home/user/Models/$m -ub 1024,2048 -p 2048 -n 128 -d 0,30000 >> resA.md 2>>errA.log
done
echo "## D kv" > resD.md
for m in qwen3.8/Qwen3.8-27B-UD-Q4_K_M.gguf qwen3.6/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf; do
 echo "### $m" >> resD.md; $B -m /home/user/Models/$m -ctk f16,q8_0 -ctv f16,q8_0 -p 512 -n 128 -d 0,64000 >> resD.md 2>>errD.log
done
touch ab.done
