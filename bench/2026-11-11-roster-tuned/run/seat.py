#!/usr/bin/env python3
"""Default-seat test: the same checkable coder tasks through pi, omp and opencode.

Usage: seat.py MODEL[,MODEL...] [--tasks N] [--timeout S]
No config is edited: model and effort go in flags. Each cell runs in a fresh
sandbox directory and is graded by running check.py."""
import argparse, json, os, pathlib, re, shutil, subprocess, sys, time
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_sandbox, phases

ap = argparse.ArgumentParser()
ap.add_argument("models"); ap.add_argument("--tasks", type=int, default=2)
ap.add_argument("--timeout", type=int, default=300)
ap.add_argument("--out", default=str(HERE.parent / "results" / "seat.json"))
a = ap.parse_args()
ROOT = pathlib.Path("/home/user/.cache/bench-seat")
ENV = {**os.environ, "NO_COLOR": "1"}


def cmd(h, model, prompt, d):
    if h == "pi":
        return ["pi", "--no-session", "--no-approve", "--mode", "json", "--model", f"llama-router/{model}",
                "--thinking", "medium", "--no-context-files", "--no-extensions", "--no-skills",
                "--tools", "read,bash,edit,write", "--", prompt]
    if h == "omp":
        return ["omp", "--cwd", str(d), "--no-session", "--mode", "json", "--model", f"llama-router/{model}",
                "--thinking", "medium", "--max-time", f"{a.timeout}s", "--auto-approve", prompt]
    return ["opencode", "run", "--standalone", "--auto", "--format", "json",
            "-m", f"llama-router/{model}", prompt]


def tokens(text):
    """Best-effort sum of output tokens from whichever json event shape the harness emits."""
    tot, calls = 0, 0
    for ln in text.splitlines():
        try: o = json.loads(ln)
        except Exception: continue
        s = json.dumps(o)
        if '"toolCall"' in s or '"tool_execution_start"' in s or '"type": "tool"' in s or '"tool_use"' in s:
            calls += 1
        u = (o.get("message") or {}).get("usage") if isinstance(o.get("message"), dict) else None
        u = u or o.get("usage") or ((o.get("part") or {}).get("tokens") if isinstance(o.get("part"), dict) else None)
        if isinstance(u, dict):
            tot += (u.get("output") or 0) + (u.get("reasoning") or 0)
    return tot, calls


res = json.loads(pathlib.Path(a.out).read_text()) if pathlib.Path(a.out).exists() else []
names = list(make_sandbox.CODER)[:a.tasks]
for model in a.models.split(","):
    for h in ("pi", "omp", "opencode"):
        for name in names:
            make_sandbox.build_coder(ROOT)
            d = ROOT / name
            brief = (d / "BRIEF.txt").read_text().strip()
            prompt = (f"You are in a directory containing solution.py and check.py.\n\n{brief}\n\n"
                      "Edit solution.py in place. You may run `python3 check.py` to see how you are doing. "
                      "Use relative paths only. Stop when check.py reports all passed.")
            t0 = time.time()
            try:
                p = subprocess.run(cmd(h, model, prompt, d), cwd=str(d), env=ENV, stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, timeout=a.timeout + 60)
                out, rc, to = p.stdout, p.returncode, False
                tail = p.stderr[-200:]
            except subprocess.TimeoutExpired as ex:
                raw = ex.stdout or ""
                out, rc, to, tail = (raw if isinstance(raw, str) else raw.decode(errors="replace")), None, True, "TIMEOUT"
            wall = round(time.time() - t0, 1)
            shutil.rmtree(d / "__pycache__", ignore_errors=True)
            try:
                c = subprocess.run([sys.executable, "check.py"], cwd=str(d), capture_output=True, text=True, timeout=60)
                got = {"passed": 0, "total": 0}
                for ln in reversed(c.stdout.strip().splitlines()):
                    try: got = json.loads(ln); break
                    except Exception: continue
            except Exception as e:
                got = {"passed": 0, "total": 0, "err": repr(e)}
            tk, calls = tokens(out)
            row = {"model": model, "harness": h, "task": name, **got, "wall_s": wall, "rc": rc,
                   "timed_out": to, "tokens_out": tk, "tool_events": calls, "stdout_bytes": len(out),
                   "stderr_tail": tail}
            res.append(row)
            pathlib.Path(a.out).write_text(json.dumps(res, indent=1))
            print(row, flush=True)
