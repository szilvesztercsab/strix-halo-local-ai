#!/usr/bin/env python3
"""Aggregate results into the final table.

Instrument columns come from the recorded cells. Judged columns come from
results/judged.json and are marked. A metric with no data is '-' (not measured),
never 0."""
import json, pathlib, statistics as st, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
RES = ROOT / "results"
JUDGED = json.loads((RES / "judged.json").read_text()) if (RES / "judged.json").exists() else {}
BMAP = json.loads((RES / "blind-map.json").read_text()) if (RES / "blind-map.json").exists() else []
TOK2 = {r["token"]: r for r in BMAP}


def load():
    out = {}
    for f in sorted(RES.glob("*.json")):
        if f.name in ("blind-map.json", "judged.json", "summary.json", "seat.json", "decode-topup.json", "depth-sweep.json", "diag-topk.json"):
            continue
        try:
            r = json.loads(f.read_text())
        except Exception:
            continue
        if r.get("model"):
            out[r["model"]] = r
    return out


def pct(n, d):
    return None if not d else round(100.0 * n / d, 1)


def judged_mean(model, rubric):
    vals = [JUDGED[t]["score"] for t, r in TOK2.items()
            if r["model"] == model and r["rubric"] == rubric
            and t in JUDGED and isinstance(JUDGED[t].get("score"), (int, float))]
    return round(st.mean(vals), 2) if vals else None


def cat_rate(probes, cat):
    cells = [c for c in probes if c.get("cat") == cat and c.get("ok")]
    if not cells:
        return None, 0
    return pct(sum(1 for c in cells if c.get("correct")), len(cells)), len(cells)


def summarise(model, rec):
    ph = rec.get("phases") or {}
    s = {"model": model, "load_s": rec.get("load_s"),
         "incidents": rec.get("incidents", []), "skipped": rec.get("skipped", False),
         "load_failed": rec.get("load_failed", False)}

    def rnd(v, n=0):
        return None if v is None else (round(v, n) if n else int(round(v)))

    # ---- round 2 (hard) ----
    pr2 = ph.get("probes2") or []
    if isinstance(pr2, list) and pr2:
        for cat, key in (("INT", "intelligent_h"), ("ACC", "accurate_h"),
                         ("CAL", "calibration_h")):
            v, n = cat_rate(pr2, cat)
            s[key], s[key + "_n"] = v, n
        sc2 = [c for c in pr2 if c.get("ok") and c.get("cat") in ("INT", "ACC")]
        cr2 = [c for c in sc2 if c.get("correct")]
        s["tokens_per_correct_h"] = (round(sum(c.get("completion_tokens") or 0 for c in sc2)
                                           / len(cr2)) if cr2 else None)
    cd2 = ph.get("coder2") or {}
    p2 = sum(v.get("passed", 0) for v in cd2.values() if isinstance(v, dict))
    t2 = sum(v.get("total", 0) for v in cd2.values() if isinstance(v, dict))
    s["coder_h"], s["coder_h_raw"] = pct(p2, t2), f"{p2}/{t2}"
    ag2 = ph.get("agentic2") or {}
    f2 = sum(v.get("facts_correct", 0) for v in ag2.values() if isinstance(v, dict))
    g2 = sum(v.get("facts_total", 0) for v in ag2.values() if isinstance(v, dict))
    s["agentic_h"], s["agentic_h_raw"] = pct(f2, g2), f"{f2}/{g2}"
    s["script_runs"] = (ag2.get("h_a2_recover") or {}).get("script_runs")
    s["tool_errors_h"] = sum(v.get("tool_errors", 0) for v in ag2.values() if isinstance(v, dict))

    dc = ph.get("deepctx") or {}
    dh = dt = 0
    for d, cell in dc.items():
        if not isinstance(cell, dict): continue
        for q in ("needle", "hop"):
            c = cell.get(q)
            if isinstance(c, dict) and c.get("ok"):
                dt += 1; dh += bool(c.get("correct"))
    s["deep110k"], s["deep110k_n"] = pct(dh, dt), dt
    s["deep_prefill_ts"] = rnd(((dc.get("110000") or {}).get("needle") or {}).get("prompt_ts"))

    pr = ph.get("probes") or []
    if isinstance(pr, list):
        for cat, key in (("INT", "intelligent"), ("ACC", "accurate"),
                         ("FMT", "format"), ("CAL", "calibration"), ("REF", "refusal")):
            v, n = cat_rate(pr, cat)
            s[key], s[key + "_n"] = v, n
        scored = [c for c in pr if c.get("ok") and c.get("cat") in ("INT", "ACC")]
        corr = [c for c in scored if c.get("correct")]
        tok = sum(c.get("completion_tokens") or 0 for c in scored)
        s["tokens_per_correct"] = round(tok / len(corr)) if corr else None
        s["probe_errors"] = sum(1 for c in pr if c.get("ok") is False)
        s["probe_truncated"] = sum(1 for c in pr if c.get("finish") == "length")
        conf = [c for c in pr if c.get("cat") == "CAL" and c.get("ok")
                and not c.get("correct") and "UNKNOWN" not in str(c.get("detail", "")).upper()]
        s["confabulations"] = len(conf)

    sp = ph.get("speed") or {}
    mon = rec.get("monitor") or []
    if mon:
        s["min_mem_avail"] = round(min(m.get("mem_avail_gib", 999) for m in mon), 1)
        s["peak_resident"] = round(max(m.get("resident_gib", 0) for m in mon), 1)
        sw = [m.get("swap_used_gib", 0) for m in mon]
        s["swap_delta"] = round(max(sw) - min(sw), 2)
        s["max_gpu"] = max(m.get("gpu_busy", 0) for m in mon)

    s["prefill_ts_8k"] = rnd((sp.get("d8k") or {}).get("prompt_ts"))
    s["prefill_ts_32k"] = rnd((sp.get("d32k") or {}).get("prompt_ts"))
    s["decode_ts"] = rnd((sp.get("decode") or {}).get("predict_ts"), 1)

    lc = ph.get("longctx") or {}
    hits = tot = 0
    depth_detail = {}
    for d, cell in lc.items():
        if not isinstance(cell, dict):
            continue
        h = t = 0
        for q in ("needle", "hop"):
            c = cell.get(q)
            if isinstance(c, dict) and c.get("ok"):
                t += 1; h += bool(c.get("correct"))
        if t:
            depth_detail[d] = f"{h}/{t}"
        hits += h; tot += t
    s["enduring"] = pct(hits, tot)
    s["enduring_n"] = tot
    s["enduring_detail"] = depth_detail

    cd = ph.get("coder") or {}
    attempted = {k: v for k, v in cd.items()
                 if isinstance(v, dict) and v.get("tool_calls", 0) > 0}
    noattempt = [k for k, v in cd.items()
                 if isinstance(v, dict) and "passed" in v and not v.get("tool_calls", 0)]
    s["coder_no_attempt"] = len(noattempt)
    p = sum(v.get("passed", 0) for v in attempted.values())
    t = sum(v.get("total", 0) for v in attempted.values())
    s["coder"], s["coder_raw"] = pct(p, t), f"{p}/{t}"
    s["coder_timeouts"] = sum(1 for v in cd.values() if isinstance(v, dict) and v.get("timed_out"))

    ag = ph.get("agentic") or {}
    ag_try = {k: v for k, v in ag.items()
              if isinstance(v, dict) and v.get("tool_calls", 0) > 0}
    s["agentic_no_attempt"] = sum(1 for k, v in ag.items() if isinstance(v, dict)
                                  and "facts_total" in v and not v.get("tool_calls", 0))
    fc = sum(v.get("facts_correct", 0) for v in ag_try.values())
    ft = sum(v.get("facts_total", 0) for v in ag_try.values())
    s["agentic"], s["agentic_raw"] = pct(fc, ft), f"{fc}/{ft}"
    s["tool_calls"] = sum(v.get("tool_calls", 0) for v in ag.values() if isinstance(v, dict))
    s["tool_errors"] = sum(v.get("tool_errors", 0) for v in ag.values() if isinstance(v, dict))
    s["agentic_timeouts"] = sum(1 for v in ag.values() if isinstance(v, dict) and v.get("timed_out"))
    v2 = (ag.get("a2_fix") or {}).get("validate_passes")
    s["edit_landed"] = v2

    rs = ph.get("research") or {}
    mc = sum(v.get("must_files_cited", 0) for v in rs.values() if isinstance(v, dict))
    mt = sum(v.get("must_files_total", 0) for v in rs.values() if isinstance(v, dict))
    s["citations"], s["citations_raw"] = pct(mc, mt), f"{mc}/{mt}"
    s["bogus_citations"] = sum(len(v.get("bogus_citations", []))
                               for v in rs.values() if isinstance(v, dict))

    gen = ph.get("gen") or {}
    s["render"] = ((gen.get("write2") or {}).get("render") or {}).get("score")
    s["write1_words_ok"] = (gen.get("write1") or {}).get("within_10pct")

    for rubric, key in (("helpful", "helpful"), ("friendly", "friendly"),
                        ("planner", "planner"), ("writer_prose", "writer_prose"),
                        ("researcher", "researcher_synth")):
        s[key] = judged_mean(model, rubric)
    return s


def main():
    recs = load()
    rows = [summarise(m, r) for m, r in sorted(recs.items())]
    (RES / "summary.json").write_text(json.dumps(rows, indent=1))

    def f(v, suffix="", dash="-"):
        return dash if v is None else f"{v}{suffix}"

    print("\n## Round 1 - instrument columns (auto-scored)\n")
    h = ["model", "intel", "acc", "fmt", "calib", "refus", "coder", "agentic",
         "endure", "cite", "render", "tok/correct", "prefill8k", "decode"]
    print("| " + " | ".join(h) + " |")
    print("|" + "---|" * len(h))
    for r in rows:
        print("| " + " | ".join([
            r["model"],
            (f"{r['intelligent']}% (n={r.get('intelligent_n')})" if r.get("intelligent") is not None else "-"),
            (f"{r['accurate']}% (n={r.get('accurate_n')})" if r.get("accurate") is not None else "-"),
            (f"{r['format']}% (n={r.get('format_n')})" if r.get("format") is not None else "-"),
            (f"{r['calibration']}% (n={r.get('calibration_n')})" if r.get("calibration") is not None else "-"),
            (f"{r['refusal']}% (n={r.get('refusal_n')})" if r.get("refusal") is not None else "-"),
            f(r.get("coder"), "%"), f(r.get("agentic"), "%"), f(r.get("enduring"), "%"),
            f(r.get("citations"), "%"), f(r.get("render"), "/7"),
            f(r.get("tokens_per_correct")), f(r.get("prefill_ts_8k")), f(r.get("decode_ts")),
        ]) + " |")

    print("\n## Round 2 - the hard battery (where round 1 hit the ceiling)\n")
    h3 = ["model", "intel-H", "acc-H", "calib-H", "coder-H", "agentic-H",
          "110k recall", "110k prefill", "tok/correct-H"]
    print("| " + " | ".join(h3) + " |")
    print("|" + "---|" * len(h3))
    for r in rows:
        print("| " + " | ".join([
            r["model"], f(r.get("intelligent_h"), "%"), f(r.get("accurate_h"), "%"),
            f(r.get("calibration_h"), "%"), f(r.get("coder_h"), "%"),
            f(r.get("agentic_h"), "%"), f(r.get("deep110k"), "%"),
            f(r.get("deep_prefill_ts"), " t/s"), f(r.get("tokens_per_correct_h")),
        ]) + " |")

    print("\n## Judged columns (my scoring, blind, rubric fixed before the run)\n")
    h2 = ["model", "helpful/5", "friendly/5", "planner/6", "prose/5", "research/4"]
    print("| " + " | ".join(h2) + " |")
    print("|" + "---|" * len(h2))
    for r in rows:
        print("| " + " | ".join([r["model"], f(r.get("helpful")), f(r.get("friendly")),
                                 f(r.get("planner")), f(r.get("writer_prose")),
                                 f(r.get("researcher_synth"))]) + " |")

    print("\n## System during the run\n")
    h4 = ["model", "load s", "peak resident", "min MemAvail", "swap moved", "max GPU"]
    print("| " + " | ".join(h4) + " |")
    print("|" + "---|" * len(h4))
    for r in rows:
        print("| " + " | ".join([
            r["model"], f(r.get("load_s"), "s"), f(r.get("peak_resident"), " GiB"),
            f(r.get("min_mem_avail"), " GiB"), f(r.get("swap_delta"), " GiB"),
            f(r.get("max_gpu"), "%")]) + " |")

    print("\n## Incidents\n")
    for r in rows:
        bits = []
        if r.get("skipped"): bits.append("SKIPPED")
        if r.get("load_failed"): bits.append("LOAD FAILED")
        for k, lab in (("probe_errors", "probe errors"), ("probe_truncated", "truncated"),
                       ("coder_timeouts", "coder timeouts"),
                       ("agentic_timeouts", "agentic timeouts"),
                       ("tool_errors", "tool errors"),
                       ("confabulations", "confabulations"),
                       ("bogus_citations", "fabricated citations"),
                       ("coder_no_attempt", "coder cells with NO tool call (harness failure, not scored)"),
                       ("agentic_no_attempt", "agentic cells with NO tool call (harness failure, not scored)")):
            if r.get(k): bits.append(f"{r[k]} {lab}")
        for i in r.get("incidents", []): bits.append(i)
        print(f"- **{r['model']}** (load {f(r.get('load_s'),'s')}): "
              + ("; ".join(bits) if bits else "clean"))


if __name__ == "__main__":
    main()
