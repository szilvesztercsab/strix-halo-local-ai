# Roster speed at depth

Decode and prefill of the router roster at shallow, 28k and 100k context, plus the top-k finding; measured 2026-11-11 on llama.cpp b12024, Vulkan RADV, router (`--models-max 1`) with each model's own speculation setup.

Single session, mean of 4 runs per cell, engine timings (`timings` in the server response). Run-to-run spread was under 3% except where noted. "28k" and "100k" are 27-29k and 93-99k real prompt tokens (`prompt_tokens`), each prompt carrying a unique nonce so the prompt cache cannot help.

## Decode, t/s

| model | shallow | 28k | 100k | speed mechanism |
|---|---:|---:|---:|---|
| lfm2.5 | 100.9 | 78.2 | 51.4 | none |
| gemma4-moe-mtp | 89.9 | 66.7 | 44.2 | MTP n-max 2, 80% accepted |
| qwen3.6 | 80.3 | 67.6 | 50.4 | MTP n-max 2, 81% accepted |
| gpt-oss | 72.5 | 57.9 | 39.9 | none |
| nemotron-lightning | 71.6 | 60.4 | 58.6 | MTP n-max 1, 86% accepted |
| holo4 | 70.4 | 57.8 | 41.4 | none |
| north-mini-code | 64.6 | 49.9 | 35.4 | none |
| tiel-coder | 64.5 | 55.3 | 44.3 | MTP n-max 1, 84% accepted |
| laguna-xs | 63.8 | 50.3 | 36.3 | none |
| minicpm-v-4.7 | 62.4 | 50.0 | 37.4 | none |
| gemma4-dense-mtp | 32.8 | 22.5 | 12.6 | MTP n-max 4, 69% accepted |
| qwen3.8 (27B dense) | 24.8 | 21.2 | 16.4 | MTP n-max 2, 77% accepted |
| muse-glimmer | 13.8 | 13.5 | 12.7 | none |

Prefill at 28k / 100k, t/s: qwen3.6 974 / 561, tiel-coder 958 / 558, gemma4-moe-mtp 1139 / 598. Other models were not run at depth for prefill in this round.

These numbers are stale for qwen3.6, tiel-coder and laguna-xs: later changes (q8_0 KV, a DFlash2 drafter, Q4_0 files) were not re-swept at depth. See [speed-tuning](../2026-11-17-speed-tuning/RESULTS.md) and [quant-choice](../2026-11-20-quant-choice/RESULTS.md).

## Findings

1. `top-k = 0` costs about 25% decode. Per-request override on the live router, same prompt, two repeats: gpt-oss 59 to 73, north-mini-code 51.5 to 66, nemotron-lightning 60-63 to 72-73. A gpt-oss config edit to the vendor card's `top-k = 0` had dropped it from 71 to 57 t/s; with `top-k = 40` it measures 72.5 again. Cause not isolated. Quality readings for these three were taken at `top-k = 0` and not repeated.
2. MTP helps where output is predictable and the head is trained: nemotron-lightning 49.9 to 71.6 with MTP and top-k 40 (MTP alone: 49.9 to 60.7, +22%); tiel-coder +3% on prose and +19% on code; qwen3.6 58 to 80.3. Published results from a discrete GPU predicted no gain for nemotron; that did not transfer to this APU.
3. The decode lead of gemma4-moe-mtp is a shallow-depth effect: 90 t/s falls to 44 at 100k, equal to tiel-coder. Agent sessions live at 20-100k.
4. nemotron-lightning barely slows with depth (71.6 to 58.6 at 100k, -18%; the transformer MoEs lose 31-51%) and is the fastest decoder at 100k.
5. Dense models are the slow tail at depth: gemma4-dense-mtp falls to 12.6 t/s decode and 138 t/s prefill at 100k, about 12 minutes for a 100k prefill; qwen3.8 about 8.6 minutes.
6. The coder and agentic fixtures were saturated: every model that ran them scored 100%, so they did not separate models. Real pi sessions did (lfm2.5 scored 14 of 25 on one).

## Capability instruments

Auto-scored with answer keys; hard battery on four finalists (laguna-xs: 80% intelligence, 60% accuracy, 3451 tokens per correct answer; the three below were 100% accurate), n=1 per cell, so one probe moves a score by 17-20 points.

| instrument | qwen3.6 | tiel-coder | gemma4-moe-mtp |
|---|---:|---:|---:|
| hard battery, intelligence / accuracy | 83% / 100% | 83% / 100% | 100% / 100% |
| hard battery, tokens per correct answer | 2867 | 450 | 3240 |
| 2 coder tasks via pi / omp / opencode, wall s | 27 / 42 / 31 | 29 / 59 / 31 | 64 / 72 / 62 |
| coder, agentic, 110k recall, retention | all 100% | all 100% | all 100% |

## Not measured

- Judged columns (helpfulness, planning, writing, research) were not scored: the generation phases were cut by the time slot. They are not measured, not zero.
- Probe counts per model were unequal (6 to 38) because slot budgets truncated slow reasoners, so per-model accuracy percentages are weak evidence. The agentic task did not run for qwen3.8, gemma4-dense-mtp and muse-glimmer.
- Reruns on the final config (`top-k 40`, nemotron with MTP) read lower on some cells than the first pass at `top-k 0` (north-mini-code 86% agentic and 50% retention, nemotron-lightning 86% agentic). Both passes are n=1 at temperature 1.0, so this is neither evidence that `top-k 40` hurts nor that it does not.
- `ctx-checkpoints` 8 vs 32, `--cache-ram` sizing and `spec-draft-n-max` sweeps for most models.
