#!/usr/bin/env bash
# Load each model with the normalized settings and prove it answers. Memory is
# read while the model is resident, not estimated.
for M in "$@"; do
  T0=$(date '+%Y-%m-%d %H:%M:%S')
  R=$(curl -s -m 600 http://127.0.0.1:8100/v1/chat/completions \
        -H 'Content-Type: application/json' \
        -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply with the single word READY\"}],\"max_tokens\":12}")
  OK=$(echo "$R" | python3 -c "import json,sys;d=json.load(sys.stdin);c=d['choices'][0]['message'];print('OK' if (c.get('content') or c.get('reasoning_content')) else 'EMPTY')" 2>/dev/null || echo FAIL)
  P=$(pgrep -x llama-server | while read -r p; do echo "$(awk '/VmRSS/{print $2}' /proc/$p/status 2>/dev/null) $p"; done | sort -rn | head -1 | cut -d' ' -f2)
  RSS=$([ -n "$P" ] && awk '/VmRSS/{printf "%.1f", $2/1024/1024}' /proc/$P/status)
  GTT=$(awk '{printf "%.1f", $1/1024/1024/1024}' /sys/class/drm/card1/device/mem_info_gtt_used 2>/dev/null)
  FREE=$(free -g | awk 'NR==2{print $7}')
  ERR=$(journalctl --user -u llama-router --since "$T0" --no-pager 2>/dev/null | grep -icE 'out of memory|failed to allocate|ErrorOutOfDeviceMemory|cannot be used')
  printf "%-18s %-6s RSS=%-6s GTT=%-6s avail=%-4sGi  alloc_errors=%s\n" "$M" "$OK" "${RSS}Gi" "${GTT}Gi" "$FREE" "$ERR"
done
