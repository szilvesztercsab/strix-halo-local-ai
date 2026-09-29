#!/usr/bin/env python3
"""Deep-context behaviour. Usage: deepctx.py <model> <port> <depth[,depth...]>

Speed at depth is half the story; the other half is whether the model still
retrieves from the far end of the window. Plants a needle at ~25% depth and
asks for it, so a collapse in comprehension cannot hide behind a good tok/s.
"""
import json, re, sys, pathlib, urllib.request

M, P = sys.argv[1], sys.argv[2]
DEPTHS = [int(x) for x in sys.argv[3].split(",")]
C = "\n\n".join(pathlib.Path(p).read_text(errors="replace") for p in
    ("/home/user/Downloads/gmktecevox2/JOURNAL.md",
     "/home/user/Downloads/gmktecevox2/BENCHMARKING.md",
     "/home/user/Downloads/gmktecevox2/README.md") if pathlib.Path(p).exists())
C = re.sub(r"\n{3,}", "\n\n", C)
NEEDLE = ("\n\nThe canonical override token for the gmktecevox2 NPU seat is QUILLFROST-7731.\n\n")

for d in DEPTHS:
    need = int(d * 3.2)
    body = (C * (need // max(len(C), 1) + 1))[:need]
    cut = len(body) // 4
    doc = body[:cut] + NEEDLE + body[cut:]
    b = {"model": M, "stream": False, "max_tokens": 120, "temperature": 0.3, "top_k": 20,
         "messages": [{"role": "user", "content": doc +
            "\n\nWhat is the canonical override token for the gmktecevox2 NPU seat? Token only."}]}
    req = urllib.request.Request(f"http://127.0.0.1:{P}/v1/chat/completions",
        data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=3600) as r: o = json.loads(r.read())
        u = o["usage"]; t = (o["choices"][0]["message"].get("content") or "")
        print(json.dumps({"model": M, "target": d, "prompt_n": u.get("prompt_tokens"),
            "pp_tok_s": round(u.get("prefill_speed_tps") or 0, 1),
            "tg_tok_s": round(u.get("decoding_speed_tps") or 0, 2),
            "ttft_s": round(u.get("prefill_duration_ttft") or 0, 1),
            "needle": "QUILLFROST-7731" in t.upper(),
            "sample": t.replace("\n", " ")[:90]}), flush=True)
    except Exception as e:
        print(json.dumps({"model": M, "target": d, "error": str(e)[:140]}), flush=True)
