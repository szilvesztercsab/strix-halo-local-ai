#!/usr/bin/env python3
"""Round 2 - HARD discriminating probes (round 1 hit a 100% ceiling on 2 models).

Usage: hardprobes.py <port> <model-id> <outfile.json> [--runs N]
"""
import json, re, sys, time, urllib.request, pathlib

PORT = int(sys.argv[1]); MODEL = sys.argv[2]; OUT = sys.argv[3]
RUNS = int(sys.argv[sys.argv.index('--runs') + 1]) if '--runs' in sys.argv else 2
BASE = f"http://127.0.0.1:{PORT}/v1/chat/completions"
README = pathlib.Path('/home/user/Downloads/gmktecevox2/README.md').read_text()


def call(messages, max_tokens=4096, timeout=2400, nonce=None):
    body = {"model": MODEL, "messages": messages, "max_tokens": max_tokens,
            "temperature": 0.6, "top_p": 0.95, "top_k": 20, "min_p": 0, "stream": False}
    if nonce:
        body["messages"] = [{"role": "system", "content": f"session-nonce {nonce}"}] + messages
    req = urllib.request.Request(BASE, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read())
    msg = d["choices"][0]["message"]
    return {"content": (msg.get("content") or "").strip(),
            "reasoning": (msg.get("reasoning_content") or ""),
            "timings": d.get("timings", {}), "wall": time.time() - t0}


def ans(c):
    m = re.findall(r'ANSWER\s*=\s*([^\n`]*)', c, re.I)
    return m[-1].strip() if m else ""


def norm(s):
    return re.sub(r"[\s'\"\[\]]+", '', s.lower())


ALIAS = '''def build(rows):
    tmpl = {"tags": []}
    out = []
    for r in rows:
        d = dict(tmpl)
        d["name"] = r
        d["tags"].append(r.upper())
        out.append(d)
    return out'''

TRACE = '''def f(n):
    seen = set()
    x = n
    steps = 0
    while x not in seen:
        seen.add(x)
        x = (x * 3 + 1) % 17
        steps += 1
    return steps, x'''

PROBES = [
    dict(id="H1_aliasing", prompt=f"```python\n{ALIAS}\n```\n\nCall `build([\"a\", \"b\"])`. Across the two returned dicts, how many DISTINCT list objects are referenced by the `\"tags\"` key, and what is the final value of `out[0][\"tags\"]`?\nEnd with a line exactly of the form:\nANSWER=<count>|<list literal>",
         check=lambda c: norm(ans(c)).startswith("1|a,b")),
    dict(id="H2_two_model_rate", prompt="Model X is a 120B-total / 6B-active MoE. Model Y is 27B dense. Both are quantized at 0.55 bytes per parameter. Memory bandwidth is 212 GB/s. Assume theoretical tg = bandwidth / (active_params x bytes_per_param), and that real-world throughput is 45% of theoretical. Which model is faster in real terms, and by what whole-number factor (divide the faster real rate by the slower and round DOWN to an integer)?\nEnd with a line exactly of the form:\nANSWER=<X or Y>|<integer factor>",
         check=lambda c: norm(ans(c)).startswith("x|4")),
    dict(id="H3_port_puzzle", prompt="Five servers A, B, C, D, E are each assigned exactly one distinct port from: 8080, 8081, 8090, 8091, 8092.\nClues:\n1. A's port number is higher than C's.\n2. B is assigned 8090.\n3. D's port is exactly 1 greater than A's.\n4. E is assigned neither 8080 nor 8092.\nAssign every server.\nEnd with a line exactly of the form:\nANSWER=<A>|<B>|<C>|<D>|<E>",
         check=lambda c: norm(ans(c)) == "8091|8090|8080|8092|8081"),
    dict(id="H4_gtt_budget", prompt="A llama.cpp server is launched with `-c 262144` and `--parallel 4` on a GPU memory budget of 105 GiB. The model weights need 90 GiB. Each parallel slot reserves 8 GiB of KV cache at full context. Compute the total GiB required, and state whether it fits in the budget.\nEnd with a line exactly of the form:\nANSWER=<total GiB>|<FITS or OVERFLOWS>",
         check=lambda c: norm(ans(c)).startswith("122|overflows")),
    dict(id="H5_longctx_multihop", prompt=None,
         check=lambda c: norm(ans(c)).startswith("27648|548|99")),
    dict(id="H6_strict_format", prompt="Reply with exactly three lines and absolutely no other text, no numbering, no code fences:\nLine 1: the word ALPHA spelled backwards, uppercase.\nLine 2: the number of letters in the word \"benchmark\" multiplied by 3.\nLine 3: the third letter of the English alphabet, uppercase.",
         check=lambda c: [l.strip() for l in c.strip().splitlines() if l.strip()] == ["AHPLA", "27", "C"]),
    dict(id="H7_avg_rate_trap", prompt="A request has a 30,000-token prompt processed at 900 tokens/sec, then generates 200 tokens at 50 tokens/sec. What is the AVERAGE throughput across the entire request, defined as total tokens divided by total elapsed time, in tokens/sec rounded to the nearest whole number?\nEnd with a line exactly of the form:\nANSWER=<integer>",
         check=lambda c: bool(re.search(r'\b80[89]\b', ans(c)))),
    dict(id="H8_state_trace", prompt=f"```python\n{TRACE}\n```\n\nWhat does `f(5)` return? Simulate the loop precisely.\nEnd with a line exactly of the form:\nANSWER=<steps>|<x>",
         check=lambda c: norm(ans(c)).startswith("16|5")),
]

PROBES[4]["prompt"] = (
    "Read the document below, then use ONLY information stated in it.\n\n<document>\n"
    + README + "\n</document>\n\nDo all three:\n"
    "(a) find the numeric value assigned to the `ttm.pages_limit` kernel parameter, and divide it by 1000 (integer result);\n"
    "(b) find the size in MB of the hot whisper model that is kept resident;\n"
    "(c) find how many seconds a 768x768 FLUX.1-dev image takes to generate.\n"
    "End with a line exactly of the form:\nANSWER=<a>|<b>|<c>")


def main():
    res = {"model": MODEL, "port": PORT, "runs": RUNS, "round": "hard",
           "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "probes": {}}
    try:
        call([{"role": "user", "content": "Say READY."}], max_tokens=200)
    except Exception as e:
        print("warm-up failed:", e, flush=True)

    for p in PROBES:
        cells = []
        for k in range(RUNS):
            try:
                r = call([{"role": "user", "content": p["prompt"]}],
                         nonce=f"{p['id']}-{k}-{time.time()}")
                t = r["timings"]
                cells.append({"ok": bool(p["check"](r["content"])),
                              "wall_s": round(r["wall"], 1),
                              "out_tok": t.get("predicted_n"),
                              "think_chars": len(r["reasoning"]),
                              "answer": ans(r["content"])[:120],
                              "tail": r["content"][-160:]})
            except Exception as e:
                cells.append({"ok": False, "error": str(e)[:200]})
            c = cells[-1]
            print(f"  [{p['id']} r{k}] ok={c.get('ok')} wall={c.get('wall_s')}s "
                  f"tok={c.get('out_tok')} ans={c.get('answer','')[:44]!r}", flush=True)
        res["probes"][p["id"]] = cells

    passes = sum(1 for v in res["probes"].values() for c in v if c.get("ok"))
    total = sum(len(v) for v in res["probes"].values())
    toks = [c.get("out_tok") or 0 for v in res["probes"].values() for c in v]
    res["score"] = {"passed": passes, "total": total,
                    "pct": round(100 * passes / total, 1) if total else 0,
                    "mean_out_tokens": round(sum(toks) / len(toks)) if toks else 0}
    res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    pathlib.Path(OUT).write_text(json.dumps(res, indent=1))
    print(f"\n== {MODEL} HARD: {passes}/{total} = {res['score']['pct']}% "
          f"(mean {res['score']['mean_out_tokens']} out-tok) ==", flush=True)


main()
