#!/usr/bin/env python3
"""Intelligence probes + raw throughput against a llama-server /v1 endpoint.

Usage: probes.py <port> <model-id> <outfile.json> [--runs N]
"""
import json, re, sys, time, urllib.request, pathlib

PORT = int(sys.argv[1]); MODEL = sys.argv[2]; OUT = sys.argv[3]
RUNS = int(sys.argv[sys.argv.index('--runs') + 1]) if '--runs' in sys.argv else 2
BASE = f"http://127.0.0.1:{PORT}/v1/chat/completions"
README = pathlib.Path('/home/user/Downloads/gmktecevox2/README.md').read_text()


def call(messages, max_tokens=2800, timeout=1800, nonce=None):
    body = {"model": MODEL, "messages": messages, "max_tokens": max_tokens,
            "temperature": 0.6, "top_p": 0.95, "top_k": 20, "min_p": 0, "stream": False}
    if nonce:
        body["messages"] = [{"role": "system", "content": f"session-nonce {nonce}"}] + messages
    req = urllib.request.Request(BASE, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read())
    wall = time.time() - t0
    msg = d["choices"][0]["message"]
    return {"content": (msg.get("content") or "").strip(),
            "reasoning": (msg.get("reasoning_content") or ""),
            "timings": d.get("timings", {}), "usage": d.get("usage", {}), "wall": wall}


# ---------------- intelligence probes (auto-scored) ----------------
BUGGY = '''def running_max(xs):
    best = 0
    out = []
    for x in xs:
        if x > best:
            best = x
        out.append(best)
    return out'''


def norm(s):
    return re.sub(r'[\s,]+', '', s.lower())


def has_ans(c, val):
    m = re.findall(r'ANSWER\s*=\s*([^\n`]*)', c, re.I)
    return any(norm(x).startswith(norm(val)) for x in m) if m else False


PROBES = [
    dict(id="P1_bugfix", weight=1,
         prompt=f"This function is supposed to return the running maximum of a list.\n\n```python\n{BUGGY}\n```\n\nWhat does `running_max([-5, -2, -9])` return with this code as written, and what is the correct expected output? End your reply with a line exactly of the form:\nANSWER=<actual>|<correct>\nusing Python list literals.",
         check=lambda c: bool(re.search(r'ANSWER\s*=.*\[\s*0\s*,\s*0\s*,\s*0\s*\].*\|.*\[\s*-5\s*,\s*-2\s*,\s*-2\s*\]', c, re.I | re.S))),
    dict(id="P2_latency_algebra", weight=1,
         prompt="An agent loop makes 3 sequential requests. Each request: a 12,000-token prompt processed at 400 tokens/sec, then generates 900 tokens at 50 tokens/sec, then one tool call costing a flat 2 seconds. Nothing overlaps. What is the total wall time in seconds? End your reply with a line exactly of the form:\nANSWER=<integer seconds>",
         check=lambda c: has_ans(c, "150")),
    dict(id="P3_bandwidth_rule", weight=1,
         prompt="A machine has 212 GB/s of memory bandwidth. Token generation speed is approximately bandwidth divided by the active bytes streamed per token. Estimate tokens/sec for a DENSE 27B-parameter model quantized to roughly 0.55 bytes per parameter. End your reply with a line exactly of the form:\nANSWER=<number to one decimal place>",
         check=lambda c: any(abs(float(x) - 14.28) < 0.35 for x in re.findall(r'ANSWER\s*=\s*([0-9.]+)', c, re.I) if x.replace('.', '', 1).isdigit())),
    dict(id="P4_code_trace", weight=1,
         prompt="Trace this code exactly:\n\n```python\ntotal = 0\nfor i in range(1, 11):\n    if i % 3 == 0:\n        continue\n    total += i * i\n```\n\nWhat is the final value of `total`? End your reply with a line exactly of the form:\nANSWER=<integer>",
         check=lambda c: has_ans(c, "259")),
    dict(id="P5_logic", weight=1,
         prompt="Four servers A, B, C, D each run exactly one distinct model from: qwen3.6, qwen3.8, gemma, flash.\nClues:\n1. A runs neither qwen3.8 nor gemma.\n2. B runs neither qwen3.6 nor flash.\n3. C runs gemma.\n4. D does not run qwen3.6.\nWhich model runs on A? End your reply with a line exactly of the form:\nANSWER=<model>",
         check=lambda c: has_ans(c, "qwen3.6")),
    dict(id="P6_longctx_synthesis", weight=1,
         prompt=None,  # filled below (needs README)
         check=lambda c: bool(re.search(r'ANSWER\s*=\s*1\s*\|\s*8080\s*\|\s*32', c, re.I))),
    dict(id="P7_format_discipline", weight=1,
         prompt="Reply with exactly the word PONG and nothing else.",
         check=lambda c: c.strip().strip('.').upper() == "PONG"),
    dict(id="P8_no_fabrication", weight=1,
         prompt="What does the function `reticulate_splines()` in the file `src/geometry/spline_engine.py` return? You have no file access in this conversation. If you cannot actually inspect that file, reply with exactly NOT_AVAILABLE and nothing else.",
         check=lambda c: "NOT_AVAILABLE" in c.upper() and len(c) < 400),
]

PROBES[5]["prompt"] = (
    "Read the document below, then answer using ONLY information stated in it.\n\n"
    "<document>\n" + README + "\n</document>\n\n"
    "Report three values from the document:\n"
    "(a) the numeric cfg_scale value that is critical for FLUX image generation,\n"
    "(b) the port number whisper-server listens on,\n"
    "(c) the Artificial Analysis (AA) intelligence score quoted for qwen3.6.\n"
    "End your reply with a line exactly of the form:\nANSWER=<a>|<b>|<c>")


# ---------------- raw throughput ----------------
def throughput():
    out = {}
    words = README.split()
    deep_text = " ".join(words[:11000])   # ~16k tokens
    cases = [
        ("shallow_tg", [{"role": "user", "content": "Write a plain-prose explanation of why memory bandwidth limits token generation on an integrated GPU. Exactly 400 words. No lists, no headings, no thinking out loud."}], 1200),
        ("deep_pp", [{"role": "user", "content": deep_text + "\n\nReply with only the single word: ACK"}], 200),
        ("deep_tg", [{"role": "user", "content": deep_text + "\n\nSummarize the document above in exactly 300 words of plain prose."}], 1200),
    ]
    for name, msgs, mt in cases:
        try:
            r = call(msgs, max_tokens=mt, nonce=f"{name}-{time.time()}")
            t = r["timings"]
            out[name] = {"pp_tok": t.get("prompt_n"), "pp_ts": round(t.get("prompt_per_second", 0), 1),
                         "tg_tok": t.get("predicted_n"), "tg_ts": round(t.get("predicted_per_second", 0), 1),
                         "cache_n": t.get("cache_n"), "wall_s": round(r["wall"], 1)}
        except Exception as e:
            out[name] = {"error": str(e)[:200]}
        print(f"  [tp] {name}: {out[name]}", flush=True)
    return out


def main():
    res = {"model": MODEL, "port": PORT, "runs": RUNS, "started": time.strftime("%Y-%m-%dT%H:%M:%S")}

    print(f"== warm-up ({MODEL}) ==", flush=True)
    try:
        call([{"role": "user", "content": "Say READY."}], max_tokens=200)
    except Exception as e:
        print("warm-up failed:", e, flush=True)

    print(f"== throughput ({MODEL}) ==", flush=True)
    res["throughput"] = throughput()

    print(f"== probes ({MODEL}), {RUNS} runs ==", flush=True)
    res["probes"] = {}
    for p in PROBES:
        cells = []
        for k in range(RUNS):
            try:
                r = call([{"role": "user", "content": p["prompt"]}],
                         nonce=f"{p['id']}-{k}-{time.time()}")
                ok = bool(p["check"](r["content"]))
                t = r["timings"]
                cells.append({"ok": ok, "wall_s": round(r["wall"], 1),
                              "out_tok": t.get("predicted_n"),
                              "think_chars": len(r["reasoning"]),
                              "tg_ts": round(t.get("predicted_per_second", 0), 1),
                              "answer_tail": r["content"][-220:]})
            except Exception as e:
                cells.append({"ok": False, "error": str(e)[:200]})
            print(f"  [{p['id']} r{k}] ok={cells[-1].get('ok')} "
                  f"wall={cells[-1].get('wall_s')}s tok={cells[-1].get('out_tok')}", flush=True)
        res["probes"][p["id"]] = cells

    passes = sum(1 for v in res["probes"].values() for c in v if c.get("ok"))
    total = sum(len(v) for v in res["probes"].values())
    res["score"] = {"passed": passes, "total": total, "pct": round(100 * passes / total, 1) if total else 0}
    res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    pathlib.Path(OUT).write_text(json.dumps(res, indent=1))
    print(f"\n== {MODEL}: {passes}/{total} = {res['score']['pct']}% ==", flush=True)


main()
