#!/usr/bin/env bash
# Phase 3: re-run every gemma4 deep row that died with ggml_vulkan DeviceLost,
# this time at ubatch-size 512. Finding from phase 2: DeviceLost is NOT dense-only
# -- gemma4-moe (Mixture-of-Experts) lost the device at 166,658 tokens / ubatch 2048,
# which contradicts README:275 pinning the bug to dense models past ~53k.
set -uo pipefail
cd "$(dirname "$0")"
INI=/home/user/.config/llama-router/models.ini

# Only retry sections STILL at ubatch 2048. The dense sections already ran at 512 and
# gemma4-dense-q5 lost the device anyway at ~92,160 tokens, so re-running an identical
# configuration would reproduce a known result at ~60 minutes per row.
FAILED=$(python3 - <<'INNER'
import json, re
failed = set()
for l in open('speed_matrix_gemma4.jsonl'):
    r = json.loads(l)
    if 'error' in r and r.get('target_ctx') == 120000:
        failed.add(r['model'])
ini = open('/home/user/.config/llama-router/models.ini').read()
ub = {}
for sec in re.split(r'(?m)^(?=\[)', ini):
    if not sec.startswith('['):
        continue
    m = re.search(r'(?m)^ubatch-size = (\d+)$', sec)
    if m:
        ub[sec.split(']')[0][1:]] = int(m.group(1))
print(" ".join(sorted(m for m in failed if ub.get(m, 0) > 512)))
INNER
)
echo "### phase3: deep rows to redo at ubatch 512: ${FAILED:-none}" >&2
[ -z "$FAILED" ] && { echo "### PHASE3 COMPLETE (nothing to redo)" >&2; exit 0; }

cp "$INI" "$INI.pre-phase3"
for M in $FAILED; do
  python3 - "$M" <<'PY'
import re,sys
m=sys.argv[1]; p='/home/user/.config/llama-router/models.ini'
s=open(p).read(); out=[]
for sec in re.split(r'(?m)^(?=\[)', s):
    if sec.startswith(f'[{m}]'):
        sec=re.sub(r'(?m)^ubatch-size = \d+$','ubatch-size = 512',sec)
    out.append(sec)
open(p,'w').write(''.join(out))
PY
done
echo "### phase3: ubatch now:" >&2
awk '/^\[/{s=$0} /ubatch-size/{print "    "s" "$0}' "$INI" >&2

systemctl --user restart llama-router.service
for i in $(seq 1 60); do sleep 5; curl -s -m 5 http://127.0.0.1:8100/v1/models >/dev/null 2>&1 && break; done
echo "### phase3: router back up" >&2

for M in $FAILED; do
  echo "### phase3: loading $M" >&2
  curl -s -m 1200 http://127.0.0.1:8100/v1/chat/completions -H 'Content-Type: application/json' \
    -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"ok\"}],\"max_tokens\":4}" >/dev/null
  timeout 5400 python3 speedprobe2.py "$M" 120000 >> speed_matrix_gemma4.jsonl
  echo "### phase3: done $M" >&2
done
echo "### PHASE3 COMPLETE" >&2
