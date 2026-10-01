#!/usr/bin/env python3
"""AFK driver. One model at a time, hard deadlines everywhere, checkpoint after
every phase so any stopping point yields a usable matrix.

Invariants:
  * never kills a process it did not start (model eviction is the router's job)
  * refuses to load a model when MemAvailable is below the guard
  * every phase is time-boxed; a hung phase costs its box, never the run
  * writes results/<model>.json after EACH phase, not at the end
"""
import argparse, json, pathlib, sys, time, traceback

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import harness as H, phases

RESULTS = ROOT / "results"; RESULTS.mkdir(exist_ok=True)

# slowest / largest last: a global deadline then costs the least coverage
ORDER = ["gpt-oss", "laguna-xs", "gemma4-moe-mtp", "qwen3.6", "tiel-coder",
         "muse-glimmer", "qwen3.8", "gemma4-dense-mtp", "mistral-small4"]

# 32 min/model. n=1 on the hard battery: round 1 already gave n=2 on the easy
# one, and here separation matters more than tight error bars. Said plainly in
# the report rather than hidden.
ROUND2 = [("probes2",  phases.phase_probes2,      600),
          ("coder2",   phases.phase_coder2,       420),
          ("agentic2", phases.phase_agentic2,     360),
          ("deepctx",  phases.phase_longctx_deep, 540)]

# Order is priority order: a slot that runs short truncates from the BOTTOM, so
# anything the user explicitly chose as a metric sits above the optional depth.
PHASES = [("speed",    phases.phase_speed,    240),
          ("probes",   phases.phase_probes,   700),
          ("longctx",  phases.phase_longctx,  420),
          ("coder",    phases.phase_coder,    480),
          ("agentic",  phases.phase_agentic,  480),
          ("gen",      phases.phase_gen,      300),
          ("research", phases.phase_research, 200)]

ap = argparse.ArgumentParser()
ap.add_argument("--models", default=",".join(ORDER))
ap.add_argument("--slot", type=int, default=2880, help="seconds of PHASES per model, excluding load")
ap.add_argument("--deadline-h", type=float, default=8.0)
ap.add_argument("--depths", default="8000,32000")
ap.add_argument("--only-phase", default=None)
ap.add_argument("--tag", default="")
ap.add_argument("--round", type=int, default=1)
ap.add_argument("--log", default=None)
a = ap.parse_args()

models = [m for m in a.models.split(",") if m]
GLOBAL_END = time.time() + a.deadline_h * 3600
LOG = RESULTS / (a.log or f"run{a.tag}.log")


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as fh:
        fh.write(line + "\n")


def monitor():
    return {"mem_avail_gib": round(H.mem_avail_gib(), 1),
            "swap_used_gib": round(H.swap_used_gib(), 1),
            "resident_gib": H.resident_rss_gib(),
            "gpu_busy": H.gpu_busy(), "t": time.strftime("%H:%M:%S")}


log(f"=== run start (round {a.round}): {len(models)} models, slot {a.slot}s, "
    f"deadline {a.deadline_h}h ===")
log(f"guard: skip load below {H.MIN_AVAIL_GIB} GiB MemAvailable")

for mi, model in enumerate(models, 1):
    out_path = RESULTS / f"{model}{a.tag}.json"
    if a.round != 1 and out_path.exists():
        rec = json.loads(out_path.read_text())      # extend round 1, never clobber it
        rec.setdefault("monitor", []); rec.setdefault("incidents", [])
        rec.setdefault("phases", {})
        rec.pop("skipped", None); rec.pop("load_failed", None)
    else:
        rec = {"model": model, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
               "monitor": [], "incidents": [], "phases": {}}

    if time.time() > GLOBAL_END:
        rec["incidents"].append("global deadline reached before this model started")
        rec["skipped"] = True
        out_path.write_text(json.dumps(rec, indent=1)); log(f"[{model}] SKIP deadline")
        continue

    avail, raw_avail, reclaimable = H.effective_avail_gib()
    pressure = H.mem_pressure_full_avg60()
    if avail < H.MIN_AVAIL_GIB or pressure > 10.0:
        rec["incidents"].append(
            f"memory guard: effective {avail:.1f} GiB "
            f"(raw {raw_avail:.1f} + reclaimable {reclaimable:.1f}), pressure {pressure:.1f}")
        rec["skipped"] = True
        out_path.write_text(json.dumps(rec, indent=1))
        log(f"[{model}] SKIP memory guard (effective {avail:.1f} GiB, pressure {pressure:.1f})")
        continue

    rec["monitor"].append({"when": "before-load", **monitor()})
    log(f"[{mi}/{len(models)} {model}] loading (evicts resident)  "
    f"effective={avail:.1f}GiB raw={raw_avail:.1f}GiB")

    t0 = time.time()
    load_s, wr = H.warm(model, timeout=min(1800, max(120, int(GLOBAL_END - time.time()))))
    rec["load_s"] = load_s
    if not wr.get("ok"):
        rec["incidents"].append(f"load/warm failed: {wr.get('error')} {wr.get('body','')[:200]}")
        rec["load_failed"] = True
        rec["monitor"].append({"when": "after-failed-load", **monitor()})
        out_path.write_text(json.dumps(rec, indent=1))
        log(f"[{model}] LOAD FAILED after {load_s}s: {wr.get('error')}")
        continue
    rec["monitor"].append({"when": "after-load", **monitor()})
    # the slot clock starts AFTER the weights are in: a 65 GB model that takes
    # six minutes to load must not thereby be scored on fewer metrics than a
    # 12 GB one. Load time is reported separately and is itself a result.
    slot_end = min(time.time() + a.slot, GLOBAL_END)
    log(f"[{model}] resident after {load_s}s  rss={H.resident_rss_gib()}GiB  "
        f"slot {int(min(a.slot, GLOBAL_END - time.time()))}s")

    for pname, fn, budget in (PHASES if a.round == 1 else ROUND2):
        if a.only_phase and pname != a.only_phase:
            continue
        left = slot_end - time.time()
        if left < 45:
            rec["phases"][pname] = {"skipped": "model slot exhausted"}
            log(f"[{model}] {pname}: SKIP (slot exhausted)")
            continue
        b = int(min(budget, left))
        ts = time.time()
        try:
            if pname == "longctx":
                d = tuple(int(x) for x in a.depths.split(",") if x)
                rec["phases"][pname] = fn(model, depths=d, budget_s=b)
            else:
                rec["phases"][pname] = fn(model, budget_s=b)
        except Exception as e:
            rec["phases"][pname] = {"phase_error": repr(e)}
            rec["incidents"].append(f"{pname} raised: {repr(e)}")
            log(f"[{model}] {pname}: EXCEPTION {e!r}")
            traceback.print_exc()
        el = round(time.time() - ts, 1)
        rec["monitor"].append({"when": f"after-{pname}", **monitor()})
        out_path.write_text(json.dumps(rec, indent=1))        # checkpoint
        log(f"[{model}] {pname}: {el}s (budget {b}s)")

    rec["total_s"] = round(time.time() - t0, 1)
    rec["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    out_path.write_text(json.dumps(rec, indent=1))
    log(f"[{model}] done in {rec['total_s']}s")

log("=== run complete ===")
