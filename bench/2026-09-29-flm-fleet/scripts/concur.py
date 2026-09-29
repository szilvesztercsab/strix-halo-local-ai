#!/usr/bin/env python3
"""NPU-vs-iGPU contention. Usage: concur.py <flm_model> <flm_port> <router_model>

The seat's whole premise is that it works WHILE the iGPU roster is busy. This
measures NPU decode tok/s idle, then again with a sustained llama.cpp generation
running on the iGPU, and reports the ratio.
"""
import json, sys, threading, time, urllib.request

FM, FP, RM = sys.argv[1], sys.argv[2], sys.argv[3]

def post(url, body, timeout=1800):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def npu_run():
    d = post(f"http://127.0.0.1:{FP}/v1/chat/completions",
        {"model": FM, "stream": False, "max_tokens": 300, "temperature": 0.3, "top_k": 20,
         "messages": [{"role": "user", "content":
            "Write about 250 words on why unified memory bandwidth bounds local LLM decode."}]})
    u = d["usage"]
    return round(u.get("decoding_speed_tps") or 0, 2), u.get("completion_tokens")

stop = threading.Event()
load_stats = []

def igpu_load():
    while not stop.is_set():
        try:
            d = post("http://127.0.0.1:8100/v1/chat/completions",
                {"model": RM, "stream": False, "max_tokens": 700, "temperature": 0.3,
                 "messages": [{"role": "user", "content":
                    "Write a detailed 600-word technical essay on cache-oblivious algorithms."}]})
            load_stats.append(d.get("usage", {}).get("completion_tokens"))
        except Exception as e:
            load_stats.append("err:" + str(e)[:40]); time.sleep(2)

print("warming npu..."); npu_run()
idle = [npu_run() for _ in range(3)]
print("idle  tg:", [x[0] for x in idle])

print("warming router (%s) ..." % RM)
try:
    post("http://127.0.0.1:8100/v1/chat/completions",
         {"model": RM, "max_tokens": 8, "messages": [{"role": "user", "content": "hi"}]})
except Exception as e:
    print("router warm failed:", str(e)[:120]); sys.exit(1)

t = threading.Thread(target=igpu_load, daemon=True); t.start()
time.sleep(10)
busy = [npu_run() for _ in range(3)]
stop.set()
print("busy  tg:", [x[0] for x in busy])
i = sum(x[0] for x in idle) / 3; b = sum(x[0] for x in busy) / 3
print(json.dumps({"flm_model": FM, "router_model": RM, "idle_tg": round(i, 2),
                  "busy_tg": round(b, 2), "retention_pct": round(100 * b / i, 1),
                  "igpu_reqs_done": len(load_stats)}))
