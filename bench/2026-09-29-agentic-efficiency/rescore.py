#!/usr/bin/env python3
"""Re-scores every saved transcript with the current score.py. Scoring is offline,
so a gate defect costs no model time to fix."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import scenarios, score

HERE = pathlib.Path(__file__).parent
for log in sorted((HERE / "run").glob("*__*__r*.jsonl")):
    model, sid, rep = log.stem.split("__")
    sc = scenarios.SCENARIOS[sid]
    out = HERE / "results" / f"{log.stem}.json"
    old = json.loads(out.read_text()) if out.exists() else {}
    res = score.score_run(log, sc["facts"](), sc["kind"])
    for k in ("model", "scenario", "rep", "thinking", "wall_s", "timed_out", "stderr_tail"):
        if k in old:
            res[k] = old[k]
    out.write_text(json.dumps(res, indent=1))
    th = res["thrash"]
    print(f"{log.stem}: calls={th['calls_total']} tail={th['calls_after_last_fact']} "
          f"repeats={th['trailing_repeats']} facts={res['facts_correct']}/{res['facts_total']} "
          f"rows={res['table_rows']} fab={len(res['fabrication_flags'])} "
          f"warr={len(res['warrant_flags'])}")
