#!/usr/bin/env bash
# Append the mistral-small4 section once its (sharded) weights are on disk.
# llama.cpp is given the FIRST shard; it discovers the rest itself.
set -uo pipefail
INI=/home/user/.config/llama-router/models.ini
grep -q '^\[mistral-small4\]$' "$INI" && { echo "### mistral section already present"; exit 0; }
FIRST=$(find /home/user/Models/mistral-small4 -name '*UD-Q4_K_S*00001-of-*.gguf' | head -1)
[ -z "$FIRST" ] && FIRST=$(find /home/user/Models/mistral-small4 -name '*UD-Q4_K_S*.gguf' | sort | head -1)
[ -z "$FIRST" ] && { echo "### mistral weights not found — section NOT added"; exit 1; }
MMPROJ=$(find /home/user/Models/mistral-small4 -name 'mmproj-F16.gguf' | head -1)
cat >> "$INI" <<INI_EOF

[mistral-small4]
# Mistral-Small-4-119B-2603: 119.4B total, 128 experts / top-4, 36 layers, NO
# sliding window, Apache-2.0. This is the ONLY MoE Mistral currently ships --
# everything they make in the 20-35B roster class (Devstral-Small-2-24B,
# Magistral-Small 24B, Ministral-3-14B) is dense. So it is the Mistral MoE, but
# it is a 119B model sitting beside 26-35B ones; read the comparison accordingly.
#
# ctx capped to 131072, NOT the 1,048,576 its config advertises. At 36 global-
# attention layers the KV for a 1M window does not fit beside 64.70 GiB of
# weights inside 105.35 GiB of GTT, of which openjev already holds ~16 GiB.
# This model cannot co-reside with anything; the router is --models-max 1 so that
# is handled, but do not start a second server while it is resident.
#
# ubatch 512 like every other new section: the amdgpu compute watchdog is 2000 ms
# and this is the largest model on the box, so its dispatches are the longest.
model = $FIRST
$( [ -n "$MMPROJ" ] && echo "mmproj = $MMPROJ" )
load-mode = none
reasoning = auto
ctx-size = 131072
flash-attn = 1
gpu-layers = 999
parallel = 1
batch-size = 2048
ubatch-size = 512
metrics = true
temp = 1.0
top-p = 1.0
min-p = 0
slot-save-path = /home/user/.local/share/llama-slots
INI_EOF
echo "### mistral-small4 section appended (model = $FIRST)"
