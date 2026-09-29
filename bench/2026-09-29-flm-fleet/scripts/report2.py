#!/usr/bin/env python3
"""Human-readable fleet report."""
import json, pathlib

cat = {m["model"]: m for m in json.load(open(__import__("os").environ.get("FLM_CATALOG","flmall.json")))["models"]}
rows = []
for p in sorted(pathlib.Path(__import__("os").environ.get("FLEET_DIR","fleet")).glob("fb_*.json")):
    try: d = json.load(open(p))
    except Exception: continue
    c = cat.get(d["model"], {})
    flash = c.get("default_context_length", 0) <= 1024
    sp = d.get("speed", {})
    rows.append(dict(m=d["model"], fp=c.get("footprint"), ctx=c.get("default_context_length"),
        flash=flash, tg=sp.get("short_tg"), pp=sp.get("deep_pp"), dtg=sp.get("deep_tg"),
        ttft=sp.get("short_ttft"), ld=d.get("load_s"),
        tot=d.get("quality", 0), mx=d.get("quality_max", 30),
        g={k: (d.get(k, {}).get("score"), d.get(k, {}).get("max"))
           for k in ("title","instruct","tools","code","summ","needle","xform","pyfunc","chain","stream")},
        out=d.get("cost", {}).get("out_tok"), tr=d.get("cost", {}).get("trunc"),
        wall=d.get("wall_s")))

def pct(r): return r["tot"] / r["mx"]
rows.sort(key=lambda r: (-pct(r), -(r["tg"] or 0)))

def fmt(v, n=1, dash="—"):
    return dash if v is None else (f"{v:.{n}f}" if isinstance(v, float) else str(v))

print("SEAT CANDIDATES — full protocol (30 pts, 32k ctx, multi-turn, tools)")
print(f"{'model':22} {'GB':>5} {'tok/s':>6} {'@6k':>6} {'prefill':>8} {'TTFT':>5} {'load':>5} {'score':>7} {'cost':>7} {'time':>6}")
print("-" * 92)
for r in rows:
    if r["flash"]: continue
    print(f"{r['m']:22} {fmt(r['fp']):>5} {fmt(r['tg'],2):>6} {fmt(r['dtg'],2):>6} "
          f"{fmt(r['pp'],0):>8} {fmt(r['ttft'],2):>5} {fmt(r['ld'],1):>5} "
          f"{str(r['tot'])+'/'+str(r['mx']):>7} {fmt(r['out'],0):>7} {fmt(r['wall'],0)+'s':>6}")

fl = [r for r in rows if r["flash"]]
if fl:
    print("\nFLASH BUILDS — restricted protocol (23 pts; 1k ctx, single-turn, no tools)")
    print(f"{'model':22} {'GB':>5} {'tok/s':>6} {'pp@146':>7} {'pp@882':>7} {'score':>7} {'cost':>7} {'time':>6}")
    print("-" * 78)
    FLASHPP = {"gemma4e-flash:e2b": (421, 675), "gemma4e-flash:e4b": (249, 406),
               "qwen3vl-flash:4b": (341, 578)}
    FLASHTG = {"gemma4e-flash:e2b": 25.12, "gemma4e-flash:e4b": 13.68, "qwen3vl-flash:4b": 20.45}
    for r in fl:
        a, b = FLASHPP.get(r["m"], (None, None))
        print(f"{r['m']:22} {fmt(r['fp']):>5} {fmt(FLASHTG.get(r['m']),2):>6} {fmt(a,0):>7} {fmt(b,0):>7} "
              f"{str(r['tot'])+'/'+str(r['mx']):>7} {fmt(r['out'],0):>7} {fmt(r['wall'],0)+'s':>6}")

print("\nWHERE THE POINTS WENT")
NAMES = [("title","title"),("instruct","instr"),("tools","tools"),("code","bash"),("summ","summ"),
         ("needle","recall"),("xform","xform"),("pyfunc","python"),("chain","chain"),("stream","stream")]
print(f"{'model':22} " + " ".join(f"{n:>6}" for _, n in NAMES))
print("-" * 92)
for r in rows:
    cells = []
    for k, _ in NAMES:
        s, m = r["g"].get(k, (None, None))
        cells.append("  n/a" if (r["flash"] and k in ("summ","needle","chain")) else
                     ("    —" if s is None else f"{s}/{m}"))
    print(f"{r['m']:22} " + " ".join(f"{c:>6}" for c in cells))
