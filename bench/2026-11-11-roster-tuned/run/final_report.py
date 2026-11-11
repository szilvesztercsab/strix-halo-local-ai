#!/usr/bin/env python3
"""Build RESULTS.md and FULL-MATRIX.md from results/*.json. Every number is read, none typed."""
import json, pathlib, statistics as st, sys
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent; RES = ROOT / "results"
sys.path.insert(0, str(HERE))
import report as R

ORDER = ["tiel-coder", "qwen3.6", "gemma4-moe-mtp", "laguna-xs", "holo4", "minicpm-v-4.7", "nemotron-lightning",
         "north-mini-code", "lfm2.5", "gpt-oss", "qwen3.8", "gemma4-dense-mtp", "muse-glimmer"]
top = json.loads((RES / "decode-topup.json").read_text())
dep = json.loads((RES / "depth-sweep.json").read_text())
seat = json.loads((RES / "seat.json").read_text())
r1 = R.load()


def dec(m):
    v = top.get(m)
    xs = [x["predict_ts"] for x in (v or {}).get("runs", {}).values() if x.get("predict_ts")]
    return round(st.mean(xs), 1) if xs else None


def f(x, s="", n=0):
    return "-" if x is None else (f"{x:.{n}f}{s}" if n else f"{round(x)}{s}")


rows = {}
for m in ORDER:
    s = R.summarise(m, r1[m]) if m in r1 else {}
    d = dep.get(m, {})
    rows[m] = dict(s, dec=dec(m),
                   d30=(d.get("30k") or {}), d100=(d.get("100k") or {}),
                   load=(top.get(m) or {}).get("load_s"))

out = []
w = out.append
w("# Tuned roster, 2026-11-11 - results\n")
w("Instrument readings only; judgment is in the last section and labelled. `-` = not measured (never zero).\n")
w("## Speed leaderboard (decode t/s, mean of 4 long-timeout runs; shallow ~0.7k prompt)\n")
w("| rank | model | decode shallow | decode @28k | decode @100k | prefill @6k | prefill @28k | prefill @100k | load s |")
w("|---|---|---|---|---|---|---|---|---|")
for i, m in enumerate(sorted(ORDER, key=lambda m: -(rows[m]["dec"] or 0)), 1):
    r = rows[m]
    w(f"| {i} | **{m}** | {f(r['dec'], '', 1)} | {f(r['d30'].get('predict_ts'), '', 1)} | {f(r['d100'].get('predict_ts'), '', 1)} "
      f"| {f(r.get('prefill_ts_8k'))} | {f(r['d30'].get('prompt_ts'))} | {f(r['d100'].get('prompt_ts'))} | {f(r['load'], '', 1)} |")
w("\nTokens are the engine's own `prompt_tokens`: the '28k' column is ~27-29k real tokens, '100k' is ~93-99k.\n")
w("## Capability (round 1: all 13 models; hard battery: 4 finalists)\n")
w("| model | Intel | Accur | coder | agentic | retention | hard Intel | hard Accur | hard coder | hard agentic | 110k recall | tok/correct (hard) |")
w("|---|---|---|---|---|---|---|---|---|---|---|---|")
for m in ORDER:
    r = rows[m]
    w(f"| {m} | {f(r.get('intelligent'), '%')} (n={r.get('intelligent_n','-')}) | {f(r.get('accurate'), '%')} | {f(r.get('coder'), '%')} | "
      f"{f(r.get('agentic'), '%')} | {f(r.get('enduring'), '%')} | {f(r.get('intelligent_h'), '%')} | {f(r.get('accurate_h'), '%')} | "
      f"{f(r.get('coder_h'), '%')} | {f(r.get('agentic_h'), '%')} | {f(r.get('deep110k'), '%')} | {f(r.get('tokens_per_correct_h'))} |")
w("\n## Default-seat test: same two checkable coder tasks through each harness (no config edited)\n")
w("| model | harness | passed | wall s | output tokens | tool events |")
w("|---|---|---|---|---|---|")
agg = {}
for x in seat:
    a = agg.setdefault((x["model"], x["harness"]), [0, 0, 0.0, 0, 0])
    a[0] += x["passed"] == x["total"]; a[1] += 1; a[2] += x["wall_s"]; a[3] += x["tokens_out"]; a[4] += x["tool_events"]
for (m, h), a in agg.items():
    w(f"| {m} | {h} | {a[0]}/{a[1]} | {a[2]:.0f} | {a[3]} | {a[4]} |")
w("\nOpencode's token and tool counts come from a different event shape that the parser reads only partly; compare pass and wall time across harnesses, not those two columns.\n")

import re
w("\n## Resource record (llmhw after the shallow decode runs; derived KV + compute = GPU memory minus weights files)\n")
w("| model | weights GiB | GPU memory GiB | KV + compute GiB | speculation acceptance |")
w("|---|---|---|---|---|")
for m in ORDER:
    t = (top.get(m) or {}).get("llmhw", "")
    g = lambda pat: (re.search(pat, t) or [None, None])[1]
    acc = g(r"speculation\s+(\d+ / \d+ drafted tokens accepted \(\d+%\))")
    w(f"| {m} | {g(r'weights files\s+([\d.]+)') or '-'} | {g(r'GPU memory\s+([\d.]+)') or '-'} | {g(r'~ ([\d.]+) GiB') or '-'} | {acc or '-'} |")
(ROOT / "TABLES.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
