#!/bin/bash
# runfleet.sh <model> [model...]   -- NPU is exclusive; caller must stop flm.service first
set -u
PORT=52626
D=/tmp/scratch
mkdir -p "$D/fleet"
for M in "$@"; do
  SAFE=$(echo "$M" | tr ':/.' '___')
  echo "########## $M  $(date +%H:%M:%S)"
  T0=$(date +%s.%N)
  flm serve "$M" --pmode turbo --port $PORT </dev/null > "$D/fleet/srv_$SAFE.log" 2>&1 &
  SPID=$!
  READY=0
  for i in $(seq 1 240); do
    sleep 2
    kill -0 $SPID 2>/dev/null || { echo "  SERVE DIED after $((i*2))s"; break; }
    if curl -s --max-time 4 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1; then READY=1; break; fi
  done
  if [ "$READY" != 1 ]; then
    echo "  LOAD FAILED"; tail -6 "$D/fleet/srv_$SAFE.log" | sed 's/^/    /'
    kill -9 $SPID 2>/dev/null; wait $SPID 2>/dev/null; sleep 4; continue
  fi
  curl -s --max-time 900 "http://127.0.0.1:$PORT/v1/chat/completions" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}],\"max_tokens\":4,\"stream\":false}" >/dev/null 2>&1
  T1=$(date +%s.%N)
  RSS=$(awk '/RssAnon/{print $2}' /proc/$SPID/status 2>/dev/null)
  LOAD_S=$(awk -v a="$T0" -v b="$T1" 'BEGIN{printf "%.1f", b-a}')
  RSS_G=$(awk -v r="${RSS:-0}" 'BEGIN{printf "%.2f", r/1048576}')
  echo "  load_s=$LOAD_S  rss_gib=$RSS_G  pid=$SPID"
  python3 "$D/fleetbench.py" "$M" "$PORT" "$D/fleet/fb_$SAFE.json" 2>&1
  RSS2=$(awk '/RssAnon/{print $2}' /proc/$SPID/status 2>/dev/null)
  RSS2_G=$(awk -v r="${RSS2:-0}" 'BEGIN{printf "%.2f", r/1048576}')
  echo "  rss_after=$RSS2_G"
  python3 "$D/annotate.py" "$D/fleet/fb_$SAFE.json" "$LOAD_S" "$RSS_G" "$RSS2_G"
  kill -TERM $SPID 2>/dev/null; sleep 3; kill -9 $SPID 2>/dev/null; wait $SPID 2>/dev/null
  sleep 5
done
echo "RUNFLEETDONE"
