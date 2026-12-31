#!/usr/bin/env python3
"""Speed-tune Qwen4 35B on a direct llama-server (port 8101), same prompts for every config.

Usage: tune.py NAME [NAME ...]   (no args: every config). Appends to tune.jsonl. Stop llama-router first.
"""
import json, os, random, subprocess, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../2026-12-30-roster-depth"))
import sweep  # guard, filler, drop_cache

sweep.URL = "http://127.0.0.1:8101"
M = os.path.expanduser("~/Models")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tune.jsonl")
Q4 = f"{M}/qwen4-35b-q4/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf"
Q2 = f"{M}/qwen4-35b/Qwen4-35B-A3B-Q2_K.gguf"
BASE = "-c 262144 -ngl 999 -fa on -np 1 -ctk q8_0 -ctv q8_0 --jinja --metrics --cache-ram 0 --load-mode none".split()


def mtp(n, model=None):
    return ["--spec-type", "draft-mtp", "--spec-draft-n-max", str(n)] + (["--spec-draft-model", model] if model else [])


def dflash(kind, n):
    return ["--spec-type", kind, "--spec-draft-n-max", str(n), "--spec-draft-model", f"{M}/qwen4-35b-q4/dflash-Qwen4-35B-A3B-Q8_0.gguf"]


def dflash2(n, f="dflash2-Qwen4-35B-A3B-Q8_0.gguf"):
    return ["--spec-type", "draft-dflash2", "--spec-draft-n-max", str(n), "--spec-draft-model", f"{M}/qwen4-35b-q4/{f}"]


Q2MTP = f"{M}/qwen4-35b/MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf"
UB = ["-b", "2048", "-ub", "2048"]
CONFIGS = {
    "q4-none": (Q4, UB),
    **{f"q4-mtp{n}": (Q4, UB + mtp(n)) for n in (1, 2, 3, 4)},
    **{f"q4-mtp2-pmin{p}": (Q4, UB + mtp(2) + ["--spec-draft-p-min", p]) for p in ("0.5",)},
    **{f"q4-mtp4-pmin{p}": (Q4, UB + mtp(4) + ["--spec-draft-p-min", p]) for p in ("0.5", "0.75")},
    **{f"q4-dflash{n}": (Q4, UB + dflash("draft-dflash", n)) for n in (4, 8, 16)},
    "q4-mtp2-ub1024": (Q4, ["-b", "2048", "-ub", "1024"] + mtp(2)),
    "q4-mtp2-ub512": (Q4, ["-b", "2048", "-ub", "512"] + mtp(2)),
    # engram (per-layer n-gram table) kept on CPU and read on demand
    "q4-mtp2-engramcpu": (Q4, UB + mtp(2) + ["--load-mode", "mmap", "--lazy-mode", "on", "-ot", r"per_layer_token_embd\.weight=CPU"]),
    "q4-mtp2-mmap": (Q4, UB + mtp(2) + ["--load-mode", "mmap"]),
    "q4-mtp2-f16kv": (Q4, UB + mtp(2) + ["-ctk", "f16", "-ctv", "f16"]),
    **{f"q4-df2-{n}": (Q4, UB + dflash2(n)) for n in (3, 5, 7, 12)},
    "q4-df2unsloth-5": (Q4, UB + dflash2(5, "dflash-Qwen4-35B-A3B-Q8_0.gguf")),
    **{f"q2-df2-{n}": (Q2, UB + dflash2(n)) for n in (3, 5, 7)},
    "q2-mtp3": (Q2, UB + mtp(3, Q2MTP)),  # the current preset
    "q2-mtp2": (Q2, UB + mtp(2, Q2MTP)),
}


def prompts():
    random.seed(7)  # identical filler for every config
    return [("code", sweep.SHALLOW[0]), ("prose", sweep.SHALLOW[1]),
            ("2k", f"{sweep.filler('x', 2000)}\n\n{sweep.DEEP[1]}"),
            ("28k", f"{sweep.filler('x', 28000)}\n\n{sweep.DEEP[0]}")]


def run(name, guard):
    model, args = CONFIGS[name]
    sweep.drop_cache()
    guard.reset()
    log = open(f"/tmp/tune-{name}.log", "w")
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
        res = {}
        for label, text in prompts():
            r = sweep.api("/v1/chat/completions", {"messages": [{"role": "user", "content": text}], "max_tokens": 400, "seed": 1})
            t = r["timings"]
            res[label] = {"decode": round(t["predicted_per_second"], 1), "prefill": round(t["prompt_per_second"]),
                          "n": t["predicted_n"], "draft_n": t.get("draft_n", 0), "acc": t.get("draft_n_accepted", 0)}
        drafted = sum(v["draft_n"] for v in res.values())
        return {"name": name, "decode": round(sum(v["decode"] for v in res.values()) / len(res), 1),
                "prefill28k": res["28k"]["prefill"], "accept": round(sum(v["acc"] for v in res.values()) / drafted, 3) if drafted else None,
                "cells": res, "peak_gtt_gb": round(guard.peak_gtt, 1), "swap_mb": round(guard.peak_swap), "temp_c": round(guard.peak_temp)}
    finally:
        proc.terminate()
        proc.wait(timeout=60)


def main():
    guard = sweep.Guard()
    guard.reset()
    guard.start()
    for name in sys.argv[1:] or CONFIGS:
        while sweep.temp() > 60:  # same thermal start for every config
            time.sleep(10)
        try:
            row = run(name, guard)
        except Exception as e:
            row = {"name": name, "error": guard.tripped or str(e)[-400:]}
        print(json.dumps({k: v for k, v in row.items() if k != "cells"}), flush=True)
        print(json.dumps(row), file=open(OUT, "a"), flush=True)
        if guard.tripped:
            break
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
