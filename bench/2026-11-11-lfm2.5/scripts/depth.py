import json, pathlib, sys, time, urllib.request, uuid
HD = pathlib.Path(sys.argv[1]); BASE = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8100"
def chat(prompt, max_tokens, timeout=1500):
    body = {"model": "lfm2.5", "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens}
    t0 = time.time()
    d = json.load(urllib.request.urlopen(urllib.request.Request(
        BASE + "/v1/chat/completions", json.dumps(body).encode(),
        {"Content-Type": "application/json"}), timeout=timeout))
    tm = d.get("timings") or {}
    return {"wall": round(time.time() - t0, 1), "prompt_n": tm.get("prompt_n"), "cache_n": tm.get("cache_n"),
            "prompt_ts": round(tm.get("prompt_per_second") or 0), "predict_ts": round(tm.get("predicted_per_second") or 0, 1),
            "out": d["usage"]["completion_tokens"], "draft": "%s/%s" % (tm.get("draft_n_accepted"), tm.get("draft_n"))}
print("%-12s %9s | %-34s | %s" % ("depth file", "ctx toks", "PREFILL (cold)", "DECODE at that depth (prompt cached)"))
for f in ("hay_32000.txt", "hay_110000.txt"):
    hay = (HD / f).read_text()
    nonce = "Session %s.\n" % uuid.uuid4().hex
    a = chat(nonce + hay + "\n\nReply with exactly the word: acknowledged", 24)
    b = chat(nonce + hay + "\n\nWrite 150 words of plain prose about tidal estuaries.", 600)
    print("%-12s %9d | prompt_n=%-7s %5s tok/s %5.1fs | decode %s tok/s (out=%d, draft %s, cache_n=%s)" % (
        f, (a["prompt_n"] or 0) + (a["cache_n"] or 0), a["prompt_n"], a["prompt_ts"], a["wall"],
        b["predict_ts"], b["out"], b["draft"], b["cache_n"]), flush=True)
