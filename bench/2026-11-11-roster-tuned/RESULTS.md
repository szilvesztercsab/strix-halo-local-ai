# Tuned roster, 2026-11-11: what is the best default for pi, omp and opencode?

Full tables: [`TABLES.md`](TABLES.md) (generated from `results/*.json` by `run/final_report.py`).
Protocol and predictions, fixed before any output: [`PROTOCOL.md`](PROTOCOL.md), [`PREREGISTERED.md`](PREREGISTERED.md).

## Answer (judgment, labelled as such)

**`qwen3.6` with its MTP head (n-max 2) is the default seat for pi, omp and opencode**, in place of `gemma4-moe-mtp` (pi, opencode) and the NPU `gemma4-it:e2b` (omp). `tiel-coder` is the runner-up. This is a close call: the capability instruments tied, so the decision rests on speed at working depth and on wall time to a correct answer.

| evidence (instrument) | qwen3.6 | tiel-coder | gemma4-moe-mtp |
|---|---|---|---|
| decode t/s, shallow / 28k / 100k | 80.3 / 67.6 / 50.4 | 64.5 / 55.3 / 44.3 | 89.9 / 66.7 / 44.2 |
| prefill t/s at 28k / 100k | 974 / 561 | 958 / 558 | 1139 / 598 |
| hard battery Intel / Accur | 83% / 100% | 83% / 100% | 100% / 100% |
| hard-battery tokens per correct answer | 2867 | **450** | 3240 |
| 2 coder tasks through pi / omp / opencode, wall s | **27 / 42 / 31** | 29 / 59 / 31 | 64 / 72 / 62 |
| coder, agentic, 110k recall, retention | all 100% | all 100% | all 100% |

Why not the others: `gemma4-moe-mtp` is fastest at shallow depth (90 t/s) but its lead is gone by 100k (44 t/s) and it spends 2-4x the output tokens on the same task, so it takes twice as long to a correct answer. `tiel-coder` is the most token-efficient on hard probes (450 vs ~3000), which this run could not turn into a wall-time win in the coder tasks, where both used similar tokens.

What would change the call: a session-level comparison of real agent runs (the 2026-10-01 judged columns favoured `tiel-coder`, and were scored by me with a failed blinding), or the hard battery repeated with n>1 (one probe separates 83% from 100%).

## Speed, measured (decode t/s, mean of 4 runs; engine timings)

| model | shallow | @28k | @100k | speed mechanism |
|---|---|---|---|---|
| lfm2.5 | 100.9 | 78.2 | 51.4 | none (DSpark measured slower; dropped) |
| gemma4-moe-mtp | 89.9 | 66.7 | 44.2 | MTP n-max 2, 80% accepted |
| qwen3.6 | 80.3 | 67.6 | 50.4 | MTP n-max 2, 81% accepted |
| gpt-oss | 72.5 | 57.9 | 39.9 | none |
| nemotron-lightning | 71.6 | 60.4 | **58.6** | MTP n-max 1, 86% accepted |
| holo4 | 70.4 | 57.8 | 41.4 | none |
| north-mini-code | 64.6 | 49.9 | 35.4 | none |
| tiel-coder | 64.5 | 55.3 | 44.3 | MTP n-max 1, 84% accepted |
| laguna-xs | 63.8 | 50.3 | 36.3 | none |
| minicpm-v-4.7 | 62.4 | 50.0 | 37.4 | none |
| gemma4-dense-mtp | 32.8 | 22.5 | 12.6 | MTP n-max 4, 69% accepted |
| qwen3.8 | 24.8 | 21.2 | 16.4 | MTP n-max 2, 77% accepted |
| muse-glimmer | 13.8 | 13.5 | 12.7 | none |

Depth: the "28k" and "100k" columns are 27-29k and 93-99k real prompt tokens (engine `prompt_tokens`). The 2026-10-01 labels "d8k/d32k" were ~5.8k/~7.2k real tokens, so that bench never measured prefill or decode at true depth.

## Findings

1. **`top-k = 0` costs about 25% decode speed.** Per-request override on the live router, same prompt, two repeats: gpt-oss 59 -> 73, north-mini-code 51.5 -> 66, nemotron-lightning 60-63 -> 72-73. My own `gpt-oss` edit (`top-k = 0`, from the vendor card) had caused its drop from 71 to 57 t/s. All three now run `top-k = 40`; gpt-oss measures 72.5 again. Round-1 quality readings for these three were taken at `top-k = 0` and not repeated.
2. **MTP helps where output is predictable and the head is trained**: nemotron-lightning 49.9 -> 71.6 with MTP and top-k 40 (the separate 49.9 -> 60.7 reading isolates MTP alone, +22%); tiel-coder 58 (Oct, no MTP) -> ~60 on prose (+3%) and ~69 on code (+19%), 64.5 mean; qwen3.6 58 -> 80.3. Community data (RTX 5090) predicted the opposite for nemotron; it did not transfer to this APU.
3. **The decode lead of `gemma4-moe-mtp` is a shallow-depth effect**: 90 -> 44 t/s at 100k, equal to tiel-coder. Agent sessions live at 20-100k.
4. **`nemotron-lightning` barely slows with depth** (71.6 -> 58.6 at 100k, -18%; the transformer MoEs lose 31-51%). It is the fastest decoder at 100k.
5. **Dense models are the slow tail at depth**: gemma4-dense-mtp falls to 12.6 t/s and 138 t/s prefill at 100k, so a 100k prefill takes about 12 minutes; qwen3.8 about 8.6.
6. **The coder and agentic fixtures are saturated**: every model that ran them scored 100%. They no longer separate models. The 2026-11-11 pi session scores for lfm2.5 (14/25) and others show real tasks do separate; the fixtures do not.

## Tuning applied (from vendor cards and research, not A/B tested, per instruction)

| change | source | status |
|---|---|---|
| `qwen3.6` moved to the Unsloth MTP build, n-max 2 (hash-verified) | Unsloth guide | measured: 58 -> 80 t/s |
| `qwen3.8` moved to the re-uploaded Dynamic quant (local file was older than the upstream re-upload) | Unsloth card | measured: no speed change |
| `tiel-coder` on its MTP file, n-max 1 | model card sweep | measured: +3% prose, +19% code |
| `nemotron-lightning` MTP folded in (n-max 1); `force_nonempty_content` for coding agents | NVIDIA card; measurement | measured: +22% |
| `gpt-oss`, `north-mini-code`, `nemotron-lightning` `top-k = 40` | this run's diagnostic | measured: +25% |
| `lfm2.5-dspark`, `nemotron-lightning-mtp` sections removed; one variant per model | your instruction | done |
| pi/omp `maxTokens`, opencode `limit.output` raised to 32768 (16384 for 131k models); opencode image `modalities` on the 8 vision models; qwen3.8 `minimal` marked unsupported; names aligned | harness audit | applied; opencode image handling untested |
| defaults: pi `defaultModel`, omp `modelRoles.default`, opencode `model` -> `qwen3.6` | this run | applied |
| superseded GGUFs deleted (non-MTP qwen3.6 and tiel-coder, old qwen3.8, DSpark head, mistral-small4): ~127 GB | your instruction | done |

## Predictions vs readings (decode t/s)

| model | predicted | measured | |
|---|---|---|---|
| lfm2.5 | 100 [85-115] | 100.9 | hit |
| gpt-oss | 71 [60-80] | 56.6, then 72.5 after the top-k fix | hit after fix |
| laguna-xs | 73 [62-82] | 63.8 | hit (low edge) |
| gemma4-moe-mtp | 88 [70-100] | 89.9 | hit |
| nemotron-lightning, no MTP | 65 [45-90] | 49.9 (top-k 0) | hit (low edge) |
| nemotron-lightning, MTP vs none | 0.9x [0.7-1.1] | 1.22x | **missed** |
| north-mini-code | 55 [45-68] | 51 at top-k 0, 64.6 at 40 | hit |
| tiel-coder | 68 [58-85] | 64.5 | hit |
| qwen3.6 | 66 [56-80] | 80.3 | hit (top edge) |
| holo4 | 56 [48-64] | 70.4 | **missed high** |
| minicpm-v-4.7 | 56 [48-64] | 62.4 | hit |
| qwen3.8 | 27 [22-34] | 24.8 | hit |
| gemma4-dense-mtp | 31 [26-40] | 32.8 | hit |
| muse-glimmer | 14 [12-17] | 13.8 | hit |

Prefill at ~6k tokens came in above the 2026-10-01 anchors for 8 of 13 models (e.g. gpt-oss 1551 -> 2013, gemma4-moe-mtp 1341 -> 1638), consistent with the llama.cpp build moving from b11103 to b12024; not isolated further. Qualitative predictions: "default-seat winner is tiel-coder" missed (narrowly); "minicpm and holo4 below tiel on Intel" missed (100% vs 90% at unequal n); "lfm2.5 lowest on agentic" missed on the fixtures (saturated) and held in real pi sessions.

## What was not measured, and how far to trust this

- **Judged columns** (Helpf, Frndly, Planr, Writer, Resrch) were not scored: the `gen` and `research` phases were cut by the 12-minute slot for most models. They are `not measured`, not zero.
- **Probe counts are unequal** (6 to 38 per model) because slot budgets truncated slow reasoners; the Intel percentages are weak evidence. `agentic` did not run for qwen3.8, gemma4-dense-mtp and muse-glimmer.
- **Hard battery ran on four finalists, n=1 per cell**, one probe moves a score by 17-20 points.
- **Decode figures are single-session means** (4 runs each); run-to-run spread was under 3% except where noted in `results/decode-topup.json`.
- **The three reruns on the final config (`top-k 40`, nemotron with MTP) read lower on some cells than the first pass at `top-k 0`, and one trial per cell cannot say why.** `gpt-oss` was unchanged (34 of 35 probes, all coder and agentic correct). `north-mini-code` dropped to 86% agentic (wrong port, 8077 for 8007) and 50% retention (at 28k the needle returned an empty answer, and the hop returned the right key with a non-ASCII hyphen that the checker rejects). `nemotron-lightning` dropped to 86% agentic (one tool call, wrong byte total). These are n=1 stochastic samples at temperature 1.0 and the superseded runs are also n=1, so this is not evidence that `top-k 40` is worse; it is also not evidence that it is not. The old and new files are both kept (`results/superseded/`). A repeat of those cells is the way to settle it.
- **Opencode token and tool counts in the seat test are partial** (different event shape); only pass and wall time are comparable across harnesses.
- **Audit items not tested**: `ctx-checkpoints` 8 vs 32, `spec-draft-n-max` sweeps, `--cache-ram`. You asked for no A/B of tuning; these remain open.
- **Reviewer bias**: all instrument columns come from checkers with answer keys; the pick of default is my judgment.

## Reproduce

`run/go.sh` (gates + round 1), `run/decode_topup.py`, `run/orchestrate.py --round 2`, `run/seat.py`, `run/depth_sweep.py`, `run/diag_topk.py`, `run/final_report.py`. Raw results are in `results/`.
