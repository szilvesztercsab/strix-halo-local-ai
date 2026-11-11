#!/usr/bin/env python3
"""True-depth sweep: prefill and decode speed at ~30k and ~100k real prompt tokens.

Each call is a fresh long prompt ending in a short generation request, so the
engine's own timings give prefill t/s (cold, no prompt-cache hit) and decode t/s
at that depth from one request. Token counts are the engine's prompt_tokens, not
the file label."""
import json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import harness as H

MODELS = sys.argv[1].split(",")
OUT = HERE.parent / "results" / "depth-sweep.json"
TASK = "\n\n---\n\nIgnore the above. Write 120 words of plain prose about tidal estuaries."
res = json.loads(OUT.read_text()) if OUT.exists() else {}
for m in MODELS:
    H.warm(m, timeout=900)
    rec = {}
    for label, f in (("30k", "hay_32000.txt"), ("100k", "hay_110000.txt")):
        hay = (HERE / "haystack" / f).read_text()
        r = H.chat(m, [{"role": "user", "content": hay + TASK}], max_tokens=600, timeout=1500)
        rec[label] = {k: r.get(k) for k in ("ok", "error", "wall_s", "prompt_tokens", "completion_tokens",
                                            "prompt_ts", "predict_ts", "finish")}
        rec[label]["llmhw"] = H.llmhw()
    res[m] = rec
    OUT.write_text(json.dumps(res, indent=1))
    print(m, {k: (v.get("prompt_tokens"), v.get("prompt_ts") and round(v["prompt_ts"]), v.get("predict_ts") and round(v["predict_ts"], 1)) for k, v in rec.items()}, flush=True)
