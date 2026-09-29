#!/usr/bin/env python3
"""Does `flm serve <chat> --embed 1` really co-reside, or does it swap?

Usage: embedtest.py <chat_model> <embed_model> <port>
Interleaves chat and embedding calls. If the NPU is swapping models, the
second chat call after an embedding call pays a reload and RSS climbs.
"""
import json, sys, time, urllib.request

CHAT, EMB, P = sys.argv[1], sys.argv[2], sys.argv[3]

def post(path, body, timeout=600):
    req = urllib.request.Request(f"http://127.0.0.1:{P}{path}",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read()), round(time.time() - t0, 3)

def chat_once(tag):
    d, t = post("/v1/chat/completions", {"model": CHAT, "stream": False, "max_tokens": 24,
        "temperature": 0.3, "messages": [{"role": "user", "content": "Name one Linux kernel subsystem."}]})
    u = d.get("usage", {})
    print(f"  chat  {tag:10} {t:6.3f}s  tg={u.get('decoding_speed_tps', 0):.2f} tok/s")
    return t

def embed_once(tag, n=1):
    texts = ["The NPU shares LPDDR5X with the iGPU on Strix Halo."] * n
    try:
        d, t = post("/v1/embeddings", {"model": EMB, "input": texts})
    except Exception as e:
        print(f"  embed {tag:10} FAILED {str(e)[:70]}")
        return None, None
    vecs = d.get("data", [])
    dim = len(vecs[0]["embedding"]) if vecs and "embedding" in vecs[0] else None
    print(f"  embed {tag:10} {t:6.3f}s  n={len(vecs)} dim={dim}")
    return t, dim

print("=== interleave: chat / embed / chat / embed-batch / chat")
a = chat_once("warm")
b = chat_once("baseline")
embed_once("single")
c = chat_once("after-emb")
embed_once("batch8", 8)
d_ = chat_once("after-batch")
print(json.dumps({"chat_baseline_s": b, "chat_after_embed_s": c, "chat_after_batch_s": d_,
                  "swap_suspected": bool(c > b * 3 or d_ > b * 3)}))
