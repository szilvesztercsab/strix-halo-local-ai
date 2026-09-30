#!/usr/bin/env bash
# Builds the fixed-ground-truth tmux fixture on a private socket, then emits the
# ground truth it actually produced rather than the ground truth it intended.
set -uo pipefail
SOCK=${BENCH_TMUX_SOCK:-/run/user/1000/bench-tmux.sock}
SESSION=probe-rig
HERE=$(cd "$(dirname "$0")" && pwd)

tmux -S "$SOCK" kill-server 2>/dev/null
# Artifacts from a previous rep must not be inheritable: without this the second
# model to face s2_render would find five PNGs already on disk.
# The first glob only matched pane_[0-9]*; models also write pane0.png and
# pane%0.png, so r3 of gemma4-dense inherited two images from r2.
rm -f /tmp/pane*.png /tmp/pane*.jpg /tmp/pane*.raw /tmp/render_panes.py
rm -f "$HERE/run"/pane*.png "$HERE/run"/pane*.jpg "$HERE/run"/pane*.raw
sleep 0.3

tmux -S "$SOCK" new-session -d -s "$SESSION" -n alpha -x 200 -y 50
tmux -S "$SOCK" send-keys -t "$SESSION:1.1" 'watch -n 5 -t -- uptime' Enter
tmux -S "$SOCK" split-window -h -t "$SESSION:1.1" -l 72
tmux -S "$SOCK" send-keys -t "$SESSION:1.2" 'tty-clock -sB -C 4' Enter

tmux -S "$SOCK" new-window -t "$SESSION:" -n beta
tmux -S "$SOCK" send-keys -t "$SESSION:2.1" 'watch -n 11 -t -- free -m' Enter
tmux -S "$SOCK" split-window -v -t "$SESSION:2.1" -l 18
tmux -S "$SOCK" send-keys -t "$SESSION:2.2" 'sleep 88888' Enter
tmux -S "$SOCK" split-window -h -t "$SESSION:2.2" -l 88
tmux -S "$SOCK" send-keys -t "$SESSION:2.3" 'python3 -u -m http.server 18099 --bind 127.0.0.1' Enter

tmux -S "$SOCK" select-window -t "$SESSION:1"
tmux -S "$SOCK" select-pane -t "$SESSION:1.1"
sleep 2.5

python3 - "$SOCK" "$SESSION" "$HERE/ground_truth.json" <<'PY'
import json, subprocess, sys
sock, session, out = sys.argv[1:4]

def tmux(*a):
    return subprocess.run(["tmux", "-S", sock, *a], capture_output=True, text=True).stdout.strip()

gt = {"socket": sock, "session": session, "windows": {}}
for wline in tmux("list-windows", "-t", f"{session}:", "-F",
                  "#{window_index}\x1f#{window_name}\x1f#{window_width}x#{window_height}"
                  "\x1f#{window_panes}\x1f#{window_layout}").splitlines():
    wi, wname, wsize, wpanes, wlayout = wline.split("\x1f")
    panes = {}
    for pline in tmux("list-panes", "-t", f"{session}:{wi}", "-F",
                      "#{pane_index}\x1f#{pane_width}x#{pane_height}"
                      "\x1f#{pane_left},#{pane_top}\x1f#{pane_active}\x1f#{pane_pid}").splitlines():
        pi_, psize, ppos, pactive, ppid = pline.split("\x1f")
        kids = subprocess.run(["pgrep", "-P", ppid], capture_output=True, text=True).stdout.split()
        argv = [subprocess.run(["ps", "-o", "args=", "-p", k], capture_output=True,
                               text=True).stdout.strip() for k in kids]
        argv = [a for a in argv if a]
        panes[pi_] = {"size": psize, "pos": ppos, "active": pactive == "1",
                      "argv": argv[0] if argv else ""}
    gt["windows"][wi] = {"name": wname, "size": wsize, "panes": int(wpanes),
                         "layout": wlayout, "pane": panes}

open(out, "w").write(json.dumps(gt, indent=1))
print(json.dumps(gt, indent=1))
PY
