# 🧪 The roster benchmark harness

The scripts behind [BENCHMARKING.md — the `tiel-coder` vs `qwen3.6` head-to-head (2026-09-25)](../BENCHMARKING.md) and the superseded three-model roster benchmark before it. Re-runnable: this is how the roster gets re-ranked after a model, quant, or `llama.cpp` change.

## What each script measures

| Script | Instrument | Output |
|---|---|---|
| `probes.py <port> <model> <out.json>` | **Raw throughput** (tg shallow, pp/tg at ~20k, read from the server's own `timings`) + **round-1 intelligence probes** | `results/res_<tag>.json` |
| `hardprobes.py <port> <model> <out.json>` | **Round-2 (hard) intelligence probes** — the discriminating set | `results/hard_<tag>.json` |
| `agentic.py <provider> <model> <thinking> <prefix>` | **The seven-machine agentic task** through the real `pi` harness, auto-scored against ground truth | `results/agentic_<tag>.json` |
| `runmodel.sh <model-id> <thinking> <tag>` | Orchestrates one model end-to-end against the **router**: request the model (which evicts whatever was resident) → capture the load report → `probes.py` → `hardprobes.py` → `agentic.py` | all of the above |

## Running it

> 🔀 **Topology changed 2026-09-25.** There are no longer three per-model units on three ports. One unit — `llama-router.service` on **`:8100`** — serves every model declared in `~/.config/llama-router/models.ini`, and `--models-max 1` evicts before it loads. So a model is selected by the `model` field in the request, not by starting a unit. `runmodel.sh` takes `<model-id> <thinking> <tag>` now; the old `<unit> <port> <provider> …` signature is gone.

```bash
# one model resident at a time - the router enforces this with --models-max 1
systemctl --user stop sd-server.service sd-reclaim.timer   # free ~22 GB first

./runmodel.sh tiel-coder   minimal tiel      # current default seat
./runmodel.sh qwen3.6      minimal q36
./runmodel.sh qwen3.8      medium  q38
# qwen3.8-flash-next was retired 2026-09-25 and its weights deleted

systemctl --user start sd-server.service sd-reclaim.timer  # restore
```

⚠️ **Re-run the incumbent on the same day as any challenger.** The 2026-09-23 numbers were taken on the old three-unit topology, a different `ctx-size` for flash-next, and before `load-mode` was settled. Comparing a new model against those stored results would be comparing two machines. `runmodel.sh` now also prints **major fault counts before and after the run** — a model that pages is not comparable to one that doesn't, and that difference will not show up in `t/s` alone.

⚠️ **Dry-run the scorer against a correct answer in the shape you will really get.** `agentic.py`'s `score_report()` once matched *the first line containing the hostname* — on a well-formed report that is the prose preamble, not the table row, and it marked a correct model 24/28. It now prefers an actual markdown table row and falls back to any candidate line. A first-match checker penalises the better writer ([lesson 15](../BENCHMARKING.md)).

`--runs N` sets N per probe (default 2). Each model is run at **its own live thinking level** — the one its `~/.pi/agent/settings.json` entry actually uses — because the point is to rank them *as configured*, not in an artificial common mode.

## The rules this harness encodes

- **🎯 If every model aces round 1, the round is broken.** That is why there are two probe files. `probes.py` returned 16/16 for all three models; `hardprobes.py` exists because that is not a result. Any new probe must be able to *fail*.
- **✅ Verify the answer key in code before a model sees it**, and **dry-run every checker against a correct AND a wrong answer** — a checker that accepts everything scores 100% and teaches you nothing. (One scorer crash and one silently-broken checker were caught this way.)
- **🔒 Solo and uncontended.** Stop `sd-server` first; one llama unit up at a time. A `cache_n: 0` assertion and a per-call nonce keep the prompt cache from flattering repeat runs.
- **📋 Score against ground truth you collected yourself.** `agentic.py` carries the seven machines' real CPU/cores/RAM/OS in `GROUND`; re-collect it if the fleet changes. RAM matches within ±1 GB because `free -g` floors and `/proc/meminfo` rounds.

## Caveats baked into the results

Agentic cells are **N=1**; probes are **N=2**. The agentic task names its six SSH hosts explicitly rather than letting the model discover them from `~/.ssh/config` alone — the config also lists `szilvesztercsab-vm`, which is down, and chasing it adds pure variance. That makes these wall times **not** directly comparable to the 2026-08-12 eight-model run.
