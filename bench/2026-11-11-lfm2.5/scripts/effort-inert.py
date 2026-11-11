import hashlib, json, urllib.request
def post(body):
    req = urllib.request.Request("http://127.0.0.1:8100/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=300))
msgs = [{"role": "user", "content": "A bat and a ball cost 1.10 total; the bat costs 1.00 more than the ball. Ball price in cents? Think briefly."}]
for v in (None, "low", "low", "low", "medium", "medium", "high", "high", "minimal", "none", None):
    b = {"model": "lfm2.5", "messages": msgs, "max_tokens": 2500, "temperature": 0}
    if v: b["reasoning_effort"] = v
    d = post(b); m = d["choices"][0]["message"]; t = d.get("timings") or {}
    h = hashlib.md5(((m.get("reasoning_content") or "") + (m.get("content") or "")).encode()).hexdigest()[:6]
    print("%-8s %s reason=%4d  prompt_n=%s cache_n=%s draft=%s/%s" % (v, h, len(m.get("reasoning_content") or ""),
          t.get("prompt_n"), t.get("cache_n"), t.get("draft_n_accepted"), t.get("draft_n")), flush=True)
