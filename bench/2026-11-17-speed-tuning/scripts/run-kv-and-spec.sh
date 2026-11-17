#!/bin/bash
cd /tmp/scratch
B="llama-bench -fa 1 -ngl 999 -r 1 -o md"
echo "## D kv (trimmed)" > resD2.md
for m in qwen3.8/Qwen3.8-27B-UD-Q4_K_M.gguf qwen3.6/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf; do
 for k in f16 q8_0; do echo "### $m k=v=$k" >> resD2.md; $B -m /home/user/Models/$m -ctk $k -ctv $k -p 512 -n 128 -d 0,64000 >> resD2.md 2>>errD.log; done
done
echo D done > progress.txt
S=sd.py
M36=/home/user/Models/qwen3.6/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf
{
python3 $S muse-base /home/user/Models/muse-glimmer/Muse-Glimmer-30B-UD-Q4_K_XL.gguf 1.0 64 --
python3 $S muse-dflash2 /home/user/Models/muse-glimmer/Muse-Glimmer-30B-UD-Q4_K_XL.gguf 1.0 64 -- --spec-type draft-dflash2 --spec-draft-model /home/user/Models/muse-glimmer/drafter/Muse-Glimmer-30B-DFlash2-Q8_0.gguf
echo B done > progress.txt
for n in 3 5 7; do python3 $S flint-n$n /home/user/Models/flint/flint-UD-Q4_K_XL.gguf 1.0 20 -- --spec-type draft-dflash2 --spec-draft-model /home/user/Models/flint/Flint-DFlash2-Q8_0.gguf --spec-draft-n-max $n; done
echo C done > progress.txt
python3 $S q36-mtp $M36 0.6 20 -- --spec-type draft-mtp --spec-draft-n-max 2
python3 $S q36-mtp-ngram $M36 0.6 20 -- --spec-type draft-mtp,ngram-mod --spec-draft-n-max 2
echo E done > progress.txt
} > resSD.txt 2>&1
for f in /home/user/Models/holo4/q4_k_m.gguf /home/user/Models/tiel-coder/Tiel-Coder-35B-A3B-MTP-UD-Q4_K_XL.gguf; do echo $f $(python3 -I - $f <<'PY'
import sys,struct
d=open(sys.argv[1],'rb').read(60_000_000)
print('nextn' in d.decode('latin1') , 'mtp' in d.decode('latin1').lower())
PY
); done > resF.txt
touch ab.done
