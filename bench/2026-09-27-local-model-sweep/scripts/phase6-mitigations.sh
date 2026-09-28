#!/usr/bin/env bash
# Phase 6: apply the gemma4 deep-context crash mitigations. RUN ONLY AFTER THE
# BENCHMARKS FINISH. Does NOT reboot -- user reboots himself.
#
# Root cause (measured 2026-09-27): amdgpu.lockup_timeout defaults to 2000 ms.
# Any single compute dispatch exceeding 2 s has its queue killed. gemma4 at
# micro-batch 2048 over 166,658 tokens of KV exceeds it, so the kernel reads a
# legitimately slow shader as a hang:
#   ring comp_1.1.1 timeout, signaled seq=5129218, emitted seq=5129221
# The Q4 run produced 63 ring timeouts in ~2 minutes and escalated to two full
# MODE2 GPU resets; the Q8_0 run produced one, recovered by a queue reset.
# This is NOT a memory fault and NOT density-related -- README's "dense models
# past ~53k" framing is wrong.
set -euo pipefail
cd "$(dirname "$0")"
TS=$(date +%Y%m%d-%H%M%S)

### 1. Kernel: give the compute ring 20 s, leave graphics responsive at 2 s.
LIM=/etc/default/limine
if grep -q 'amdgpu.lockup_timeout' "$LIM"; then
  echo "### limine already carries amdgpu.lockup_timeout -- skipping"
else
  sudo cp -a "$LIM" "$LIM.bak-$TS"
  echo "### backed up $LIM -> $LIM.bak-$TS"
  # append next to the existing ttm line so the GPU knobs stay together
  sudo sed -i '/ttm.pages_limit/a KERNEL_CMDLINE[default]+=" amdgpu.lockup_timeout=2000,20000,2000,2000"' "$LIM"
  echo "### new cmdline lines:"; grep -n 'KERNEL_CMDLINE' "$LIM"
fi

echo "### regenerating boot entries"
sudo limine-update
echo "### verifying the generated boot config carries the new parameter:"
HITS=$(sudo grep -rl 'lockup_timeout' /boot 2>/dev/null | head -5)
if [ -z "$HITS" ]; then
  echo "!!! lockup_timeout is NOT in any file under /boot."
  echo "!!! DO NOT REBOOT until this is understood -- the edit did not reach the bootloader."
  echo "!!! Rollback: sudo cp -a $LIM.bak-$TS $LIM && sudo limine-update"
  exit 1
fi
echo "$HITS" | while read -r f; do echo "    found in $f"; sudo grep -o 'amdgpu.lockup_timeout=[0-9,]*' "$f" | head -1 | sed 's/^/      /'; done
echo "### current running value (will differ until reboot):"
echo "    /sys/module/amdgpu/parameters/lockup_timeout = '$(cat /sys/module/amdgpu/parameters/lockup_timeout)'"

### 2. Router: pin the gemma4 Mixture-of-Experts sections to micro-batch 512.
INI=/home/user/.config/llama-router/models.ini
cp -a "$INI" "$INI.bak-$TS"
python3 - <<'PY'
import re
p='/home/user/.config/llama-router/models.ini'
s=open(p).read(); out=[]
for sec in re.split(r'(?m)^(?=\[)', s):
    name=sec.split(']')[0][1:] if sec.startswith('[') else ''
    if name.startswith('gemma4'):
        sec=re.sub(r'(?m)^ubatch-size = \d+$','ubatch-size = 512',sec)
    out.append(sec)
open(p,'w').write(''.join(out))
PY
echo "### micro-batch per section:"
awk '/^\[/{s=$0} /ubatch-size/{printf "    %-20s %s\n", s, $3}' "$INI"

echo
echo "### PHASE6 COMPLETE -- kernel change staged, NOT rebooted."
echo "### Reboot at your convenience to activate amdgpu.lockup_timeout."
echo "### Rollback: sudo cp -a $LIM.bak-$TS $LIM && sudo limine-update"
