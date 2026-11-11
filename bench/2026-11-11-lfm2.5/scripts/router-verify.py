import json, sys, time, urllib.error, urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8100"
MODEL = sys.argv[2] if len(sys.argv) > 2 else "lfm2.5"

def post(body, timeout=900, stream=False):
    body = dict(body, model=MODEL)
    req = urllib.request.Request(BASE + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    t0 = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        if stream:
            return r.status, r, time.time() - t0
        return r.status, json.load(r), time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300].decode(errors="replace"), time.time() - t0

def msg(d):
    return (d.get("choices") or [{}])[0].get("message") or {}

out = {}

# 1. plain chat: does thinking land in reasoning_content, answer in content?
st, d, dt = post({"messages": [{"role": "user", "content": "What is 17 * 23? Answer with just the number."}],
                  "max_tokens": 1500, "temperature": 0})
m = msg(d) if st == 200 else {}
out["plain"] = {"http": st, "wall_s": round(dt, 1), "content": (m.get("content") or "")[:80],
                "reasoning_chars": len(m.get("reasoning_content") or ""),
                "finish": (d.get("choices") or [{}])[0].get("finish_reason") if st == 200 else None}
print("plain", out["plain"], flush=True)

# 2. reasoning_effort accept-set, one request per value
acc = {}
for v in ("none", "minimal", "low", "medium", "high", "xhigh", "max"):
    st, d, _ = post({"messages": [{"role": "user", "content": "Say ok."}], "max_tokens": 12,
                     "reasoning_effort": v})
    acc[v] = st
out["effort_http"] = acc
print("effort accept-set", acc, flush=True)

# 3. does effort change anything? identical prompt at temperature 0, low vs xhigh
PUZ = "A bat and a ball cost 1.10 total; the bat costs 1.00 more than the ball. Ball price in cents? Think briefly."
sizes = {}
for v in ("low", "xhigh"):
    st, d, _ = post({"messages": [{"role": "user", "content": PUZ}], "max_tokens": 2500,
                     "temperature": 0, "reasoning_effort": v})
    m = msg(d) if st == 200 else {}
    sizes[v] = {"http": st, "reasoning_chars": len(m.get("reasoning_content") or ""),
                "content": (m.get("content") or "")[:60]}
out["effort_effect"] = sizes
print("effort effect", sizes, flush=True)

# 4. enable_thinking=false: honoured?
st, d, _ = post({"messages": [{"role": "user", "content": "Say ok."}], "max_tokens": 200,
                 "temperature": 0, "chat_template_kwargs": {"enable_thinking": False}})
m = msg(d) if st == 200 else {}
out["enable_thinking_false"] = {"http": st, "reasoning_chars": len(m.get("reasoning_content") or "")}
print("enable_thinking=false", out["enable_thinking_false"], flush=True)

# 5. tool calling, multi-turn, OpenAI-style string arguments (what every harness sends)
TOOLS = [{"type": "function", "function": {
    "name": "get_weather", "description": "Current weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"},
                   "unit": {"type": "string", "enum": ["c", "f"]}}, "required": ["city"]}}}]
q = [{"role": "user", "content": "What's the weather in Oslo right now? Use the tool, unit celsius."}]
st, d, dt = post({"messages": q, "tools": TOOLS, "max_tokens": 2500, "temperature": 0})
tc = (msg(d).get("tool_calls") or []) if st == 200 else []
out["tool_turn1"] = {"http": st, "n_calls": len(tc),
                     "call": (tc[0]["function"] if tc else None),
                     "content": (msg(d).get("content") or "")[:80] if st == 200 else d}
print("tool turn1", out["tool_turn1"], flush=True)
if tc:
    q2 = q + [{"role": "assistant", "content": None, "tool_calls": [
                  {"id": tc[0].get("id") or "call_1", "type": "function",
                   "function": {"name": tc[0]["function"]["name"],
                                "arguments": tc[0]["function"]["arguments"]}}]},
              {"role": "tool", "tool_call_id": tc[0].get("id") or "call_1",
               "content": json.dumps({"city": "Oslo", "temp": 4, "unit": "c", "sky": "overcast"})}]
    st, d, dt = post({"messages": q2, "tools": TOOLS, "max_tokens": 2500, "temperature": 0})
    out["tool_turn2"] = {"http": st, "answer": (msg(d).get("content") or "")[:160] if st == 200 else d}
    print("tool turn2", out["tool_turn2"], flush=True)

# 6. streaming + tools: reassemble deltas the way a harness does
st, r, dt = post({"messages": q, "tools": TOOLS, "max_tokens": 2500, "temperature": 0, "stream": True},
                 stream=True)
calls, rs, ct = {}, 0, 0
if st == 200:
    for raw in r:
        line = raw.decode().strip()
        if not line.startswith("data: ") or line == "data: [DONE]":
            continue
        ch = (json.loads(line[6:]).get("choices") or [{}])[0].get("delta") or {}
        rs += len(ch.get("reasoning_content") or ""); ct += len(ch.get("content") or "")
        for t in ch.get("tool_calls") or []:
            c = calls.setdefault(t.get("index", 0), {"name": "", "args": ""})
            f = t.get("function") or {}
            c["name"] += f.get("name") or ""; c["args"] += f.get("arguments") or ""
out["stream_tools"] = {"http": st, "reasoning_chars": rs, "content_chars": ct, "calls": list(calls.values())}
print("stream tools", out["stream_tools"], flush=True)

# 7. prompt cache across turns of one conversation (hybrid conv layers: does reuse work?)
pad = ("The quick brown fox jumps over the lazy dog. " * 300)
base = [{"role": "user", "content": pad + "\nQuestion 1: name one colour."}]
st, d1, _ = post({"messages": base, "max_tokens": 600, "temperature": 0})
a1 = msg(d1).get("content") or "" if st == 200 else ""
t1 = (d1.get("timings") or {}) if st == 200 else {}
conv = base + [{"role": "assistant", "content": a1}, {"role": "user", "content": "Question 2: name another."}]
st, d2, _ = post({"messages": conv, "max_tokens": 600, "temperature": 0})
t2 = (d2.get("timings") or {}) if st == 200 else {}
out["cache"] = {"turn1": {k: t1.get(k) for k in ("prompt_n", "cache_n")},
                "turn2": {k: t2.get(k) for k in ("prompt_n", "cache_n")}}
print("cache", out["cache"], flush=True)

json.dump(out, open(sys.argv[3] if len(sys.argv) > 3 else "/dev/stdout", "w"), indent=1) if len(sys.argv) > 3 else None
print("VERIFY-DONE", flush=True)
