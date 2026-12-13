# Quant choice and drafters

Decode and prefill speed of several quants of qwen3.6 35B-A3B, and speculation options for qwen3.6 and qwen3.8. Speed only: no quality was measured for any quant. Measured 2026-11-20 on llama.cpp b12378, Vulkan RADV, Radeon 8060S, `power_dpm_force_performance_level=high`, router stopped.

## qwen3.6 35B-A3B, quant vs speed

`llama-bench -fa 1 -ngl 999 -p 2048 -n 64 -r 2`, depth 0, no speculation.

| quant | file size | prefill t/s | decode t/s |
|---|---:|---:|---:|
| bartowski `Q4_0` | 19.40 GiB | 1679 | 74.45 |
| bartowski `Q4_K_M` (plain) | 20.74 GiB | 1449 | 69.92 |
| unsloth `UD-IQ4_XS` | 16.50 GiB | 1362 | 63.67 |
| unsloth `UD-Q4_K_M` | 21.10 GiB | 1489 | 59.77 |
| unsloth `MXFP4_MOE` | 20.21 GiB | 1570 | 57.99 |

The `UD-IQ4_XS` file has no MTP (`nextn`) tensors; the other four do. File size does not predict decode speed: the smallest file is third, and plain `Q4_K_M` beats `UD-Q4_K_M` by 17%. Tensor types matter more than bytes. `Q4_0` is a legacy format with a known quality cost against K-quants; that cost was not measured. One external datapoint (llama.cpp discussion 19890, a different GPU) found Q4_0-heavy mixes won prefill but lost decode, so the pattern is not universal.

## qwen3.6 with `draft-mtp` n-max 2, by quant

Direct `llama-server` per file, three prompts (code, prose, edit), 400 max tokens, thinking off, `-c 16384 -b 2048 -ub 2048`, one pass.

| file | code | prose | edit | mean |
|---|---:|---:|---:|---:|
| `Q4_0` | 102.0 | 84.0 | 95.7 | 93.9 |
| plain `Q4_K_M` | 96.6 | 79.0 | 94.6 | 90.1 |
| `UD-Q4_K_M` | 89.3 | 74.9 | 89.1 | 84.4 |

With MTP on, the quant gap shrinks (`Q4_0` +11% over UD, against +25% without speculation); draft acceptance is unchanged.

## qwen3.6 `Q4_0`, speculation A/B

Same method, q8_0 KV, two passes per configuration. Drafter: a third-party Q8_0 conversion of a DFlash2 checkpoint (sha256 verified against the upstream listing).

| configuration | pass 1 mean t/s | pass 2 mean t/s | vs MTP n-max 2 | accepted / drafted |
|---|---:|---:|---|---|
| `draft-mtp` n-max 2 | 97.2 | 95.6 | baseline | 79% |
| `draft-mtp` n-max 3 | 99.3 | 99.2 | +2.2% / +3.8% | 75% |
| `draft-mtp` n-max 4 | 94.7 | 99.3 | -2.6% / +3.9% | 66% |
| `draft-mtp` n-max 2 + q8_0 draft KV | 96.0 | 97.8 | -1.3% / +2.4% | 81% |
| `draft-dflash2` | 105.4 | 107.0 | +8.4% / +12.0% | 76% |

`draft-dflash2` is the only variant above the 5% bar on both passes; the MTP variants are inside noise. A single router request afterwards gave 127.8 t/s with 257 of 274 drafts accepted (one sample; a different single request from the 105.2 t/s in the smoke table below, so use neither as a rate).

## qwen3.8 27B, speculation

UD-Q4_K_M target, q8_0 KV, same prompts.

| configuration | code | prose | edit | mean |
|---|---:|---:|---:|---:|
| no draft | 12.7 | 12.8 | 12.8 | 12.8 |
| `draft-mtp` n-max 2 | 26.9 | 23.6 | 27.7 | 26.1 |
| `draft-dflash2`, Q8_0 drafter | 32.5 | 23.3 | 35.4 | 30.4 |

DFlash2 beat MTP by 16% on the mean. Prose is flat between them; the gain is in code and edit.

## Router smoke tests

One request each through the router, 300 to 350 max tokens, thinking off. Single samples, not benchmarks; they show that the files load and speculation accepts.

| model | decode t/s | accepted / drafted |
|---|---:|---|
| qwen3.6 `Q4_0` | 105.2 | 72/78 |
| qwen3.8 `Q4_0` + DFlash2 | 35.6 | 256/277 |
| flint `Q4_0` | 108.4 | 227/360 |
| nemotron-lightning `Q4_0` | 91.9 | 168/180 |
| north-mini-code `Q4_0` | 81.7 | no drafter |
| minicpm-v-4.7 `Q4_0` | 73.9 | no drafter |
| gemma4-12b-mtp | 80.9 | 219/318 |
| minicpm5-1b | 201.3 | no drafter |

## Limits

- The `Q4_0` choice for every model other than qwen3.6 rests on an analogy from one MoE model; those files were not benchmarked against their K-quant twins.
- One box, `-r 2` for `llama-bench`, one pass for speculation. The qwen3.6 baseline read 59.8 here against 62.3 on 2026-11-17 (different power setting), so compare only within one table.
- Prompts are short with thinking off; acceptance on agentic traffic will differ. The DFlash2 drafter was trained against base weights, not a `Q4_0` quant, and the DFlash2 plus `Q4_0` pair was only run through the router smoke test for qwen3.8.
- Gemma4 files stay on unsloth's UD quants because unsloth publishes 3 to 7 times lower KL divergence for them than for Google's `Q4_0` (vendor claim, not checked here).
