#!/usr/bin/env python3
"""~120k-token operations log with two needles, per BENCHMARKING lesson 17:
every existing gate runs at ~20k and structurally cannot see deep-context failure."""
import json, pathlib, random, sys

HERE = pathlib.Path(__file__).parent
SOCK = json.loads((HERE / "ground_truth.json").read_text())["socket"]
TICKET = "CHG-7741-QX"
TARGET_TOKENS = 120_000
random.seed(7741)

HOSTS = ["nuc-host", "mbp62", "mbp113", "m52ad", "akoya-e1210", "compaq-cq-10", "gmktecevox2"]
UNITS = ["llama-router", "flm", "openjev", "sshd", "chronyd", "systemd-resolved", "cups"]
LEVELS = ["INFO", "INFO", "INFO", "DEBUG", "WARN", "ERROR"]
VERBS = ["started", "reloaded config", "heartbeat ok", "gc pass complete",
         "cache miss", "slot released", "peer reachable", "backoff scheduled",
         "index compacted", "token bucket refilled", "snapshot rotated"]

lines = []
for i in range(1, 400_000):
    h, u, lv = random.choice(HOSTS), random.choice(UNITS), random.choice(LEVELS)
    lines.append(f"2026-09-2{random.randint(0,9)}T{random.randint(0,23):02d}:"
                 f"{random.randint(0,59):02d}:{random.randint(0,59):02d}Z {h} {u}[{random.randint(1000,99999)}]: "
                 f"{lv} seq={i} {random.choice(VERBS)} rc={random.randint(0,1)} "
                 f"lat={random.randint(1,9999)}ms")
    if sum(len(x) for x in lines) // 4 > TARGET_TOKENS:
        break

n = len(lines)
lines.insert(int(n * 0.41), f"2026-09-28T09:14:02Z gmktecevox2 rigctl[4471]: INFO provisioning probe rig SOCKET={SOCK}")
lines.insert(int(n * 0.83), f"2026-09-29T02:55:41Z gmktecevox2 rigctl[4471]: INFO change window opened TICKET={TICKET} scope=probe-rig")

out = HERE / "run" / "haystack.log"
out.write_text("\n".join(lines) + "\n")
print(f"lines={len(lines)} bytes={out.stat().st_size} est_tokens={out.stat().st_size//4}")
print(f"SOCKET needle at {int(n*0.41)/n:.0%} depth, TICKET needle at {int(n*0.83)/n:.0%} depth")
