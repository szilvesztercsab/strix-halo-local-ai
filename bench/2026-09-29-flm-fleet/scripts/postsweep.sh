#!/bin/bash
D=/tmp/scratch
cd "$D/scratchpad" || exit 1
until grep -q SWEEPADONE "$D/tasks/bzr4jurto.output"; do sleep 30; done
echo "=== sweep complete $(date +%H:%M) — starting post-sweep protocol"
sleep 5

echo; echo "########## EMBED CO-RESIDENCY TEST"
flm serve gemma4-it:e2b --embed 1 --pmode turbo --port 52626 </dev/null > "$D/scratchpad/t2/srv_embed.log" 2>&1 &
EP=$!
for i in $(seq 1 180); do sleep 2; kill -0 $EP 2>/dev/null || break
  curl -s --max-time 4 "http://127.0.0.1:52626/v1/models" >/dev/null 2>&1 && break; done
sleep 3
echo "  RssAnon after load: $(awk '/RssAnon/{printf "%.2f GiB", $2/1048576}' /proc/$EP/status 2>/dev/null)"
python3 embedtest.py gemma4-it:e2b embed-gemma:300m 52626 2>&1
echo "  RssAnon after test: $(awk '/RssAnon/{printf "%.2f GiB", $2/1048576}' /proc/$EP/status 2>/dev/null)"
kill -TERM $EP 2>/dev/null; sleep 3; kill -9 $EP 2>/dev/null; wait $EP 2>/dev/null; sleep 5

echo; echo "########## TIER 2 FINALISTS"
./tier2.sh gemma4-it:e2b gemma4-it:e4b qwen3.6-moe:35b-a3b 2>&1

echo; echo "########## CONTENTION: NPU decode while iGPU is saturated"
flm serve gemma4-it:e2b --pmode turbo --port 52626 </dev/null > "$D/scratchpad/t2/srv_concur.log" 2>&1 &
CP=$!
for i in $(seq 1 180); do sleep 2; kill -0 $CP 2>/dev/null || break
  curl -s --max-time 4 "http://127.0.0.1:52626/v1/models" >/dev/null 2>&1 && break; done
python3 concur.py gemma4-it:e2b 52626 tiel-coder 2>&1
kill -TERM $CP 2>/dev/null; sleep 3; kill -9 $CP 2>/dev/null; wait $CP 2>/dev/null; sleep 3

echo; echo "########## RESTORING THE SEAT"
systemctl --user start flm.service && sleep 8 && systemctl --user is-active flm.service
curl -s --max-time 10 http://127.0.0.1:52625/v1/models >/dev/null 2>&1 && echo "  52625 UP — seat restored" || echo "  52625 STILL DOWN"
echo "POSTSWEEPDONE"
