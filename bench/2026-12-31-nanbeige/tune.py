#!/usr/bin/env python3
"""Speed-tune Nanbeige4.3-3B on a direct llama-server; same prompts and runner as ../2026-12-31-muse-speed/tune.py.

Usage: tune.py NAME [NAME ...]   Appends to tune.jsonl. Unload the router's model first.
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../2026-12-31-muse-speed"))
import tune

M = os.path.expanduser("~/Models/nanbeige4.3-3b")
MODEL = f"{M}/Nanbeige4.3-3B-Q6_K.gguf"
DRAFT = f"{M}/Nanbeige4.3-3B-Dflash2-Q4_K_M.gguf"
tune.HERE = HERE
tune.BASE = ["-c", "131072", "-ngl", "999", "-fa", "on", "-np", "1", "--jinja", "--metrics", "--cache-ram", "0",
             "--chat-template-kwargs", '{"preserve_thinking": true}', "--temp", "1.0", "--top-p", "0.95", "--top-k", "20", "--min-p", "0"]


def cfg(n=7, k="q8_0", v="q5_1", ub=2048, pmin=None):
    args = ["-b", "2048", "-ub", str(ub), "--load-mode", "none", "-ctk", k, "-ctv", v]
    if n:
        args += ["--spec-type", "draft-dflash2", "--spec-draft-model", DRAFT, "--spec-draft-n-max", str(n),
                 "-ctkd", "q8_0", "-ctvd", "q8_0"] + (["--spec-draft-p-min", pmin] if pmin else [])
    return MODEL, args


tune.CONFIGS = {"nodraft": cfg(0), **{f"n{n}": cfg(n) for n in (3, 5, 7)}, "n7-pmin0.5": cfg(pmin="0.5"),
                "n7-kvf16": cfg(k="f16", v="f16"), "n7-kvq8": cfg(v="q8_0"), "n7-ub512": cfg(ub=512),
                **{f"n{n}": cfg(n) for n in (2, 4)}, "n3-pmin0.5": cfg(3, pmin="0.5"), "n5-pmin0.5": cfg(5, pmin="0.5"),
                "n3-kvf16": cfg(3, k="f16", v="f16"),
                "final-n3": cfg(3), "final-n4": cfg(4), "final-n3-kvf16": cfg(3, k="f16", v="f16"), "final-nodraft": cfg(0)}

if __name__ == "__main__":
    tune.main()
