import json, os, pathlib, signal, subprocess, sys, time, urllib.request

HAY = pathlib.Path("/home/user/gmktecevox2/bench/2026-10-01-roster-15-metric/run/haystack/hay_8000.txt").read_text()
M = pathlib.Path.home() / "Models/lfm2.5"
TARGET = str(M / "LFM2.5-24B-A2B-QAD-Q4_0.gguf")
DRAFT = str(M / "DSpark/LFM2.5-24B-A2B-DSpark-F16.gguf")
PORT = 8110
BASE = "http://127.0.0.1:%d" % PORT
OUT = pathlib.Path(sys.argv[1])
SELECT = sys.argv[2].split(",") if len(sys.argv) > 2 else None

COMMON = ["--load-mode", "none", "--reasoning", "auto", "--ctx-size", "131072",
          "--ctx-checkpoints", "8", "--flash-attn", "1", "--gpu-layers", "999",
          "--parallel", "1", "--batch-size", "2048", "--metrics",
          "--temp", "0.1", "--top-k", "50", "--repeat-penalty", "1.05", "--min-p", "0",
          "--reasoning-budget", "4096", "--jinja", "--cache-reuse", "256", "--cache-ram", "28672",
          "--host", "127.0.0.1", "--port", str(PORT)]

def spec(n):
    return ["--spec-draft-model", DRAFT, "--spec-type", "draft-dspark",
            "--spec-draft-n-max", str(n), "--spec-draft-n-min", "0"]

CONFIGS = {
    "R1_off_u2048": ["--ubatch-size", "2048"],
    "R2_ds3_u2048": ["--ubatch-size", "2048"] + spec(3),
    "R3_off_u1024": ["--ubatch-size", "1024"],
    "R4_ds2_u2048": ["--ubatch-size", "2048"] + spec(2),
    "R5_ds5_u2048": ["--ubatch-size", "2048"] + spec(5),
    "R6_off_u512":  ["--ubatch-size", "512"],
    "R7_off_u2048b": ["--ubatch-size", "2048"],
}
PREFILL = {"R1_off_u2048", "R3_off_u1024", "R6_off_u512", "R7_off_u2048b"}
DECODE = {"R1_off_u2048", "R2_ds3_u2048", "R3_off_u1024", "R4_ds2_u2048", "R5_ds5_u2048", "R7_off_u2048b"}

PROSE = "Write 250 words of plain prose about tidal estuaries. No lists, no headings."
SRC = pathlib.Path("/home/user/gmktecevox2/configs/ctx-sync.py").read_text()
EDIT = ("Add Python type hints to every function in the file below and return the complete file "
        "in one code block. Do not change behaviour.\n\n" + SRC)
CODE = ("Write a Python function that parses an ISO-8601 duration string such as P3DT4H30M "
        "into total seconds, with a docstring and three unit tests.")

def gtt():
    return int(open("/sys/class/drm/card1/device/mem_info_gtt_used").read()) / 1073741824

def chat(prompt, max_tokens, timeout=900):
    body = {"model": "x", "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "stream": False}
    t0 = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(
            BASE + "/v1/chat/completions", json.dumps(body).encode(),
            {"Content-Type": "application/json"}), timeout=timeout)
        d = json.load(r)
    except Exception as e:
        return {"ok": False, "error": "%s: %s" % (e.__class__.__name__, e)}
    tm, u = d.get("timings") or {}, d.get("usage") or {}
    msg = (d.get("choices") or [{}])[0].get("message") or {}
    return {"ok": True, "wall_s": round(time.time() - t0, 2),
            "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
            "prompt_ts": tm.get("prompt_per_second"), "predict_ts": tm.get("predicted_per_second"),
            "draft_n": tm.get("draft_n"), "draft_n_accepted": tm.get("draft_n_accepted"),
            "reasoning_chars": len(msg.get("reasoning_content") or ""),
            "content_chars": len(msg.get("content") or "")}

def run(name, extra):
    log = open(OUT.parent / ("lfm_%s.log" % name), "w")
    g0 = gtt()
    t0 = time.time()
    p = subprocess.Popen(["/usr/bin/llama-server", "--model", TARGET] + COMMON + extra,
                         stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    res = {"config": name, "args": extra}
    try:
        for _ in range(240):
            if p.poll() is not None:
                res["error"] = "server exited rc=%s" % p.returncode; return res
            try:
                if urllib.request.urlopen(BASE + "/health", timeout=2).status == 200: break
            except Exception:
                time.sleep(1)
        else:
            res["error"] = "not ready in 240s"; return res
        res["load_s"] = round(time.time() - t0, 1)
        res["warm"] = chat("Reply with the single word: ok", 8)
        res["gtt_gib"] = round(gtt() - g0, 2)
        if name in PREFILL:
            res["d8k"] = [chat(HAY[:32000 - 7 * i] + "\n\nReply with exactly the word: acknowledged", 24) for i in range(3)]
            res["d32k"] = [chat(HAY[:130000 - 9 * i] + "\n\nReply with exactly the word: acknowledged", 24) for i in range(2)]
        if name in DECODE:
            res["prose"] = [chat(PROSE, 5000) for _ in range(3)]
            res["code"] = [chat(CODE, 3000) for _ in range(3)]
            res["edit"] = [chat(EDIT, 4000) for _ in range(3)]
        res["gtt_gib_after"] = round(gtt() - g0, 2)
        return res
    finally:
        try: os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError: pass
        try: p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL); p.wait()
        time.sleep(4)

results = json.loads(OUT.read_text()) if OUT.exists() else {}
for name, extra in CONFIGS.items():
    if SELECT and name not in SELECT: continue
    if name in results and "error" not in results[name]: continue
    print("== %s" % name, flush=True)
    results[name] = run(name, extra)
    OUT.write_text(json.dumps(results, indent=1))
    r = results[name]
    f = lambda xs: [round(x.get("predict_ts") or 0) for x in xs]
    print("   load=%s gtt=%s prose=%s code=%s edit=%s" % (r.get("load_s"), r.get("gtt_gib_after"),
          f(r.get("prose", [])), f(r.get("code", [])), f(r.get("edit", []))), flush=True)
print("DONE", flush=True)
