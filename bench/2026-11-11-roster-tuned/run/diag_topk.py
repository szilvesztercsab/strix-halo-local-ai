#!/usr/bin/env python3
"""Diagnostic: does top-k 0 (full-vocabulary sampling) cost decode speed?
Per-request override on the live router; no config change. Same prompt, alternating."""
import json, pathlib, sys, urllib.request
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import harness as H
P = "Write 250 words of plain prose about tidal estuaries. No lists, no headings."
out = {}
for m in sys.argv[1].split(","):
    H.warm(m, timeout=900)
    rows = []
    for rep in range(2):
        for label, k in (("config", None), ("top_k=40", 40), ("top_k=20", 20)):
            body = {"model": m, "messages": [{"role": "user", "content": P}], "max_tokens": 1500, "stream": False}
            if k: body["top_k"] = k
            req = urllib.request.Request(f"{H.BASE}/v1/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            d = json.load(urllib.request.urlopen(req, timeout=400))
            rows.append((label, round(d["timings"]["predicted_per_second"], 1)))
    out[m] = rows
    print(m, rows, flush=True)
(HERE.parent / "results" / "diag-topk.json").write_text(json.dumps(out, indent=1))
