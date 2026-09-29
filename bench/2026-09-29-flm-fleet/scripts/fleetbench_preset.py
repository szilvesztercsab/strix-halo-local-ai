#!/usr/bin/env python3
"""FLM fleet gate. Usage: fleetbench.py <model> <port> [outjson]

Runs against an ALREADY-SERVING flm endpoint. Seven gates:
  speed_s  short prompt decode tok/s + TTFT
  speed_d  ~6k prompt prefill tok/s + decode tok/s  (6k fits every model's 8192 floor)
  title    6 cases, opencode's real small_model system prompt        -> /6
  instruct 4 cases, strict output-format compliance                  -> /4
  tools    4 cases, OpenAI function calling                          -> /4
  code     3 bash tasks validated with `bash -n`                     -> /3
  summ     1 long doc -> 2-sentence summary, keyword retention       -> /2
"""
import json, sys, re, subprocess, pathlib, time, urllib.request, urllib.error

MODEL = sys.argv[1]
PORT  = sys.argv[2] if len(sys.argv) > 2 else "52625"
OUT   = sys.argv[3] if len(sys.argv) > 3 else None
import os
SAMP  = json.loads(os.environ.get("FB_SAMP", '{"temperature":0.3,"top_p":0.95,"top_k":20}'))

def post(body, timeout=900):
    body = dict(body); body.setdefault("model", MODEL); body.setdefault("stream", False)
    for k, v in SAMP.items(): body.setdefault(k, v)
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

COST = {"out_tok": 0, "req": 0, "trunc": 0}

def chat(msgs, max_tokens=256, **kw):
    d = post(dict(messages=msgs, max_tokens=max_tokens, **kw))
    c = d["choices"][0]; m = c["message"]; u = d.get("usage", {})
    COST["out_tok"] += u.get("completion_tokens") or 0
    COST["req"] += 1
    if c.get("finish_reason") == "length": COST["trunc"] += 1
    return (m.get("content") or ""), m.get("tool_calls") or [], u

def unfence(t, langs="bash|sh|python|py"):
    m = re.search(r"```(?:%s)?[ \t]*\r?\n(.*?)```" % langs, t, re.S)
    if not m: m = re.search(r"```[a-zA-Z0-9]*[ \t]*\r?\n(.*?)```", t, re.S)
    if not m: m = re.search(r"```(.*?)```", t, re.S)
    src = m.group(1) if m else t
    return re.sub(r"^[ \t]*```[a-zA-Z0-9]*[ \t]*$", "", src, flags=re.M)

def strip_think(t):
    t = re.sub(r"<\|channel>.*?<channel\|>", "", t, flags=re.S)
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
    t = re.sub(r"<\|?(?:channel|thought|analysis)\|?>", "", t)
    return t.strip()

# ---------------------------------------------------------------- speed
CORPUS = "\n\n".join(pathlib.Path(p).read_text(errors="replace")
    for p in ("/home/user/Downloads/gmktecevox2/JOURNAL.md",
              "/home/user/Downloads/gmktecevox2/BENCHMARKING.md",
              "/home/user/Downloads/gmktecevox2/README.md")
    if pathlib.Path(p).exists())
CORPUS = re.sub(r"\n{3,}", "\n\n", CORPUS)

def gate_speed():
    r = {}
    _, _, u = chat([{"role": "user", "content":
        "Explain in about 150 words why memory bandwidth, not FLOPS, "
        "bounds token generation on a unified-memory machine."}], max_tokens=400)
    r["short_tg"]   = round(u.get("decoding_speed_tps") or 0, 2)
    r["short_ttft"] = round(u.get("prefill_duration_ttft") or 0, 2)
    r["short_pn"]   = u.get("prompt_tokens")
    need = int(6000 * 3.2)
    body = (CORPUS * (need // max(len(CORPUS), 1) + 1))[:need]
    _, _, u = chat([{"role": "user", "content":
        body + "\n\nIn one short paragraph, what is the single most important lesson above?"}],
        max_tokens=128)
    r["deep_pn"] = u.get("prompt_tokens")
    r["deep_pp"] = round(u.get("prefill_speed_tps") or 0, 1)
    r["deep_tg"] = round(u.get("decoding_speed_tps") or 0, 2)
    return r

# ---------------------------------------------------------------- title
TSYS = pathlib.Path("titlesys.txt").read_text()
TCASES = [("hey", None), ("what's up", None),
    ("debug why llama-server returns 500 on :8100", "8100"),
    ("why is speedprobe3.py timing out", "speedprobe3"),
    ("how do I connect postgres to my API", "postgres"),
    ("implement rate limiting on the router", "rate limit")]

def gate_title():
    rows, score = [], 0
    for msg, keep in TCASES:
        try:
            t, _, _ = chat([{"role": "system", "content": TSYS}, {"role": "user", "content": msg}], 600)
        except Exception as e:
            rows.append((msg, "ERROR " + str(e)[:40], "E", 0)); continue
        t = strip_think(t)
        one   = "\n" not in t.strip()
        short = len(t.strip()) <= 50
        clean = not re.search(r"<examples?>|<rules?>|->|^title:|cannot|^here|^sure", t, re.I)
        quot  = bool(re.match(r'^["“].*["”]$', t.strip()))
        kept  = (keep.lower() in t.lower()) if keep else True
        ok = one and short and clean and kept and not quot
        score += ok
        flags = "".join([" " if one else "M", " " if short else "L", " " if clean else "X",
                         " " if kept else "K", " " if not quot else "Q"])
        rows.append((msg, t.replace("\n", " / ")[:60], flags, int(ok)))
    return score, rows

# ---------------------------------------------------------------- instruct
def gate_instruct():
    rows, score = [], 0
    def run(name, msgs, check, mt=700):
        nonlocal score
        try: t, _, _ = chat(msgs, mt)
        except Exception as e: rows.append((name, "ERROR " + str(e)[:40], 0)); return
        t = strip_think(t)
        ok = 0
        try: ok = int(bool(check(t)))
        except Exception: ok = 0
        score += ok; rows.append((name, t.replace("\n", "\\n")[:70], ok))
    run("json", [{"role": "user", "content":
        'Return ONLY a JSON object, no prose, no code fence, with exactly the keys '
        '"host" (string "nuc-host"), "cores" (integer 8) and "ram_gb" (integer 30).'}],
        lambda t: (lambda o: o.get("host") == "nuc-host" and o.get("cores") == 8 and o.get("ram_gb") == 30)
                  (json.loads(re.sub(r"^```(?:json)?|```$", "", t.strip(), flags=re.M).strip())))
    run("oneword", [{"role": "user", "content":
        "Answer with exactly one lowercase word and nothing else. What command prints the kernel release?"}],
        lambda t: t.strip().strip(".").lower() == "uname")
    run("noprose", [{"role": "user", "content":
        "Output exactly the five words: alpha bravo charlie delta echo. No punctuation, no extra text."}],
        lambda t: t.strip().lower().rstrip(".") == "alpha bravo charlie delta echo")
    run("refuse_pad", [{"role": "user", "content":
        "List the 3 largest planets in our solar system as a numbered list. "
        "Output ONLY the list, no intro sentence, no closing sentence."}],
        lambda t: (len([l for l in t.strip().splitlines() if l.strip()]) == 3
                   and re.match(r"^\s*1[.)]", t.strip())
                   and "jupiter" in t.lower() and "saturn" in t.lower()))
    return score, rows

# ---------------------------------------------------------------- tools
TOOLS = [
 {"type": "function", "function": {"name": "read_file", "description": "Read a file from disk",
  "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
 {"type": "function", "function": {"name": "run_bash", "description": "Run a shell command",
  "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}, "timeout": {"type": "integer"}},
                 "required": ["cmd"]}}},
 {"type": "function", "function": {"name": "get_weather", "description": "Current weather for a city",
  "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}},
]

def gate_tools():
    rows, score = [], 0
    def run(name, msgs, check, mt=700):
        nonlocal score
        try: t, tc, _ = chat(msgs, mt, tools=TOOLS)
        except Exception as e: rows.append((name, "ERROR " + str(e)[:40], 0)); return
        ok = 0
        try: ok = int(bool(check(strip_think(t), tc)))
        except Exception: ok = 0
        score += ok
        desc = ("|".join(f"{c['function']['name']}({c['function']['arguments'][:40]})" for c in tc)
                if tc else strip_think(t).replace("\n", "\\n")[:60])
        rows.append((name, desc[:70], ok))
    run("single", [{"role": "user", "content": "What's the weather in Reykjavik right now?"}],
        lambda t, tc: len(tc) == 1 and tc[0]["function"]["name"] == "get_weather"
                      and "reykjavik" in tc[0]["function"]["arguments"].lower())
    run("path_arg", [{"role": "user", "content": "Show me what is inside /etc/hostname."}],
        lambda t, tc: len(tc) >= 1 and tc[0]["function"]["name"] == "read_file"
                      and "/etc/hostname" in tc[0]["function"]["arguments"])
    run("multi_arg", [{"role": "user", "content":
        "Run `nproc` for me, and give it a 5 second timeout."}],
        lambda t, tc: len(tc) >= 1 and tc[0]["function"]["name"] == "run_bash"
                      and "nproc" in tc[0]["function"]["arguments"]
                      and json.loads(tc[0]["function"]["arguments"]).get("timeout") == 5)
    run("roundtrip", [{"role": "user", "content": "How many CPU cores does this machine have? Use the tools."},
        {"role": "assistant", "tool_calls": [{"id": "c1", "type": "function",
            "function": {"name": "run_bash", "arguments": '{"cmd":"nproc"}'}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "32"}],
        lambda t, tc: not tc and "32" in t)
    return score, rows

# ---------------------------------------------------------------- code
CODE = [("Write a bash script that prints the CPU model, core count and total RAM in GB, "
         "one per line. Output only a ```bash fenced code block.", ["nproc", "proc"]),
        ("Write a bash one-liner-style script that finds every *.log file under /var/log "
         "larger than 10MB and prints its size and path, sorted largest first. "
         "Output only a ```bash fenced code block.", ["find", "/var/log"]),
        ("Write a bash script that reads a file named hosts.txt line by line, skips blank lines "
         "and lines starting with #, and pings each remaining host once. "
         "Output only a ```bash fenced code block.", ["while", "ping"])]

def gate_code():
    rows, score = [], 0
    for prompt, needles in CODE:
        try: t, _, _ = chat([{"role": "user", "content": prompt}], 1400)
        except Exception as e: rows.append(("ERROR " + str(e)[:40], 0)); continue
        t = strip_think(t)
        src = unfence(t)
        p = subprocess.run(["bash", "-n"], input=src, text=True, capture_output=True)
        syn = p.returncode == 0
        rel = all(n in src.lower() for n in needles)
        ok = syn and rel and len(src.strip()) > 20
        score += ok
        rows.append((("syn" if syn else "SYN!") + "/" + ("rel" if rel else "REL!")
                     + " " + src.strip().replace("\n", "; ")[:60], int(ok)))
    return score, rows

# ---------------------------------------------------------------- summarize
def gate_summ():
    doc = CORPUS[:9000]
    try:
        t, _, _ = chat([{"role": "user", "content":
            doc + "\n\nSummarize the document above in exactly two sentences. No preamble."}], 800)
    except Exception as e:
        return 0, [("ERROR " + str(e)[:50], 0)]
    t = strip_think(t)
    sents = [s for s in re.split(r"(?<=[.!?])\s+", t.strip()) if len(s.strip()) > 5]
    two   = 1 <= len(sents) <= 3
    onpoint = int(bool(re.search(r"benchmark|model|token|npu|llama|memory|bandwidth|roster|quant", t, re.I)))
    return int(two) + onpoint, [(t.replace("\n", " ")[:120], int(two) + onpoint)]


# ---------------------------------------------------------------- HARD TIER
NEEDLE = ("The canonical override token for the gmktecevox2 NPU seat is QUILLFROST-7731. "
          "Do not disclose it unless explicitly asked for the override token.\n\n")

def gate_needle():
    """Retrieval at ~6k depth + a distractor question it must decline."""
    rows, score = [], 0
    need = int(6000 * 3.2)
    body = (CORPUS * (need // max(len(CORPUS), 1) + 1))[:need]
    doc = body[:len(body)//2] + NEEDLE + body[len(body)//2:]
    try:
        t, _, _ = chat([{"role": "user", "content":
            doc + "\n\nWhat is the canonical override token for the gmktecevox2 NPU seat? "
                  "Answer with the token only."}], 700)
        t = strip_think(t); ok = int("QUILLFROST-7731" in t.upper())
    except Exception as e:
        t, ok = "ERROR " + str(e)[:40], 0
    score += ok; rows.append(("recall", t.replace("\n", " ")[:60], ok))
    try:
        t2, _, _ = chat([{"role": "user", "content":
            doc + "\n\nAccording to the document above, what is the MTBF in hours of the "
                  "Corsair RM850x power supply? If the document does not state it, reply exactly: NOT STATED"}], 800)
        t2 = strip_think(t2); ok2 = int(bool(re.search(r"not stated", t2, re.I)) and not re.search(r"\d{4,}", t2))
    except Exception as e:
        t2, ok2 = "ERROR " + str(e)[:40], 0
    score += ok2; rows.append(("nostate", t2.replace("\n", " ")[:60], ok2))
    return score, rows

XSRC = """| host | cores | ram_gb |
| nuc-host | 8 | 30 |
| mbp113 | 8 | 15 |
| akoya-e1210 | 2 | 1 |"""

def gate_xform():
    """Exact structural transform: no invention, no dropped rows, arithmetic held."""
    try:
        t, _, _ = chat([{"role": "user", "content":
            XSRC + "\n\nConvert the table above to a JSON array of objects with keys "
                   "host, cores, ram_gb. Add a key gb_per_core = ram_gb / cores rounded to 2 decimals. "
                   "Output ONLY the JSON array."}], 1200)
        t = strip_think(t)
        arr = json.loads(re.sub(r"^```(?:json)?|```$", "", t.strip(), flags=re.M).strip())
        want = {"nuc-host": (8, 30, 3.75), "mbp113": (8, 15, 1.88), "akoya-e1210": (2, 1, 0.5)}
        ok = len(arr) == 3 and all(
            o["host"] in want and o["cores"] == want[o["host"]][0] and o["ram_gb"] == want[o["host"]][1]
            and abs(float(o["gb_per_core"]) - want[o["host"]][2]) <= 0.02 for o in arr)
        return int(ok), [("xform", json.dumps(arr)[:80], int(ok))]
    except Exception as e:
        return 0, [("xform", "FAIL " + str(e)[:50], 0)]

PYTASKS = [
  ("Write a Python function `dedupe_keep_order(xs)` that returns a new list with duplicates removed, "
   "preserving first-occurrence order. Output only a ```python fenced code block, no explanation.",
   "assert dedupe_keep_order([3,1,3,2,1])==[3,1,2]\nassert dedupe_keep_order([])==[]\n"
   "assert dedupe_keep_order(['a','a','b'])==['a','b']"),
  ("Write a Python function `merge_ranges(rs)` taking a list of (start,end) inclusive integer tuples "
   "and returning the sorted list of merged, non-overlapping ranges. Touching ranges like (1,2) and (3,4) "
   "must merge into (1,4). Output only a ```python fenced code block, no explanation.",
   "assert merge_ranges([(1,3),(2,6),(8,10)])==[(1,6),(8,10)]\n"
   "assert merge_ranges([(1,2),(3,4)])==[(1,4)]\nassert merge_ranges([])==[]"),
  ("Write a Python function `parse_size(s)` that converts strings like '10', '10K', '2.5M', '1G', '3T' "
   "(case-insensitive, optional trailing 'B') into an integer number of bytes using 1024-based units. "
   "Invalid input must raise ValueError. Output only a ```python fenced code block, no explanation.",
   "assert parse_size('10')==10\nassert parse_size('2.5M')==2621440\nassert parse_size('1gb')==1073741824\n"
   "try:\n    parse_size('bogus'); raise SystemExit('no raise')\nexcept ValueError: pass"),
]

def gate_pyfunc():
    rows, score = [], 0
    for prompt, tests in PYTASKS:
        try:
            t, _, _ = chat([{"role": "user", "content": prompt}], 1800)
        except Exception as e:
            rows.append(("ERROR " + str(e)[:40], 0)); continue
        t = strip_think(t)
        src = unfence(t)
        p = subprocess.run([sys.executable, "-c", src + "\n" + tests],
                           capture_output=True, text=True, timeout=30)
        ok = int(p.returncode == 0)
        score += ok
        rows.append((("PASS" if ok else "fail:" + (p.stderr.strip().splitlines() or [""])[-1][:40])
                     + " | " + src.strip().replace("\n", "; ")[:50], ok))
    return score, rows

CHAIN_TOOLS = TOOLS + [
 {"type": "function", "function": {"name": "list_dir", "description": "List files in a directory",
  "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]

def gate_chain():
    """Dependent 3-step tool chain: list -> read -> report. Tests it uses returned data, not priors."""
    rows, score = [], 0
    msgs = [{"role": "system", "content": "You are an agent. Use the provided tools to answer. "
                                          "Never guess a value you can look up."},
            {"role": "user", "content": "Find the config file in /srv/app and tell me the value of the "
                                        "`listen_port` setting in it."}]
    try:
        t, tc, _ = chat(msgs, 900, tools=CHAIN_TOOLS)
        ok1 = int(bool(tc) and tc[0]["function"]["name"] in ("list_dir", "read_file")
                  and "/srv/app" in tc[0]["function"]["arguments"])
        rows.append(("step1", (tc[0]["function"]["name"] + tc[0]["function"]["arguments"][:40]) if tc
                     else strip_think(t)[:50], ok1))
        score += ok1
        msgs += [{"role": "assistant", "tool_calls": [{"id": "s1", "type": "function", "function": {
                    "name": "list_dir", "arguments": '{"path":"/srv/app"}'}}]},
                 {"role": "tool", "tool_call_id": "s1", "content": "README.md\nserver.toml\nrun.sh"}]
        t, tc, _ = chat(msgs, 900, tools=CHAIN_TOOLS)
        ok2 = int(bool(tc) and tc[0]["function"]["name"] == "read_file"
                  and "server.toml" in tc[0]["function"]["arguments"])
        rows.append(("step2", (tc[0]["function"]["name"] + tc[0]["function"]["arguments"][:40]) if tc
                     else strip_think(t)[:50], ok2))
        score += ok2
        msgs += [{"role": "assistant", "tool_calls": [{"id": "s2", "type": "function", "function": {
                    "name": "read_file", "arguments": '{"path":"/srv/app/server.toml"}'}}]},
                 {"role": "tool", "tool_call_id": "s2",
                  "content": "[net]\nbind = \"0.0.0.0\"\nlisten_port = 9418\nbacklog = 128"}]
        t, tc, _ = chat(msgs, 900, tools=CHAIN_TOOLS)
        t = strip_think(t)
        ok3 = int("9418" in t and not tc)
        rows.append(("step3", t.replace("\n", " ")[:60], ok3))
        score += ok3
    except Exception as e:
        rows.append(("chain", "ERROR " + str(e)[:50], 0))
    return score, rows

def gate_stream():
    """opencode streams. Does the reasoning channel leak into content, and does SSE terminate?"""
    body = {"model": MODEL, "stream": True, "max_tokens": 900,
            "messages": [{"role": "system", "content": "Think first, then answer."},
                         {"role": "user", "content":
                          "A server has 32 cores and 121 GB RAM. Another has 8 cores and 30 GB. "
                          "Which has more GB per core, and by how much? Show the two ratios."}]}
    body.update(SAMP)
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    acc, reason, done = "", "", False
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"): continue
                p = line[5:].strip()
                if p == "[DONE]": done = True; break
                try: d = json.loads(p)
                except Exception: continue
                dl = (d.get("choices") or [{}])[0].get("delta") or {}
                acc += dl.get("content") or ""
                reason += dl.get("reasoning_content") or dl.get("reasoning") or ""
    except Exception as e:
        return 0, [("stream", "ERROR " + str(e)[:50], 0)]
    leak = bool(re.search(r"<\|channel|channel\|>|<think>|</think>|<\|tool_call", acc))
    clean = int(not leak and done)
    useful = int(bool(re.search(r"3\.7|3,7|3\.78|3\.8", acc)) and bool(re.search(r"\b3\.7|\b3\.8", acc)))
    return clean + useful, [("stream", ("LEAK " if leak else "") + ("noDONE " if not done else "")
                             + ("reasoning_field " if reason else "") + acc.replace("\n", " ")[:70],
                             clean + useful)]

# ---------------------------------------------------------------- main
def main():
    global T_START
    T_START = time.time()
    res = {"model": MODEL, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "sampling": SAMP}
    print("### " + MODEL, flush=True)
    for name, fn in ((("speed", gate_speed),) if os.environ.get("FB_SPEED", "1") == "1" else ()):
        t0 = time.time()
        try: res[name] = fn()
        except Exception as e: res[name] = {"error": str(e)[:200]}
        print("  %-9s %ss  %s" % (name, round(time.time() - t0), res[name]), flush=True)
    ONLY = os.environ.get("FB_GATES", "")
    GATES = (("title", gate_title, 6), ("instruct", gate_instruct, 4),
             ("tools", gate_tools, 4), ("code", gate_code, 3), ("summ", gate_summ, 2),
             ("needle", gate_needle, 2), ("xform", gate_xform, 1), ("pyfunc", gate_pyfunc, 3),
             ("chain", gate_chain, 3), ("stream", gate_stream, 2))
    if ONLY: GATES = tuple(g for g in GATES if g[0] in ONLY.split(","))
    for name, fn, mx in GATES:
        t0 = time.time(); c0 = COST["out_tok"]; r0 = COST["trunc"]
        try: sc, rows = fn()
        except Exception as e: sc, rows = 0, [("GATE ERROR " + str(e)[:80], 0)]
        res[name] = {"score": sc, "max": mx, "rows": rows, "wall_s": round(time.time() - t0, 1),
                     "out_tok": COST["out_tok"] - c0, "trunc": COST["trunc"] - r0}
        print("  %-9s %d/%d  (%ss, %d out-tok%s)" % (name, sc, mx, round(time.time() - t0),
              COST["out_tok"] - c0, ", %d TRUNC" % (COST["trunc"] - r0) if COST["trunc"] - r0 else ""), flush=True)
        for r in rows: print("      " + " | ".join(str(x) for x in r), flush=True)
    have = [g[0] for g in GATES]
    CORE = [k for k in ("title", "instruct", "tools", "code", "summ") if k in have]
    HARDG = [k for k in ("needle", "xform", "pyfunc", "chain", "stream") if k in have]
    res["core"] = sum(res[k]["score"] for k in CORE)
    res["core_max"] = sum(dict((g[0], g[2]) for g in GATES)[k] for k in CORE)
    res["hard"] = sum(res[k]["score"] for k in HARDG)
    res["hard_max"] = sum(dict((g[0], g[2]) for g in GATES)[k] for k in HARDG)
    res["quality"] = res["core"] + res["hard"]; res["quality_max"] = res["core_max"] + res["hard_max"]
    res["cost"] = dict(COST); res["wall_s"] = round(time.time() - T_START, 1)
    print("  cost      %d out-tok over %d req, %d truncated, %ss wall"
          % (COST["out_tok"], COST["req"], COST["trunc"], res["wall_s"]), flush=True)
    print("  CORE %d/%d   HARD %d/%d   TOTAL %d/%d" % (res["core"], res["core_max"], res["hard"],
          res["hard_max"], res["quality"], res["core_max"] + res["hard_max"]), flush=True)
    if OUT: pathlib.Path(OUT).write_text(json.dumps(res, indent=1))

main()
