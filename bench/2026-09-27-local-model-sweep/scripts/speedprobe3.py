#!/usr/bin/env python3
"""Speed probe on REALISTIC text.

speedprobe.py fills context with one sentence repeated thousands of times and
suppresses end-of-sequence. That is the most favourable possible input for a
speculative draft head -- the continuation is trivially predictable, and the
98% acceptance it produced is an artifact of the filler, not a property of the
model. This variant fills context from the repo's own prose so the draft head
has to predict genuinely novel text, and it keeps a sample of what was
generated so the "was the output degenerate?" question is checkable rather
than asserted.
"""
import json, sys, urllib.request, pathlib, re

PORT = 8100
CORPUS = [pathlib.Path(p) for p in (
    "/home/user/Downloads/gmktecevox2/JOURNAL.md",
    "/home/user/Downloads/gmktecevox2/BENCHMARKING.md",
    "/home/user/Downloads/gmktecevox2/README.md",
)]

def corpus_text():
    out = []
    for p in CORPUS:
        if p.exists():
            out.append(p.read_text(errors="replace"))
    t = "\n\n".join(out)
    # collapse tables/code fences -- keep it prose-like and token-dense
    return re.sub(r"\n{3,}", "\n\n", t)

BASE = corpus_text()

def post(path, body, timeout=3600):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def measure(model, target_ctx, n_gen=128):
    # ~3.6 chars/token on this corpus; overshoot and let llama.cpp report actual
    need = int(target_ctx * 3.6)
    body = (BASE * (need // len(BASE) + 1))[:need] if need > len(BASE) else BASE[:need]
    prompt = body + "\n\nContinue the technical discussion above in the same style.\n\n"
    d = post("/completion", {"model": model, "prompt": prompt, "n_predict": n_gen,
                             "temperature": 0, "cache_prompt": False, "ignore_eos": True})
    t = d.get("timings", {})
    gen = d.get("content", "") or ""
    # degeneracy check: how much of the output is a single repeated line?
    lines = [l.strip() for l in gen.splitlines() if l.strip()]
    top = max((lines.count(l) for l in set(lines)), default=0)
    return {
        "prompt_n":      t.get("prompt_n"),
        "prefill_tok_s": round(t.get("prompt_per_second") or 0, 1),
        "gen_n":         t.get("predicted_n"),
        "gen_tok_s":     round(t.get("predicted_per_second") or 0, 2),
        "prefill_ms":    round(t.get("prompt_ms") or 0, 1),
        "gen_ms":        round(t.get("predicted_ms") or 0, 1),
        "draft_n":       t.get("draft_n"),
        "draft_acc":     t.get("draft_n_accepted"),
        "uniq_lines":    len(set(lines)),
        "max_line_reps": top,
        "sample":        gen[:220],
    }

if __name__ == "__main__":
    model = sys.argv[1]
    for d in [int(x) for x in sys.argv[2].split(",")]:
        try:
            print(json.dumps({"model": model, "target_ctx": d, "corpus": "repo-prose", **measure(model, d)}), flush=True)
        except Exception as e:
            print(json.dumps({"model": model, "target_ctx": d, "corpus": "repo-prose", "error": str(e)[:200]}), flush=True)
