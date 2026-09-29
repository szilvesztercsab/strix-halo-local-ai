#!/usr/bin/env python3
"""The 12B answered '8' when the tool returned '32'. One sample cannot tell a
defect from a dice roll, so run the round-trip five times and count."""
import json, sys, urllib.request
M, P = sys.argv[1], sys.argv[2]
TOOLS = [{"type": "function", "function": {"name": "run_bash", "description": "Run a shell command",
  "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}, "required": ["cmd"]}}}]
MSGS = [{"role": "user", "content": "How many CPU cores does this machine have? Use the tools."},
        {"role": "assistant", "tool_calls": [{"id": "c1", "type": "function",
            "function": {"name": "run_bash", "arguments": '{"cmd":"nproc"}'}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "32"}]
ok = 0; outs = []
for i in range(5):
    b = {"model": M, "messages": MSGS, "tools": TOOLS, "max_tokens": 300, "stream": False,
         "temperature": 0.3, "top_p": 0.95, "top_k": 20}
    req = urllib.request.Request(f"http://127.0.0.1:{P}/v1/chat/completions",
        data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r: d = json.loads(r.read())
        t = (d["choices"][0]["message"].get("content") or "").strip()
        good = "32" in t and "8 CPU" not in t
        ok += good; outs.append(("OK " if good else "BAD") + " " + t.replace("\n", " ")[:70])
    except Exception as e:
        outs.append("ERR " + str(e)[:60])
for o in outs: print("   ", o)
print(json.dumps({"model": M, "roundtrip_pass": ok, "n": 5}))
