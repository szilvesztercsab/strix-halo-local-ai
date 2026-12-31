#!/usr/bin/env python3
"""Speed-tune Muse Glimmer 1.5 30B on a direct llama-server (port 8101), same prompts for every config.

Usage: tune.py NAME [NAME ...]   Appends to tune.jsonl. Unload the router's model first.
"""
import json, os, random, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../2026-12-30-roster-depth"))
import sweep  # guard, filler, drop_cache

sweep.URL = "http://127.0.0.1:8101"
M = os.path.expanduser("~/Models/muse-glimmer-1.5-30b")
MODEL = f"{M}/Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf"
Q8, Q4 = f"{M}/dflash/dflash-Muse-Glimmer-1.5-30B-Q8_0.gguf", f"{M}/dflash/dflash-Muse-Glimmer-1.5-30B-Q4_K_M.gguf"
BASE = ["-c", "262144", "-ngl", "999", "-fa", "on", "-np", "1", "--jinja", "--metrics", "--cache-ram", "0",
        "--mmproj", f"{M}/mmproj-Muse-Glimmer-1.5-30B-BF16.gguf",
        "--temp", "1.0", "--top-p", "0.95", "--top-k", "64", "--min-p", "0"]


def cfg(n=None, spec="draft-dflash2", draft=Q8, ub=2048, load="mmap", model=MODEL, extra=()):
    args = ["-b", "2048", "-ub", str(ub), "--load-mode", load]
    if spec:
        args += ["--spec-type", spec, "--spec-draft-model", draft] + (["--spec-draft-n-max", str(n)] if n else [])
    return model, args + list(extra)


KVQ8 = ["-ctk", "q8_0", "-ctv", "q8_0"]
CONFIGS = {"current": cfg(), "nodraft": cfg(spec=None), **{f"n{n}": cfg(n) for n in (7, 11, 15)},
           **{f"q4d-n{n}": cfg(n, draft=Q4) for n in (3, 4, 5, 7, 11, 15)},
           **{f"q4d-n{n}-pmin{p}": cfg(n, draft=Q4, extra=("--spec-draft-p-min", p)) for n, p in ((7, "0.5"), (7, "0.75"), (15, "0.75"))},
           "q4d-n5-dflash1": cfg(5, spec="draft-dflash", draft=Q4),
           "q4d-n7-ngram": cfg(7, spec="ngram-mod,draft-dflash2", draft=Q4)}
Q3 = f"{M}/Muse-Glimmer-1.5-30B-UD-Q3_K_XL.gguf"
V1 = dict(spec="draft-dflash", draft=Q4)  # best so far: draft-dflash, n-max 5
CONFIGS.update({
    **{f"v1-n{n}": cfg(n, **V1) for n in (4, 7)},
    "v1-n7-pmin0.5": cfg(7, **V1, extra=("--spec-draft-p-min", "0.5")),
    "v1-n5-ub512": cfg(5, **V1, ub=512),
    "v1-n5-kvq8": cfg(5, **V1, extra=(*KVQ8, "-ctkd", "q8_0", "-ctvd", "q8_0")),
    "v1-n5-noload": cfg(5, **V1, load="none"),
    "v1-n5-ngram": cfg(5, spec="ngram-mod,draft-dflash", draft=Q4),
    "v1-n5-q3": cfg(5, **V1, model=Q3),
    **{f"final-n{n}-pmin0.5-ub{ub}": cfg(n, draft=Q4, ub=ub, extra=("--spec-draft-p-min", "0.5")) for n, ub in ((7, 2048), (7, 512))},
    "final-n5-ub512": cfg(5, draft=Q4, ub=512),
    "final-current": cfg(),
})


def prompts():
    random.seed(7)  # identical filler for every config
    code = sweep.CORPUS[30_000:33_000]
    return [("code", sweep.SHALLOW[0], "low"), ("prose", sweep.SHALLOW[1], "low"), ("think", sweep.SHALLOW[0], "xhigh"),
            ("edit", f"Repeat this code exactly, but rename every `self` to `this`:\n\n{code}", "low"),
            ("2k", f"{sweep.filler('x', 2000)}\n\n{sweep.DEEP[1]}", "low"),
            ("28k", f"{sweep.filler('x', 28000)}\n\n{sweep.DEEP[0]}", "low"),
            *([("100k", f"{sweep.filler('x', 96000)}\n\n{sweep.DEEP[0]}", "low")] if os.environ.get("DEEP100") else [])]


def run(name, guard):
    model, args = CONFIGS[name]
    sweep.drop_cache()
    guard.reset()
    log = open(f"/tmp/tune-muse-{name}.log", "w")
    proc = subprocess.Popen(["llama-server", "-m", model, "--host", "127.0.0.1", "--port", "8101", *BASE, *args], stdout=log, stderr=log)
    sweep.children = lambda: [proc.pid]  # the guard kills only this server
    try:
        for _ in range(600):
            time.sleep(1)
            if proc.poll() is not None or guard.tripped:
                raise RuntimeError(guard.tripped or "server exited: " + open(log.name).read()[-400:])
            try:
                sweep.api("/health")
                break
            except OSError:
                pass
        sweep.drop_cache()
        sweep.api("/v1/chat/completions", {"messages": [{"role": "user", "content": "Say hello."}], "max_tokens": 16})  # warm-up
        res = {}
        for label, text, effort in prompts():
            r = sweep.api("/v1/chat/completions", {"messages": [{"role": "user", "content": text}], "max_tokens": 400,
                                                   "seed": 1, "cache_prompt": False, "reasoning_effort": effort})
            t = r["timings"]
            res[label] = {"decode": round(t["predicted_per_second"], 1), "prefill": round(t["prompt_per_second"]),
                          "prompt_n": t["prompt_n"], "n": t["predicted_n"], "draft_n": t.get("draft_n", 0), "acc": t.get("draft_n_accepted", 0)}
        drafted = sum(v["draft_n"] for v in res.values())
        return {"name": name, "decode": {k: v["decode"] for k, v in res.items()},
                "prefill": {k: v["prefill"] for k, v in res.items() if v["prompt_n"] > 500},
                "accept": round(sum(v["acc"] for v in res.values()) / drafted, 3) if drafted else None,
                "cells": res, "peak_gtt_gb": round(guard.peak_gtt, 1), "swap_mb": round(guard.peak_swap), "temp_c": round(guard.peak_temp)}
    finally:
        proc.terminate()
        proc.wait(timeout=60)


def main():
    guard = sweep.Guard()
    guard.reset()
    guard.start()
    for name in sys.argv[1:]:
        while sweep.temp() > 60:  # same thermal start for every config
            time.sleep(10)
        try:
            row = run(name, guard)
        except Exception as e:
            row = {"name": name, "error": guard.tripped or str(e)[-400:]}
        print(json.dumps({k: v for k, v in row.items() if k != "cells"}), flush=True)
        print(json.dumps(row), file=open(os.path.join(HERE, "tune.jsonl"), "a"), flush=True)
        if guard.tripped:
            break
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
