#!/usr/bin/env python3
"""Measure prefill + generation speed at a controlled context depth.

Hits the router's /completion on :8100 so llama.cpp's own `timings` block is the
source of truth -- no wall-clock guessing, no pi overhead in the number.
"""
import json, sys, urllib.request

PORT = 8100
FILLER = ("The quick brown fox jumps over the lazy dog near the riverbank while "
          "seventeen curious herons observe the proceedings with mild interest. ")

def post(path, body, timeout=1800):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def measure(model, target_ctx, n_gen=128):
    # ~18 tokens per filler repetition; overshoot then let llama.cpp report actual
    reps = max(1, target_ctx // 18)
    prompt = (FILLER * reps) + "\n\nReply with a single word: ACK"
    d = post("/completion", {"model": model, "prompt": prompt, "n_predict": n_gen,
                             "temperature": 0, "cache_prompt": False, "ignore_eos": True})
    t = d.get("timings", {})
    return {
        "prompt_n":      t.get("prompt_n"),
        "prefill_tok_s": round(t.get("prompt_per_second") or 0, 1),
        "gen_n":         t.get("predicted_n"),
        "gen_tok_s":     round(t.get("predicted_per_second") or 0, 2),
        "prefill_ms":    round(t.get("prompt_ms") or 0, 1),
        "gen_ms":        round(t.get("predicted_ms") or 0, 1),
        # speculative-decoding counters, present only when --spec-type != none
        "draft_n":       t.get("draft_n"),
        "draft_acc":     t.get("draft_n_accepted"),
    }

if __name__ == "__main__":
    model = sys.argv[1]
    depths = [int(x) for x in sys.argv[2].split(",")]
    for d in depths:
        try:
            r = measure(model, d)
            print(json.dumps({"model": model, "target_ctx": d, **r}), flush=True)
        except Exception as e:
            print(json.dumps({"model": model, "target_ctx": d, "error": str(e)[:200]}), flush=True)
