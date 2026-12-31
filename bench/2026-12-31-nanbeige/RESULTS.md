# Nanbeige4.3-3B: speed trial (2026-12-31), not adopted

llama.cpp b13732, Vulkan, Ryzen AI Max+ 395. Q6_K (official QAD/RL-QAT GGUF) with the official DFlash2 Q4_K_M drafter. Speed only: **no quality test**.

## Decision

Removed from the roster the same day. Against `muse-glimmer-1.5-30b` it is faster on short prompts, about even at 28k and slower at 100k, with less than half the Artificial Analysis Intelligence Index score (15 against 34, both v5.0.2). It is not tiny in use: 17 GB of GTT at 131k context. `qwen3.6-35b` is faster at every depth.

## Standard depth sweep, through the router

Applied settings: draft length 3, q8_0 K / q5_1 V KV, 131k context. Same script as [roster-depth](../2026-12-30-roster-depth/RESULTS.md). Stopped before the 100k step when the model was dropped. Raw: [sweep.jsonl](sweep.jsonl).

| | first | shallow | 2k | 28k |
|---|---:|---:|---:|---:|
| decode t/s | 47.5 | 50.7 | 57.4 | 32.2 |
| prefill t/s | 1073 | | 1153 | 577 |

## Fixed-prompt tuning, direct server

[tune.py](tune.py), same seeded prompts as [muse-speed](../2026-12-31-muse-speed/RESULTS.md), 400 tokens, one run per cell. Decode t/s. Raw: [tune.jsonl](tune.jsonl).

Finalists, including 100k:

| setting | code | prose | think | edit | 2k | 28k | 100k | mean of first six |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no drafter | 35.7 | 35.4 | 35.4 | 34.8 | 34.0 | 24.0 | 13.3 | 33.2 |
| length 3 | 60.4 | 47.7 | 52.1 | 57.2 | 58.8 | 32.0 | 15.8 | 51.4 |
| length 4 | 55.4 | 51.7 | 54.8 | 55.8 | 71.0 | 26.6 | 10.3 | 52.6 |
| length 3, f16 KV | 52.1 | 47.2 | 53.0 | 55.5 | 69.4 | 35.5 | 16.4 | 52.1 |

All settings (q8_0 K / q5_1 V KV unless stated):

| setting | code | prose | think | edit | 2k | 28k | mean of first six |
|---|---:|---:|---:|---:|---:|---:|---:|
| no drafter | 35.8 | 35.5 | 35.4 | 34.7 | 33.8 | 24.1 | 33.2 |
| length 2 | 47.5 | 46.0 | 49.5 | 51.2 | 58.5 | 27.5 | 46.7 |
| length 3 | 59.5 | 47.2 | 52.5 | 57.0 | 58.8 | 32.0 | 51.2 |
| length 4 | 55.1 | 51.3 | 53.9 | 55.0 | 70.4 | 26.6 | 52.1 |
| length 5 | 50.0 | 43.4 | 50.2 | 53.6 | 73.4 | 28.4 | 49.8 |
| length 7 (card) | 45.3 | 40.2 | 48.9 | 46.0 | 63.3 | 19.0 | 43.8 |
| 3, p-min 0.5 | 47.8 | 42.0 | 45.5 | 53.4 | 59.8 | 35.0 | 47.2 |
| 5, p-min 0.5 | 50.4 | 42.4 | 46.3 | 44.2 | 62.8 | 30.8 | 46.1 |
| 7, p-min 0.5 | 42.2 | 40.0 | 50.5 | 57.7 | 62.4 | 26.4 | 46.5 |
| 3, f16 KV | 52.2 | 47.1 | 52.3 | 55.6 | 69.6 | 35.5 | 52.1 |
| 7, f16 KV | 44.8 | 39.7 | 43.7 | 60.3 | 73.2 | 26.6 | 48.1 |
| 7, q8_0 K and V | 45.0 | 40.0 | 49.5 | 42.2 | 69.0 | 19.1 | 44.1 |
| 7, ubatch 512 | 45.3 | 40.2 | 48.4 | 45.9 | 63.2 | 19.1 | 43.7 |

## Readings

- The card recommends draft length 7; 3 and 4 were faster here.
- f16 KV is a little faster at depth and takes 12 GB more GTT (29 against 17 GB).
- The KV cache grows with both loops of the looped model: about 16 GB GTT in use at 131k context, 29 GB at 262k, 52 GB at 524k.
- Thinking is on or off only; every `reasoning_effort` level other than `none` renders as on. No vision.
- pi, omp and opencode each read a file through a tool call correctly, and a short multi-turn tool task did not loop.
