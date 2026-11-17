# Speed tuning round on the Strix Halo, 2026-11-17

Speed and plumbing only. **Quality was not measured for any change below**, including the two that were applied (q8_0 KV on qwen3.6 and tiel-coder, `preserve_thinking`).
Research that motivated the round, with verdicts: [`../../TUNING-2026-11-17.md`](../../TUNING-2026-11-17.md).
Raw data: [`raw/`](raw/). Scripts: [`scripts/`](scripts/).

Build `llama.cpp b12378 (0cce7580b)`, Vulkan RADV, Radeon 8060S (`uma: 1`, KHR_coopmat). Router stopped for every run (`systemctl --user stop llama-router`) and restarted after. A memory watchdog ran throughout ([`scripts/watchdog.sh`](scripts/watchdog.sh): kills llama-bench / llama-server on swap growth above baseline of more than 2 GiB or MemAvailable below 6 GiB). It never tripped.

## Instrument readings

Two instruments. `llama-bench -fa 1 -ngl 999` for prefill/decode at depth (no speculation). A direct `llama-server` per configuration ([`scripts/sd.py`](scripts/sd.py)) for speculative decoding: three prompts (code, prose, edit-with-repeats), 400 max tokens, thinking disabled, `-c 16384 -b 2048 -ub 2048`, port 8101, bypassing the router. **Repetitions: `-r 2` for ubatch, `-r 1` for KV (the `± 0.00` in the raw table is the absence of a spread, not precision), one pass for every speculation row.**

### ubatch 1024 vs 2048 ([`raw/ubatch-llama-bench.md`](raw/ubatch-llama-bench.md))

| model | depth | prefill 1024 | prefill 2048 | decode 1024 | decode 2048 |
|---|---:|---:|---:|---:|---:|
| qwen3.6 | 0 | 1811 | 1940 | 62.97 | 62.77 |
| qwen3.6 | 30k | 890 | 930 | 52.16 | 52.21 |
| tiel-coder | 0 | 1792 | 1886 | 60.37 | 59.25 |
| tiel-coder | 30k | 853 | 907 | 48.88 | 50.56 |

Prefill is 4.5 to 7% higher at 2048 in all four cells; the run-to-run spread on prefill is under 1.5% except tiel-coder d0 (± 25). Decode differences are within about 2 to 3%, which is the size of the ± on the tiel rows.

### KV cache f16 vs q8_0, decode at depth ([`raw/kv-llama-bench.md`](raw/kv-llama-bench.md))

| model | depth | decode f16 | decode q8_0 | prefill f16 | prefill q8_0 |
|---|---:|---:|---:|---:|---:|
| qwen3.8 27B dense | 0 | 13.11 | 13.08 | 387 | 392 |
| qwen3.8 27B dense | 64k | 10.45 | **11.43** | 178.7 | 176.8 |
| qwen3.6 35B-A3B | 0 | 62.26 | 63.15 | 1652 | 1621 |
| qwen3.6 35B-A3B | 64k | 44.57 | **50.29** | 531.4 | 534.1 |

Depth-64k decode: +9% (qwen3.8) and +13% (qwen3.6). Depth-0 decode and all prefill are equal. One rep each. The first attempt, which crossed K and V types, was aborted as too slow; its partial output is kept in [`raw/kv-llama-bench-aborted.md`](raw/kv-llama-bench-aborted.md) (qwen3.8 f16/f16 only).

### Speculative decoding, mean decode t/s of the three prompts ([`raw/spec-decode-ab.txt`](raw/spec-decode-ab.txt))

| configuration | code | prose | edit | mean |
|---|---:|---:|---:|---:|
| muse-glimmer, no draft | 14.1 | 14.1 | 14.1 | 14.1 |
| muse-glimmer, `draft-dflash2` (Anbeeld Q8_0 drafter) | 28.1 | 24.0 | 30.3 | **27.5** |
| flint, drafter n-max 3 (default) | 87.4 | 67.8 | 102.4 | **85.9** |
| flint, drafter n-max 5 | 96.5 | 58.9 | 97.3 | 84.2 |
| flint, drafter n-max 7 | 86.0 | 53.0 | 98.7 | 79.2 |
| qwen3.6, `draft-mtp` n-max 2 | 93.7 | 73.3 | 90.6 | 85.9 |
| qwen3.6, `draft-mtp,ngram-mod` n-max 2 | 91.1 | 78.1 | 72.5 | 80.6 |

Muse-Glimmer accepted 249 / 224 / 261 of 445 / 523 / 409 drafted tokens. Through the router (not through `sd.py`) Muse measured 26.7 t/s. The Flint sample in [`raw/flint-reasoning-sample.json`](raw/flint-reasoning-sample.json) shows 92.7 t/s, 85 of 153 drafted tokens accepted.

### Flint `reasoning_effort` ([`scripts/eff.py`](scripts/eff.py))

All seven levels (none, minimal, low, medium, high, xhigh, max) return HTTP 200 and produce no observable change in output. There is no toggle, so no `thinkingLevelMap` entry. Output of that run was not saved; only the sample above is.

### MTP tensors in GGUFs ([`raw/nextn-tensor-check.txt`](raw/nextn-tensor-check.txt))

| GGUF | `nextn` in first 60 MB | `mtp` substring |
|---|---|---|
| holo4 `q4_k_m.gguf` | no | yes (substring only, not a tensor name) |
| tiel-coder `Tiel-Coder-35B-A3B-MTP-UD-Q4_K_XL.gguf` | yes | yes |

## Interpretation

Separate from the readings above; this is judgment.

- **ubatch 2048 stays.** A prefill gain of 5 to 7% and no decode cost across two models. The research claim that Qwen3.6-class models prefer 1024 is not reproduced here.
- **q8_0 KV was applied to qwen3.6 and tiel-coder** (commit `0f48442`). The decode gain at depth is real in the instrument for qwen3.8 and qwen3.6. For **tiel-coder it is inferred**: same architecture and same ubatch behaviour, never measured with q8_0 KV. qwen3.8 already ran q8_0.
- **Muse-Glimmer drafter applied** (`8a8f21c`). The largest win of the round, and it comes from a dense 30B on a bandwidth-bound chip where draft tokens are cheap. Short context only.
- **Flint n-max 3 stays.** The three means differ by 2 to 8%, one pass each, and prose degrades monotonically with n-max, which is the only pattern that looks like signal.
- **`ngram-mod` chaining: no gain.** The edit row is not comparable between the two runs (the chained run stopped at 129 tokens against 180), so the 72.5 vs 90.6 gap is partly a length artefact. The conclusion rests on code and prose, which are within noise or slightly lower. Keep `draft-mtp` alone.
- **Holo4 has no MTP head**, so no MTP speculation is possible for it without a separate drafter.

## Limits and bias audit

- Single box, one or two repetitions. Differences under about 5% are noise, and I read none of them as findings.
- `llama-bench` measures no speculation. The q8_0 gain was measured without MTP and has not been tested together with `draft-mtp`.
- The speculation prompts are three short prompts with thinking off; acceptance on real agentic traffic (tool calls, long thinking) will differ. Temperature differs by model (1.0 Muse and Flint, 0.6 qwen3.6), so rows are compared within a model, not across.
- Every configuration I chose to test was one I proposed; no deliberately bad configuration was run as a control.
- The router-wide numbers in `bench/2026-11-11-roster-tuned/results/depth-sweep.json` **predate** the Muse drafter and the qwen3.6, tiel-coder and Laguna KV changes, so they are stale for those four models.

## Modifications to the repo and live config this round

All applied to `configs/` and mirrored to the live files (`~/.config/llama-router/models.ini`, harness configs); the router was restarted after each `models.ini` change. No `.bak` files; history is in git.

| Commit | Change |
|---|---|
| `78c4e1a` | `flint` section in `models.ini` (DFlash2 drafter, ctx 262144, temp 1.0 / top-p 0.95 / top-k 20 / min-p 0); Flint depth sweep rows |
| `2da749f` | Flint added to pi, omp, opencode (`models.json`, `models.yml`, `opencode.json`, `settings.json`, `config.yml`) and made the default in all three; `check-thinking.py` knows Flint accepts every effort level |
| `9f6afd2` | `chat-template-kwargs = {"preserve_thinking": true}` on qwen3.8, qwen3.6, tiel-coder; Laguna back to f16 KV; research record |
| `8ca3c29` | speed research verdicts and drafter candidates recorded |
| `8a8f21c` | Muse-Glimmer `spec-type = draft-dflash2` and `spec-draft-model` (drafter at `~/Models/muse-glimmer/drafter/`, sha256 `e2cfc461…4918c` verified against the upstream listing) |
| `0f48442` | `cache-type-k/v = q8_0` on qwen3.6 and tiel-coder |
| this commit | raw outputs and scripts of the measurements above; corrected measured-results table in the tuning record |

Earlier the same week, for context: `eefaff4` K2 Horizon MoVA added and made default, `133bdb6` K2 Horizon 7B added (not default), `50f7919` nemotron-lightning default, `4df644a` github-copilot provider removed from pi, `c088f5a` / `8d48a70` opencode default flipped and flipped back.

## Not yet measured or verified

Speed:
- K2 Horizon MoVA and K2 Horizon 7B: no depth sweep.
- Muse-Glimmer with the drafter at depth (only short context, 26 to 30 t/s).
- qwen3.6, tiel-coder and Laguna depth numbers after the KV changes, through the router; tiel-coder q8_0 specifically.
- q8_0 KV together with `draft-mtp`.
- Fresh roster-wide speed table (the 2026-11-11 one is stale for four models).
- `draft-dflash` vs `draft-mtp` on nemotron-lightning; gemma4-moe n-max 3; nemotron n-max 2.
- `power_dpm_force_performance_level=high` (currently `auto`); `--cache-ram` sizing.

Quality (nothing below has a score):
- q8_0 KV on qwen3.6 and tiel-coder against the hard battery and the agentic scenarios.
- `preserve_thinking`: both quality and the cache-reuse effect. The test script [`scripts/pt.py`](scripts/pt.py) was written and **never run**.
- K2 MoVA, K2 7B and Flint in our harnesses and batteries.
- Muse with the drafter (speculation should be output-preserving; not verified).

Settings left as open questions: qwen3.8 temperature (ours 0.6, vendor thinking default 1.0) and `reasoning_effort`; holo4 sampling (inferred from Qwen); gpt-oss top-k (vendor 0, ours 40); nemotron temperature (sources disagree); whether pi, omp and opencode return `reasoning_content` in history for laguna, north, flint and the Qwen family; the pi-web session-naming "empty title" error; an unexplained pi hang seen once with the removed Copilot provider.
