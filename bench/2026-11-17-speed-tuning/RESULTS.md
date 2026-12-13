# Speed tuning: ubatch, KV type, drafters

Speed only; quality was not measured for any change below. Measured 2026-11-17 on llama.cpp b12378, Vulkan RADV, Radeon 8060S, router stopped for every run.

Two instruments. `llama-bench -fa 1 -ngl 999` for prefill and decode at depth (no speculation). A direct `llama-server` per configuration for speculative decoding: three prompts (code, prose, edit with repeats), 400 max tokens, thinking off, `-c 16384 -b 2048 -ub 2048`, bypassing the router. Repetitions: `-r 2` for ubatch, `-r 1` for KV (a `± 0.00` in the raw table means no spread, not precision), one pass for every speculation row. Differences under about 5% are noise.

## ubatch 1024 vs 2048

| model | depth | prefill 1024 | prefill 2048 | decode 1024 | decode 2048 |
|---|---:|---:|---:|---:|---:|
| qwen3.6 | 0 | 1811 | 1940 | 62.97 | 62.77 |
| qwen3.6 | 30k | 890 | 930 | 52.16 | 52.21 |
| tiel-coder | 0 | 1792 | 1886 | 60.37 | 59.25 |
| tiel-coder | 30k | 853 | 907 | 48.88 | 50.56 |

Prefill is 4.5 to 7% higher at 2048 in all four cells; decode differences are within 2 to 3%. A published claim that Qwen3.6-class models prefer 1024 was not reproduced. On lfm2.5 (2026-11-11, b12024, first request on a fresh server, 5.9k prompt) 1024 was 3% below 2048 and 512 was 13% below.

## KV cache f16 vs q8_0, decode at depth

| model | depth | decode f16 | decode q8_0 | prefill f16 | prefill q8_0 |
|---|---:|---:|---:|---:|---:|
| qwen3.8 27B dense | 0 | 13.11 | 13.08 | 387 | 392 |
| qwen3.8 27B dense | 64k | 10.45 | 11.43 | 178.7 | 176.8 |
| qwen3.6 35B-A3B | 0 | 62.26 | 63.15 | 1652 | 1621 |
| qwen3.6 35B-A3B | 64k | 44.57 | 50.29 | 531.4 | 534.1 |

At 64k depth q8_0 decodes 9% (qwen3.8) and 13% (qwen3.6) faster; depth-0 decode and all prefill are equal. Measured without MTP, one repetition. The combination of q8_0 KV with `draft-mtp` was not tested here. The live router runs q8_0 KV with MTP and DFlash2 on several models; see [gotchas](../../docs/gotchas.md#q8_0-kv-cache-with-speculative-decoding) for the open question about long-context device-lost reports.

## Speculative decoding, mean decode t/s of the three prompts

| configuration | code | prose | edit | mean |
|---|---:|---:|---:|---:|
| muse-glimmer, no draft | 14.1 | 14.1 | 14.1 | 14.1 |
| muse-glimmer, `draft-dflash2` (third-party Q8_0 drafter) | 28.1 | 24.0 | 30.3 | 27.5 |
| flint, drafter n-max 3 | 87.4 | 67.8 | 102.4 | 85.9 |
| flint, drafter n-max 5 | 96.5 | 58.9 | 97.3 | 84.2 |
| flint, drafter n-max 7 | 86.0 | 53.0 | 98.7 | 79.2 |
| qwen3.6, `draft-mtp` n-max 2 | 93.7 | 73.3 | 90.6 | 85.9 |
| qwen3.6, `draft-mtp,ngram-mod` n-max 2 | 91.1 | 78.1 | 72.5 | 80.6 |

- Muse-Glimmer accepted 249 / 224 / 261 of 445 / 523 / 409 drafted tokens; through the router it measured 26.7 t/s. The gain comes from a dense 30B on a bandwidth-bound chip, where draft tokens are cheap. Short context only.
- Flint: the three means differ by 2 to 8% from one pass each; prose degrades monotonically with n-max, which is the only pattern that looks like signal. n-max 3 stays.
- `ngram-mod` chaining: no gain. The edit row is not comparable between the two runs (the chained run stopped at 129 tokens against 180), so keep `draft-mtp` alone.
- Temperature differs by model (1.0 for Muse and Flint, 0.6 for qwen3.6), so compare rows within a model, not across.

## Flint reasoning effort

All seven levels (none to max) return HTTP 200 and change nothing observable in the output; there is no toggle.

## MTP tensors in GGUFs

An MTP head ships inside some files as `nextn` tensors; check with [`ggufcheck.py`](../ggufcheck.py). holo4 `q4_k_m` has none; the tiel-coder `MTP-UD-Q4_K_XL` file has them. Without them, MTP speculation is impossible for that file.

## Not measured

- Depth sweeps for K2 Horizon, and for Muse-Glimmer with its drafter (only short context, 26 to 30 t/s).
- q8_0 KV on tiel-coder (inferred from qwen3.6, same architecture); q8_0 KV together with `draft-mtp`.
- Quality of q8_0 KV, of `preserve_thinking`, and of Muse with a drafter (speculation should preserve output; not verified).
- Speculation on real agentic traffic: the prompts here are short with thinking off, and acceptance there will differ.
- `power_dpm_force_performance_level=high` against `auto` (this round ran `auto`; the [quant-choice](../2026-11-20-quant-choice/RESULTS.md) round ran `high`, and the same qwen3.6 file read 59.8 there against 62.3 here).
