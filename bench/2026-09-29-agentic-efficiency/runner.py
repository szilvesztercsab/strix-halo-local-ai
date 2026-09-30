#!/usr/bin/env python3
"""Runs one model across all scenarios x N reps. The fixture is rebuilt before
every run so a model that kills the tmux server cannot poison later reps.

Usage: runner.py <model> [--reps 3] [--thinking medium] [--only s1_discover]
"""
import argparse, json, os, pathlib, subprocess, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
HERE = pathlib.Path(__file__).parent
RUN = HERE / "run"
RESULTS = HERE / "results"
RUN.mkdir(exist_ok=True)
RESULTS.mkdir(exist_ok=True)

# Interactive capture tools block forever waiting for a click: laguna-xs held a
# tool loop for 12m14s on `import -window`, and on 2026-09-30 a benchmark run
# raised a real screenshot picker on the user's desktop. Shims ahead of PATH turn
# that hang into an immediate non-zero exit the model can recover from.
SHIMS = str(HERE / "shims")
ENV = {**os.environ, "PATH": SHIMS + os.pathsep + os.environ.get("PATH", "")}

ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("--reps", type=int, default=3)
ap.add_argument("--thinking", default="medium")
ap.add_argument("--provider", default="llama-router")
ap.add_argument("--timeout", type=int, default=900)
ap.add_argument("--only", default=None)
a = ap.parse_args()


def rebuild_fixture():
    subprocess.run([str(HERE / "setup_tmux.sh")], capture_output=True, text=True, timeout=120)


def warm(model):
    t0 = time.time()
    subprocess.run(
        ["curl", "-s", "-m", "900", "http://127.0.0.1:8100/v1/chat/completions",
         "-H", "Content-Type: application/json",
         "-d", json.dumps({"model": model, "messages": [{"role": "user", "content": "ok"}],
                           "max_tokens": 4})],
        capture_output=True, timeout=960)
    return round(time.time() - t0, 1)


print(f"[{a.model}] loading (evicts resident)...", flush=True)
load_s = warm(a.model)
print(f"[{a.model}] resident after {load_s}s", flush=True)

rebuild_fixture()
import scenarios, score

todo = {k: v for k, v in scenarios.SCENARIOS.items() if not a.only or k == a.only}

for sid, sc in todo.items():
    for rep in range(1, a.reps + 1):
        tag = f"{a.model}__{sid}__r{rep}"
        log = RUN / f"{tag}.jsonl"
        rebuild_fixture()
        t0 = time.time()
        timed_out = False
        try:
            with open(log, "w") as fh:
                p = subprocess.run(
                    ["pi", "--provider", a.provider, "--model", a.model,
                     "--thinking", a.thinking, "--print", "--mode", "json",
                     "--no-session", "--no-context-files", "--", sc["prompt"]],
                    stdout=fh, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                    cwd=str(RUN), env=ENV, timeout=a.timeout)
            err = p.stderr.decode(errors="replace")[-400:]
        except subprocess.TimeoutExpired as ex:
            # A silent TIMEOUT hid where the run stalled: r1 of s2_render left a
            # 0-byte transcript and nothing to look at. Record the last tool call
            # pi had started, so a stall is attributable.
            timed_out = True
            partial = (ex.stderr or b"").decode(errors="replace")[-300:]
            stalled = ""
            try:
                for line in open(log):
                    d = json.loads(line)
                    if d.get("type") == "tool_execution_start":
                        stalled = str(d.get("args", {}).get("command", ""))[:200]
            except Exception:
                pass
            err = f"TIMEOUT after {a.timeout}s | last tool: {stalled} | {partial}"
        wall = round(time.time() - t0, 1)

        try:
            res = score.score_run(log, sc["facts"](), sc["kind"], started_at=t0)
        except Exception as e:
            res = {"score_error": repr(e)}
        res.update({"model": a.model, "scenario": sid, "rep": rep,
                    "thinking": a.thinking, "wall_s": wall,
                    "timed_out": timed_out, "stderr_tail": err})
        (RESULTS / f"{tag}.json").write_text(json.dumps(res, indent=1))

        th = res.get("thrash", {})
        rc = res.get("recovery", {})
        print(f"  {sid} r{rep}: {wall:>6.1f}s  calls={th.get('calls_total','?'):>3}  "
              f"waste={th.get('calls_after_last_fact','?'):>2}  "
              f"err={rc.get('errors_hit','?')}/{rc.get('errors_recovered','?')}  "
              f"facts={res.get('facts_correct','?')}/{res.get('facts_total','?')}  "
              f"fab={len(res.get('fabrication_flags',[]))}  "
              f"warn={len(res.get('warrant_flags',[]))}"
              + ("  TIMEOUT" if timed_out else ""), flush=True)

print(f"[{a.model}] done", flush=True)
