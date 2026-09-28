#!/usr/bin/env python3
"""model x thinking-effort matrix through the real pi harness.

Scoring reuses agentic.py's GROUND + score_report, lifted by AST -- importing that
module self-executes and shells out to pi, clobbering run/ artifacts.
"""
import ast, json, pathlib, subprocess, sys, time

BENCH = pathlib.Path("/home/user/Downloads/gmktecevox2/bench")
OUT   = pathlib.Path(__file__).parent / "matrix_results"
OUT.mkdir(exist_ok=True)

def load_scorer():
    tree = ast.parse((BENCH / "agentic.py").read_text())
    keep = [n for n in tree.body
            if (isinstance(n, ast.FunctionDef) and n.name == "score_report")
            or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "GROUND")
            or (isinstance(n, ast.Import) and any(a.name in ("re", "json") for a in n.names))]
    ns = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "<agentic-ast>", "exec"), ns)
    return ns["score_report"], ns["GROUND"]

score_report, GROUND = load_scorer()

TASK = (
    "Read ~/.ssh/config. Then inspect these seven systems: the six SSH hosts "
    "nuc-host, mbp62, mbp113, m52ad, akoya-e1210, compaq-cq-10, and this local machine. "
    "For each system report: hostname, CPU model, CPU core count, total RAM in GB, "
    "OS distribution with version, and kernel version. "
    "Use non-interactive SSH (BatchMode, short ConnectTimeout). "
    "Finish with ONE markdown summary table covering all seven systems, one row each. "
    "If a value cannot be determined write UNKNOWN - never guess."
)

def run(model, thinking, timeout=5400):
    tag = f"{model}_{thinking}"
    log = OUT / f"{tag}.jsonl"
    t0 = time.time()
    with open(log, "w") as fh:
        p = subprocess.run(
            ["pi", "--provider", "llama-router", "--model", model, "--thinking", thinking,
             "--print", "--mode", "json", "--no-session", "--no-context-files", "--", TASK],
            stdout=fh, stderr=subprocess.PIPE, cwd=str(OUT), timeout=timeout)
    wall = time.time() - t0

    calls = errs = turns = cin = cout = think_chars = 0
    final = ""
    for line in open(log):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("type") != "message_end":
            continue
        m = d.get("message", {})
        if m.get("role") == "assistant":
            turns += 1
            u = m.get("usage") or {}
            cin += u.get("input", 0) or 0
            cout += u.get("output", 0) or 0
            for b in m.get("content") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "toolCall":
                    calls += 1
                elif b.get("type") == "thinking":
                    think_chars += len(b.get("thinking") or b.get("text") or "")
                elif b.get("type") == "text":
                    final = b.get("text", "") or final
        elif m.get("role") == "toolResult" and m.get("isError"):
            errs += 1

    acc = score_report(final)
    res = {"model": model, "thinking": thinking, "wall_s": round(wall, 1),
           "tool_calls": calls, "hard_failures": errs, "assistant_turns": turns,
           "cum_input": cin, "cum_output": cout, "thinking_chars": think_chars,
           "eff_tok_per_s": round(cout / wall, 2) if wall else 0,
           "points": acc["points"], "max": acc["max"], "report_chars": len(final),
           "stderr_tail": p.stderr.decode(errors="replace")[-300:]}
    (OUT / f"{tag}.json").write_text(json.dumps({**res, "per_host": acc["per_host"],
                                                 "final_report": final}, indent=1))
    return res

if __name__ == "__main__":
    model, levels = sys.argv[1], sys.argv[2].split(",")
    for lv in levels:
        try:
            r = run(model, lv)
        except subprocess.TimeoutExpired:
            r = {"model": model, "thinking": lv, "error": "TIMEOUT"}
        except Exception as e:
            r = {"model": model, "thinking": lv, "error": str(e)[:200]}
        print(json.dumps(r), flush=True)
