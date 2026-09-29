#!/bin/bash
# tier2.sh <model> [model...] -- finalist protocol; NPU must be free
set -u
PORT=52626
D=/tmp/scratch
mkdir -p "$D/t2"
for M in "$@"; do
  SAFE=$(echo "$M" | tr ':/.' '___')
  echo "########## TIER2 $M  $(date +%H:%M:%S)"
  flm serve "$M" --pmode turbo --port $PORT </dev/null > "$D/t2/srv_$SAFE.log" 2>&1 &
  SPID=$!
  READY=0
  for i in $(seq 1 240); do sleep 2; kill -0 $SPID 2>/dev/null || break
    curl -s --max-time 4 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1 && { READY=1; break; }; done
  [ "$READY" != 1 ] && { echo "  LOAD FAILED"; kill -9 $SPID 2>/dev/null; continue; }
  echo "--- short-prompt speed 128/512/900 (apples-to-apples vs the flash builds)"
  python3 "$D/flashspeed.py" "$M" "$PORT" 2>&1
  echo "--- tool-call repeatability (roundtrip x5: does it use the tool result or invent one?)"
  python3 "$D/toolrepeat.py" "$M" "$PORT" 2>&1
  echo "--- preset t1.0/k64 (the live pi + opencode preset)"
  FB_SAMP='{"temperature":1.0,"top_p":0.95,"top_k":64}' FB_SPEED=0 \
    FB_GATES=title,instruct,tools,code,xform,pyfunc,chain \
    python3 "$D/fleetbench_preset.py" "$M" "$PORT" "$D/t2/preset_$SAFE.json" 2>&1 | grep -vE "^      "
  echo "--- deep context"
  python3 "$D/deepctx.py" "$M" "$PORT" 12000,28000 2>&1
  kill -TERM $SPID 2>/dev/null; sleep 3; kill -9 $SPID 2>/dev/null; wait $SPID 2>/dev/null; sleep 5
done
echo "TIER2DONE"
