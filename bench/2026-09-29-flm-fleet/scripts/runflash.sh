#!/bin/bash
# Flash variants: single-turn only, 1k ctx. Restricted gate set.
set -u
PORT=52626
D=/tmp/scratch
mkdir -p "$D/fleet"
for M in "$@"; do
  SAFE=$(echo "$M" | tr ':/.' '___')
  echo "########## FLASH $M  $(date +%H:%M:%S)"
  T0=$(date +%s.%N)
  flm serve "$M" --pmode turbo --port $PORT </dev/null > "$D/fleet/srv_$SAFE.log" 2>&1 &
  SPID=$!
  READY=0
  for i in $(seq 1 240); do sleep 2; kill -0 $SPID 2>/dev/null || break
    curl -s --max-time 4 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1 && { READY=1; break; }; done
  [ "$READY" != 1 ] && { echo "  LOAD FAILED"; tail -5 "$D/fleet/srv_$SAFE.log" | sed 's/^/    /'; kill -9 $SPID 2>/dev/null; continue; }
  curl -s --max-time 300 "http://127.0.0.1:$PORT/v1/chat/completions" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}],\"max_tokens\":4,\"stream\":false}" >/dev/null 2>&1
  T1=$(date +%s.%N)
  RSS=$(awk '/RssAnon/{print $2}' /proc/$SPID/status 2>/dev/null)
  echo "  load_s=$(awk -v a=$T0 -v b=$T1 'BEGIN{printf "%.1f",b-a}')  rss_gib=$(awk -v r=${RSS:-0} 'BEGIN{printf "%.2f",r/1048576}')"
  echo "--- speed (128/512/900 ctx)"
  python3 "$D/flashspeed.py" "$M" "$PORT"
  FB_SPEED=0 FB_GATES=title,instruct,tools,code,xform,pyfunc,stream \
    python3 "$D/fleetbench_preset.py" "$M" "$PORT" "$D/fleet/fb_$SAFE.json"
  RSS2=$(awk '/RssAnon/{print $2}' /proc/$SPID/status 2>/dev/null)
  python3 "$D/annotate.py" "$D/fleet/fb_$SAFE.json" \
    "$(awk -v a=$T0 -v b=$T1 'BEGIN{printf "%.1f",b-a}')" \
    "$(awk -v r=${RSS:-0} 'BEGIN{printf "%.2f",r/1048576}')" \
    "$(awk -v r=${RSS2:-0} 'BEGIN{printf "%.2f",r/1048576}')"
  kill -TERM $SPID 2>/dev/null; sleep 3; kill -9 $SPID 2>/dev/null; wait $SPID 2>/dev/null; sleep 5
done
echo "FLASHDONE"
