#!/usr/bin/env python3
"""Decode top-up: long-timeout decode on two prompt shapes for every model, plus
the nemotron MTP variant. Round 1 gave decode a few seconds' timeout on reasoning
models, so the cell timed out; this re-measures it with the time it needs."""
import json, pathlib, sys, time
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import harness as H

MODELS = sys.argv[1].split(",")
OUT = HERE.parent / "results" / "decode-topup.json"
PROMPTS = {"prose": "Write 250 words of plain prose about tidal estuaries. No lists, no headings.",
           "code": "Write a Python function that parses an ISO-8601 duration string into seconds, "
                   "with docstring and three doctests. Output only the code block."}
res = json.loads(OUT.read_text()) if OUT.exists() else {}
for m in MODELS:
    ls, w = H.warm(m, timeout=900)
    rec = {"load_s": ls, "runs": {}}
    for name, p in PROMPTS.items():
        for rep in (1, 2):
            r = H.chat(m, [{"role": "user", "content": p}], max_tokens=3000, timeout=420)
            rec["runs"][f"{name}{rep}"] = {k: r.get(k) for k in
                ("ok", "error", "wall_s", "completion_tokens", "predict_ts", "prompt_ts", "finish")}
            rec["runs"][f"{name}{rep}"]["reasoning_chars"] = len(r.get("reasoning") or "")
    rec["llmhw"] = H.llmhw()
    res[m] = rec
    OUT.write_text(json.dumps(res, indent=1))
    print(m, {k: (v["predict_ts"] and round(v["predict_ts"], 1)) for k, v in rec["runs"].items()}, flush=True)
