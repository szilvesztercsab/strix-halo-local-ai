#!/usr/bin/env python3
"""Flash variants cap at 1k context and reject multi-turn, so the normal
speed gate's 6k probe cannot run. Measure at 128 / 512 / 900 instead."""
import json, sys, urllib.request, pathlib, re
M, P = sys.argv[1], sys.argv[2]
C = re.sub(r"\n{3,}", "\n\n", pathlib.Path("/home/user/Downloads/gmktecevox2/README.md").read_text(errors="replace"))
for depth in (128, 512, 900):
    filler = C[:int(depth * 3.2)]
    b = {"model": M, "stream": False, "max_tokens": 64, "temperature": 0.3, "top_k": 20,
         "messages": [{"role": "user", "content": filler + "\n\nSummarize in one sentence."}]}
    req = urllib.request.Request(f"http://127.0.0.1:{P}/v1/chat/completions",
        data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r: o = json.loads(r.read())
        u = o["usage"]
        print(json.dumps({"model": M, "target": depth, "prompt_n": u.get("prompt_tokens"),
            "pp_tok_s": round(u.get("prefill_speed_tps") or 0, 1),
            "tg_tok_s": round(u.get("decoding_speed_tps") or 0, 2),
            "ttft_s": round(u.get("prefill_duration_ttft") or 0, 3)}), flush=True)
    except Exception as e:
        print(json.dumps({"model": M, "target": depth, "error": str(e)[:120]}), flush=True)
