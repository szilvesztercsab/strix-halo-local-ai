#!/usr/bin/env bash
# usage: run.sh <label> [extra sd-cli flags...]   (stop sd-server first; same model/flags as the service)
set -u
L=$1; shift
M=$HOME/Models/sdcpp/flux

/usr/bin/sd-cli --diffusion-model $M/flux1-dev-q8_0.gguf --vae $M/ae.safetensors --clip_l $M/clip_l.safetensors --t5xxl $M/t5xxl_fp16.safetensors \
  --flash-attn on -p "a weathered lighthouse on a rocky coast at dusk, crashing waves, warm light in the window, photorealistic, fine detail" \
  --cfg-scale 1 --guidance 3.5 --steps 20 -W 768 -H 768 -s 42 --sampling-method euler -o raw/$L.png "$@" > raw/$L.log 2>&1
grep -h "generate_image completed" raw/$L.log | sed "s/.*completed in/$L /" | tee -a raw/times.txt
