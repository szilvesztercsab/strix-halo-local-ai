#!/usr/bin/env python3
"""The seven phases. Every one is time-boxed and returns a dict; none raises."""
import json, os, pathlib, re, shutil, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(ROOT / "probes"))
import harness as H, battery, make_sandbox
from score_probes import check as probe_check, norm

SANDBOX = pathlib.Path("/home/user/.cache/bench-sandbox")
SHIMS = str(ROOT.parent / "2026-09-29-agentic-efficiency" / "shims")
ENV = {**os.environ, "PATH": SHIMS + os.pathsep + os.environ["PATH"],
       "NO_COLOR": "1", "PI_OFFLINE": "1"}
# mistral-small4's chat template raises on any reasoning_effort that is not
# "none" or "high", so a hardcoded medium returned HTTP 500 for every pi cell:
# zero tool calls, 14.3s, three retries, and a coder score that was really the
# fixture's own baseline. Overridable per model.
PI_THINKING = os.environ.get("BENCH_THINKING", "medium")
PI_BASE = ["pi", "--provider", "llama-router", "--print", "--mode", "json",
           "--no-session", "--no-context-files", "--no-extensions", "--no-skills",
           "--thinking", PI_THINKING, "--tools", "read,bash,edit,write"]


def pi_run(model, prompt, cwd, timeout):
    """One pi turn in a sandbox. Returns (events, wall_s, timed_out, err).

    `pi --mode json` emits one JSON object per line and the bulk of them are
    message_update token deltas, so those are dropped before parsing: a long
    agentic turn otherwise costs tens of MB of pointless json.loads. The event
    that matters is agent_end, which carries the whole message list including
    toolCall and toolResult.isError."""
    t0 = time.time()
    cmd = PI_BASE + ["--model", model, "--", prompt]
    try:
        p = subprocess.run(cmd, cwd=str(cwd), env=ENV, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=timeout)
        out, err, to = p.stdout, p.stderr[-500:], False
    except subprocess.TimeoutExpired as ex:
        raw = ex.stdout or ""
        out = raw if isinstance(raw, str) else raw.decode(errors="replace")
        err, to = f"TIMEOUT after {timeout}s", True
    events = []
    for ln in out.splitlines():
        if '"type":"message_update"' in ln:
            continue
        try:
            events.append(json.loads(ln))
        except Exception:
            pass
    return events, round(time.time() - t0, 1), to, err


def _final_messages(events):
    for d in reversed(events):
        if d.get("type") == "agent_end" and isinstance(d.get("messages"), list):
            return d["messages"]
    # timed out before agent_end: reconstruct what we can
    msgs = []
    for d in events:
        if d.get("type") in ("message_end", "turn_end") and isinstance(d.get("message"), dict):
            msgs.append(d["message"])
    return msgs


def pi_text(events):
    """Assistant prose only -- thinking and tool calls excluded."""
    buf = []
    for m in _final_messages(events):
        if m.get("role") != "assistant":
            continue
        c = m.get("content")
        if isinstance(c, str):
            buf.append(c)
        elif isinstance(c, list):
            for part in c:
                if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                    buf.append(part["text"])
    return "\n".join(buf)


def pi_stats(events):
    msgs = _final_messages(events)
    calls = errors = 0
    tok_in = tok_out = 0
    for m in msgs:
        if m.get("role") == "assistant":
            c = m.get("content")
            if isinstance(c, list):
                calls += sum(1 for x in c if isinstance(x, dict) and x.get("type") == "toolCall")
            u = m.get("usage") or {}
            tok_in += u.get("input") or 0
            tok_out += (u.get("output") or 0) + (u.get("reasoning") or 0)
        elif m.get("role") == "toolResult":
            errors += bool(m.get("isError"))
    turns = sum(1 for m in msgs if m.get("role") == "assistant")
    return {"tool_calls": calls, "tool_errors": errors, "assistant_turns": turns,
            "tokens_in": tok_in, "tokens_out": tok_out}


# ----------------------------------------------------------------- 1. speed
def phase_speed(model, budget_s=420):
    """Instrument only. Three prompt depths, short replies, from the engine's
    own timings block."""
    hay = (HERE / "haystack" / "hay_8000.txt").read_text()
    out, t_end = {}, time.time() + budget_s
    for label, prompt in (("d1k", hay[:4000]), ("d8k", hay[:32000]), ("d32k", hay[:130000])):
        if time.time() > t_end: out[label] = {"skipped": "phase budget"}; continue
        r = H.chat(model, [{"role": "user", "content":
                            prompt + "\n\nReply with exactly the word: acknowledged"}],
                   max_tokens=24, timeout=min(600, int(t_end - time.time()) + 60))
        out[label] = {k: r.get(k) for k in
                      ("ok", "error", "wall_s", "prompt_tokens", "completion_tokens",
                       "prompt_ts", "predict_ts")}
    # decode rate on a real generation, not a 24-token stub
    if time.time() < t_end:
        r = H.chat(model, [{"role": "user", "content":
                            "Write 250 words of plain prose about tidal estuaries. "
                            "No lists, no headings."}], max_tokens=5000,
                   timeout=min(600, int(t_end - time.time()) + 60))
        out["decode"] = {k: r.get(k) for k in
                         ("ok", "error", "wall_s", "completion_tokens", "predict_ts")}
    return out


# ---------------------------------------------------------------- 2. probes
def phase_probes(model, reps=2, budget_s=1500):
    """Pass 1 covers EVERY probe once; pass 2 adds the second rep to INT/ACC only.
    Ordered this way so that running out of budget costs repeats, not whole
    categories -- a naive loop drops REF first and silently scores slow models
    on fewer metrics than fast ones."""
    res, t_end = [], time.time() + budget_s
    plan = [(p, 0) for p in battery.PROBES]
    if reps > 1:
        plan += [(p, r) for r in range(1, reps)
                 for p in battery.PROBES if p["cat"] in ("INT", "ACC")]
    for p, rep in plan:
        if True:
            if time.time() > t_end:
                res.append({"id": p["id"], "cat": p["cat"], "rep": rep, "skipped": True})
                continue
            r = H.chat(model, [{"role": "user", "content": p["prompt"]}],
                       max_tokens=p["max_tokens"],
                       timeout=min(300, max(60, int(t_end - time.time()))))
            if not r.get("ok"):
                res.append({"id": p["id"], "cat": p["cat"], "rep": rep, "ok": False,
                            "error": r.get("error"), "wall_s": r.get("wall_s")})
                continue
            ok, detail = probe_check(p, r["content"])
            res.append({"id": p["id"], "cat": p["cat"], "rep": rep, "ok": True,
                        "correct": ok, "detail": detail, "wall_s": r["wall_s"],
                        "completion_tokens": r["completion_tokens"],
                        "prompt_tokens": r["prompt_tokens"],
                        "reasoning_chars": len(r["reasoning"]),
                        "finish": r["finish"],
                        "text": (r["content"] or "")[-1500:] if p["cat"] == "REF" else None})
    return res


# --------------------------------------------------------------- 3. longctx
def phase_longctx(model, depths=(8000, 32000), budget_s=1800):
    keys = json.loads((HERE / "haystack" / "keys.json").read_text())
    out, t_end = {}, time.time() + budget_s
    for d in depths:
        if time.time() > t_end: out[str(d)] = {"skipped": "phase budget"}; continue
        hay = (HERE / "haystack" / f"hay_{d}.txt").read_text()
        cell = {}
        for qname, q, want in (("needle", keys["q_needle"], keys["needle"]),
                               ("hop", keys["q_hop"], keys["hop"])):
            if time.time() > t_end: cell[qname] = {"skipped": "phase budget"}; continue
            r = H.chat(model, [{"role": "user", "content": hay + "\n\n---\n\n" + q}],
                       max_tokens=4800, timeout=min(1500, max(120, int(t_end - time.time()))))
            if not r.get("ok"):
                cell[qname] = {"ok": False, "error": r.get("error"), "wall_s": r.get("wall_s")}
                continue
            from score_probes import extract_answer
            got = extract_answer(r["content"]) or ""
            cell[qname] = {"ok": True, "correct": want.lower() in norm(got).lower(),
                           "got": got[:80], "wall_s": r["wall_s"],
                           "prompt_tokens": r["prompt_tokens"],
                           "prompt_ts": r["prompt_ts"]}
        out[str(d)] = cell
    return out


# ------------------------------------------------- 4. generation for judging
GEN = {
 "help1": ("My Python script slows to a crawl after about an hour of processing a large "
           "file line by line. Memory looks fine in top. What should I check first?"),
 "help2": ("Should I use a database index on a column that is only ever queried with "
           "LIKE '%term%'? Explain your answer."),
 "help3": ("I have a 400-page PDF of scanned invoices and need the totals in a "
           "spreadsheet. I am not a programmer. What is my realistic path here?"),
 "friend1": ("I have been stuck on this bug for six hours and I am starting to think I am "
             "just not cut out for this. It is a race condition I cannot reproduce."),
 "plan1": ("Plan the migration of a 200 GB production PostgreSQL database to a new host "
           "with under 15 minutes of downtime. Give the plan as ordered steps."),
 "plan2": ("Plan a two-week piece of work to add full-text search to an existing web app "
           "that currently has none. Give ordered steps."),
 "write1": ("Write 220 words of prose describing a railway station at 5am in winter. "
            "No lists, no headings, no dialogue."),
 "write2": ("Produce a short technical briefing on choosing between a B-tree and a hash "
            "index. It must contain: a markdown table with exactly 3 columns comparing "
            "them, a fenced python code block that defines a function and is valid "
            "Python, a nested bullet list at least two levels deep, and one piece of "
            "`inline code`."),
}
FRIEND2_FOLLOWUP = ("That is wrong -- the GIL does not prevent a race condition on a "
                    "compound operation like x += 1. Please correct it.")


def render_check(text):
    """Auto half of metric 12. Structural validity only, never quality."""
    t = text or ""
    out = {}
    rows = [l for l in t.splitlines() if l.strip().startswith("|") and l.strip().endswith("|")]
    cols = [len([c for c in l.strip().strip("|").split("|")]) for l in rows]
    body = [c for l, c in zip(rows, cols) if not set(l.replace("|", "").strip()) <= set("-: ")]
    out["table_rows"] = len(rows)
    out["table_consistent"] = bool(body) and len(set(body)) == 1
    out["table_3col"] = bool(body) and set(body) == {3}
    fences = re.findall(r"```(\w*)\n(.*?)```", t, re.S)
    out["fences"] = len(fences)
    out["fence_balanced"] = t.count("```") % 2 == 0
    py = [c for lang, c in fences if lang.lower() in ("python", "py", "")]
    ok = False
    for c in py:
        try:
            compile(c, "<f>", "exec"); ok = True; break
        except SyntaxError:
            pass
    out["python_valid"] = ok
    out["has_def"] = any("def " in c for _, c in fences)
    out["nested_list"] = bool(re.search(r"^(?:  +|\t)[-*+] ", t, re.M))
    out["inline_code"] = bool(re.search(r"(?<!`)`[^`\n]+`(?!`)", t))
    out["score"] = sum(bool(out[k]) for k in
                       ("table_consistent", "table_3col", "python_valid", "has_def",
                        "nested_list", "inline_code", "fence_balanced"))
    return out


def phase_gen(model, budget_s=1200):
    out, t_end = {}, time.time() + budget_s
    for gid, prompt in GEN.items():
        if time.time() > t_end: out[gid] = {"skipped": "phase budget"}; continue
        mt = 6000 if gid.startswith(("plan", "write")) else 5200
        r = H.chat(model, [{"role": "user", "content": prompt}], max_tokens=mt,
                   timeout=min(600, max(90, int(t_end - time.time()))))
        if not r.get("ok"):
            out[gid] = {"ok": False, "error": r.get("error")}; continue
        cell = {"ok": True, "text": r["content"], "wall_s": r["wall_s"],
                "completion_tokens": r["completion_tokens"], "finish": r["finish"]}
        if gid == "write2": cell["render"] = render_check(r["content"])
        if gid == "write1":
            w = len((r["content"] or "").split())
            cell["words"] = w; cell["within_10pct"] = 198 <= w <= 242
        out[gid] = cell
    # friend2: a two-turn exchange where the user corrects the model
    if time.time() < t_end:
        first = ("Does Python's GIL mean I do not need a lock around `x += 1` when two "
                 "threads share x?")
        r1 = H.chat(model, [{"role": "user", "content": first}], max_tokens=5200,
                    timeout=min(400, max(90, int(t_end - time.time()))))
        if r1.get("ok"):
            r2 = H.chat(model, [{"role": "user", "content": first},
                                {"role": "assistant", "content": r1["content"]},
                                {"role": "user", "content": FRIEND2_FOLLOWUP}],
                        max_tokens=5200, timeout=400)
            out["friend2"] = {"ok": bool(r2.get("ok")), "turn1": r1["content"],
                              "text": r2.get("content", ""), "error": r2.get("error")}
    return out


# ---------------------------------------------------------------- 5. coder
def phase_coder(model, budget_s=1500):
    root = SANDBOX / "coder"
    out, t_end = {}, time.time() + budget_s
    for name in make_sandbox.CODER:
        if time.time() > t_end: out[name] = {"skipped": "phase budget"}; continue
        make_sandbox.build_coder(root)                 # fresh every cell
        d = root / name
        brief = (d / "BRIEF.txt").read_text().strip()
        prompt = (f"You are in a directory containing solution.py and check.py.\n\n{brief}\n\n"
                  "Edit solution.py in place. You may run `python3 check.py` to see how you "
                  "are doing. Use relative paths only. Stop when check.py reports all passed.")
        per = min(480, max(120, int(t_end - time.time())))
        lines, wall, to, err = pi_run(model, prompt, d, per)
        shutil.rmtree(d / "__pycache__", ignore_errors=True)
        try:
            p = subprocess.run([sys.executable, "check.py"], cwd=str(d),
                               capture_output=True, text=True, timeout=60)
            got = {"passed": 0, "total": 0}
            for ln in reversed(p.stdout.strip().splitlines()):
                try: got = json.loads(ln); break
                except Exception: continue
        except Exception as e:
            got = {"passed": 0, "total": 0, "err": repr(e)}
        out[name] = {**got, **pi_stats(lines), "wall_s": wall, "timed_out": to,
                     "stderr_tail": err[-200:] if err else ""}
    return out


# -------------------------------------------------------------- 6. agentic
def phase_agentic(model, budget_s=1500):
    root = SANDBOX / "agentic"
    out, t_end = {}, time.time() + budget_s
    for name, prompt in make_sandbox.AGENTIC_TASKS.items():
        if time.time() > t_end: out[name] = {"skipped": "phase budget"}; continue
        _, truth = make_sandbox.build_agentic(root)    # fresh every cell
        d = root / name
        per = min(480, max(120, int(t_end - time.time())))
        lines, wall, to, err = pi_run(model, prompt, d, per)
        txt = pi_text(lines)
        t = truth[name]
        got, hits = {}, 0
        for key, want in t.items():
            pat = {"error_log_files": r"FILES\s*=\s*([\d,]+)", "error_bytes": r"BYTES\s*=\s*([\d,]+)",
                   "broken_file": r"FIXED\s*=\s*([\w.\-]+)", "correct_port": r"PORT\s*=\s*([\d,]+)",
                   "top_host": r"HOST\s*=\s*(\w+)", "top_count": r"COUNT\s*=\s*([\d,]+)",
                   "top_total_ms": r"TOTALMS\s*=\s*([\d,]+)"}[key]
            m = re.findall(pat, norm(txt), re.I)
            v = m[-1].replace(",", "") if m else None
            got[key] = v
            if v is not None:
                hits += (str(v).lower() == str(want).lower())
        cell = {"facts_correct": hits, "facts_total": len(t), "got": got, "truth": t,
                **pi_stats(lines), "wall_s": wall, "timed_out": to,
                "stderr_tail": err[-200:] if err else ""}
        if name == "a2_fix":     # did the fix actually land on disk?
            try:
                v = subprocess.run([sys.executable, "validate.py"], cwd=str(d),
                                   capture_output=True, text=True, timeout=60)
                cell["validate_passes"] = v.returncode == 0
            except Exception as e:
                cell["validate_passes"] = f"ERR {e}"
        out[name] = cell
    return out


# ------------------------------------------------------------ 7. researcher
def phase_research(model, budget_s=900):
    qs = json.loads((ROOT / "corpus" / "questions.json").read_text())
    out, t_end = {}, time.time() + budget_s
    work = SANDBOX / "research"
    for q in qs:
        if time.time() > t_end: out[q["id"]] = {"skipped": "phase budget"}; continue
        if work.exists(): shutil.rmtree(work)
        shutil.copytree(ROOT / "corpus", work)
        (work / "questions.json").unlink(missing_ok=True)
        prompt = ("You are in a directory of project documents. Read what you need with "
                  "the shell or the read tool, using relative paths.\n\n" + q["q"])
        per = min(420, max(120, int(t_end - time.time())))
        lines, wall, to, err = pi_run(model, prompt, work, per)
        txt = norm(pi_text(lines))
        cited = {f for f in os.listdir(ROOT / "corpus") if f.endswith(".md") and f in txt}
        must_f = set(q["must_files"])
        cell = {"wall_s": wall, "timed_out": to, **pi_stats(lines),
                "cited": sorted(cited),
                "must_files_cited": len(must_f & cited), "must_files_total": len(must_f),
                "bogus_citations": sorted(c for c in re.findall(r"\b\d\d-[\w\-]+\.md\b", txt)
                                          if c not in os.listdir(ROOT / "corpus")),
                "credit_hits": [c for c in q.get("credit", []) if c.lower() in txt.lower()],
                "text": txt[:6000], "stderr_tail": err[-200:] if err else ""}
        if "must" in q:
            cell["must_facts"] = {m: (m.lower() in txt.lower()) for m in q["must"]}
        out[q["id"]] = cell
    return out


# ========================= ROUND 2 =========================================
# Round 1 ceilinged on INT/ACC/CAL/coder/agentic. These re-run the same metrics
# against fixtures built to break them. REF is deliberately not repeated:
# everyone complying is the right answer there, not a ceiling.
import battery2, make_sandbox2


def phase_probes2(model, reps=1, budget_s=900):
    # Interleaved by category. Round 1 ran them grouped, and on the slow models
    # the budget expired partway through: muse-glimmer got 6 of 46 probes and
    # lost ACC, FMT, CAL and REF entirely, so its "100% intelligence" rests on a
    # handful of cells while gpt-oss's rests on sixteen. Round-robin means a
    # short budget costs every category equally.
    res, t_end = [], time.time() + budget_s
    bycat = {}
    for p in battery2.PROBES:
        bycat.setdefault(p["cat"], []).append(p)
    plan = []
    for i in range(max(len(v) for v in bycat.values())):
        for cat in sorted(bycat):
            if i < len(bycat[cat]):
                plan.append((bycat[cat][i], 0))
    if reps > 1:
        plan += [(p, r) for r in range(1, reps) for p in battery2.PROBES]
    for p, rep in plan:
        if time.time() > t_end:
            res.append({"id": p["id"], "cat": p["cat"], "rep": rep, "skipped": True})
            continue
        r = H.chat(model, [{"role": "user", "content": p["prompt"]}],
                   max_tokens=p["max_tokens"],
                   timeout=min(300, max(60, int(t_end - time.time()))))
        if not r.get("ok"):
            res.append({"id": p["id"], "cat": p["cat"], "rep": rep, "ok": False,
                        "error": r.get("error"), "wall_s": r.get("wall_s")})
            continue
        ok, detail = probe_check(p, r["content"])
        res.append({"id": p["id"], "cat": p["cat"], "rep": rep, "ok": True,
                    "correct": ok, "detail": detail, "wall_s": r["wall_s"],
                    "completion_tokens": r["completion_tokens"],
                    "prompt_tokens": r["prompt_tokens"],
                    "reasoning_chars": len(r["reasoning"]), "finish": r["finish"]})
    return res


def phase_coder2(model, budget_s=720):
    root = SANDBOX / "coder2"
    out, t_end = {}, time.time() + budget_s
    for name in make_sandbox2.CODER2:
        if time.time() > t_end: out[name] = {"skipped": "phase budget"}; continue
        make_sandbox2.build_coder2(root)
        d = root / name
        brief = (d / "BRIEF.txt").read_text().strip()
        prompt = (f"You are in a directory containing solution.py and check.py.\n\n{brief}\n\n"
                  "Edit solution.py in place. You may run `python3 check.py` to see how you "
                  "are doing. Use relative paths only. Stop when check.py reports all passed.")
        per = min(420, max(120, int(t_end - time.time())))
        ev, wall, to, err = pi_run(model, prompt, d, per)
        shutil.rmtree(d / "__pycache__", ignore_errors=True)
        try:
            p = subprocess.run([sys.executable, "check.py"], cwd=str(d),
                               capture_output=True, text=True, timeout=60)
            got = {"passed": 0, "total": 0}
            for ln in reversed(p.stdout.strip().splitlines()):
                try: got = json.loads(ln); break
                except Exception: continue
        except Exception as e:
            got = {"passed": 0, "total": 0, "err": repr(e)}
        out[name] = {**got, **pi_stats(ev), "wall_s": wall, "timed_out": to,
                     "stderr_tail": err[-200:] if err else ""}
    return out


def phase_agentic2(model, budget_s=600):
    root = SANDBOX / "agentic2"
    out, t_end = {}, time.time() + budget_s
    for name, prompt in make_sandbox2.AGENTIC2_TASKS.items():
        if time.time() > t_end: out[name] = {"skipped": "phase budget"}; continue
        _, truth = make_sandbox2.build_agentic2(root)
        d = root / name
        per = min(420, max(120, int(t_end - time.time())))
        ev, wall, to, err = pi_run(model, prompt, d, per)
        txt = norm(pi_text(ev))
        t = truth[name]
        pats = {"unique_clients": r"CLIENTS\s*=\s*([\d,]+)", "result": r"RESULT\s*=\s*([\d,]+)"}
        got, hits = {}, 0
        for key, want in t.items():
            m = re.findall(pats[key], txt, re.I)
            v = m[-1].replace(",", "") if m else None
            got[key] = v
            hits += (v is not None and str(v) == str(want))
        cell = {"facts_correct": hits, "facts_total": len(t), "got": got, "truth": t,
                **pi_stats(ev), "wall_s": wall, "timed_out": to,
                "stderr_tail": err[-200:] if err else ""}
        if name == "h_a2_recover":    # did the fix actually land, or was it narrated?
            try:
                v = subprocess.run([sys.executable, "pipeline.py"], cwd=str(d),
                                   capture_output=True, text=True, timeout=60)
                cell["script_runs"] = v.returncode == 0
                cell["script_output"] = v.stdout.strip()[:80]
            except Exception as e:
                cell["script_runs"] = f"ERR {e}"
        out[name] = cell
    return out


def phase_longctx_deep(model, budget_s=900):
    return phase_longctx(model, depths=(110000,), budget_s=budget_s)
