# Quant choice and qwen3.8 drafter, 2026-11-20

Speed only. **No quality was measured for any quant below.** Scripts: [`scripts/`](scripts/). Raw output: [`raw/`](raw/).

Build `llama.cpp b12378 (0cce7580b)`, Vulkan RADV, Radeon 8060S. `power_dpm_force_performance_level=high` for every run (set earlier the same day). Router stopped for every run. Memory watchdog ([`scripts/watchdog.sh`](scripts/watchdog.sh)) never tripped.

## Instrument readings

### qwen3.6 35B-A3B, quant vs speed ([`raw/bench-*.md`](raw/))

`llama-bench -fa 1 -ngl 999 -p 2048 -n 64 -r 2`, depth 0, no speculation.

| quant | file size | prefill t/s | decode t/s |
|---|---:|---:|---:|
| bartowski `Q4_0` | 19.40 GiB | 1679 | **74.45** |
| bartowski `Q4_K_M` (plain) | 20.74 GiB | 1449 | 69.92 |
| unsloth `UD-IQ4_XS` | 16.50 GiB | 1362 | 63.67 |
| unsloth `UD-Q4_K_M` (old production file) | 21.10 GiB | 1489 | 59.77 |
| unsloth `MXFP4_MOE` | 20.21 GiB | 1570 | 57.99 |

The `UD-IQ4_XS` file has no MTP (`nextn`) tensors; the other four do.

### qwen3.6 with `draft-mtp` n-max 2, by quant ([`raw/qwen36-mtp-by-quant.txt`](raw/qwen36-mtp-by-quant.txt))

Direct `llama-server` per file, three prompts (code, prose, edit), 400 max tokens, thinking off, `-c 16384 -b 2048 -ub 2048`, one pass.

| file | code | prose | edit | mean | accepted / drafted (code, prose, edit) |
|---|---:|---:|---:|---:|---|
| `Q4_0` | 102.0 | 84.0 | 95.7 | **93.9** | 256/284, 237/322, 119/126 |
| plain `Q4_K_M` | 96.6 | 79.0 | 94.6 | 90.1 | 255/287, 231/334, 119/122 |
| `UD-Q4_K_M` | 89.3 | 74.9 | 89.1 | 84.4 | 252/292, 232/333, 119/122 |

### qwen3.8 27B, speculation ([`raw/qwen38-spec.txt`](raw/qwen38-spec.txt))

Same method, q8_0 KV as in production, UD-Q4_K_M target.

| configuration | code | prose | edit | mean |
|---|---:|---:|---:|---:|
| no draft | 12.7 | 12.8 | 12.8 | 12.8 |
| `draft-mtp` n-max 2 (old production) | 26.9 | 23.6 | 27.7 | 26.1 |
| `draft-dflash2`, z-lab Q8_0 drafter (sha256 `c18e800d…d422f87e`, matches upstream) | 32.5 | 23.3 | 35.4 | **30.4** |

### Router smoke tests after the swaps

One request each through the router (`:8100`), 300 to 350 max tokens, thinking off. Single samples, not benchmarks; included to show the files load and speculation still accepts.

| model | decode t/s | accepted / drafted |
|---|---:|---|
| qwen3.6 `Q4_0` | 105.2 | 72/78 |
| qwen3.8 `Q4_0` + DFlash2 | 35.6 | 256/277 |
| flint `Q4_0` | 108.4 | 227/360 |
| nemotron-lightning `Q4_0` | 91.9 | 168/180 |
| north-mini-code `Q4_0` | 81.7 | no drafter |
| minicpm-v-4.7 `Q4_0` | 73.9 | no drafter |
| gemma4-12b-mtp (new) | 80.9 | 219/318 |
| minicpm5-1b (new) | 201.3 | no drafter |

## Interpretation

Separate from the readings; this is judgment.

- On qwen3.6, file size does not predict decode speed. `UD-IQ4_XS` is the smallest file and third; the nominally similar plain `Q4_K_M` beats the unsloth `UD-Q4_K_M` by 17%. Tensor types matter more than bytes.
- With MTP on, the quant gap shrinks (Q4_0 +11% over UD, against +25% without speculation), and draft acceptance is unchanged.
- DFlash2 beat MTP on qwen3.8 by 16% on mean decode. Prose is flat between them; the gain is in code and edit.

## What was applied

| model | change | basis |
|---|---|---|
| qwen3.6 | `UD-Q4_K_M` -> bartowski `Q4_0` | measured above |
| qwen3.8 | `UD-Q4_K_M` -> unsloth `Q4_0`; `draft-mtp` -> `draft-dflash2` | drafter measured on the old file; `Q4_0` inferred |
| flint, nemotron-lightning, north-mini-code, minicpm-v-4.7 | `UD`/`Q4_K_M` -> `Q4_0` | **inferred** from the qwen3.6 result, research reports only |
| gemma4-12b-mtp, minicpm5-1b | added | smoke-tested |

Kept as they were after research: gemma4 moe/dense/12b (unsloth publishes 3 to 7x lower KL divergence for its UD file than Google's `Q4_0`), gpt-oss, lfm2.5, tiel-coder, holo4, laguna-xs, muse-glimmer, both K2 Horizon, minicpm5-1b.

## Limits and bias audit

- **No quality measurement anywhere.** `Q4_0` is a legacy format with a known quality cost against K-quants. The four `Q4_0` swaps other than qwen3.6 rest on an analogy from one MoE model; they were not benchmarked, and the router smoke tests are single samples. Flint is the default seat. Old files are kept on disk for rollback.
- One box, `-r 2` for `llama-bench`, one pass for speculation. Differences under about 5% are noise.
- The qwen3.6 baseline measured 59.8 here against 62.3 on 17 Nov; only numbers inside one table are comparable.
- The qwen3.8 drafter test used short prompts with thinking off; acceptance on agentic traffic will differ. The DFlash2 + `Q4_0` pair was not run through the spec harness, only through the router smoke test.
- Every configuration was one I proposed; no deliberately bad control was run.
- Research reports used to pick the other swaps are model output from web searches; one external datapoint (llama.cpp discussion 19890, R9700) found Q4_0-heavy mixes won prefill but lost decode, so the pattern is not universal.

## Addendum: qwen3.6 speculation A/B, 2026-11-20 (afternoon)

Target `Qwen_Qwen3.6-35B-A3B-Q4_0.gguf`, production KV (q8_0), same prompts and method as above, two passes per configuration ([`raw/qwen36-spec-ab.txt`](raw/qwen36-spec-ab.txt), [`scripts/run-qwen36-spec.sh`](scripts/run-qwen36-spec.sh)). Drafter: `aminya/Qwen3.6-35B-A3B-DFlash2-GGUF` Q8_0 (sha256 `69bc81f5…`, matches upstream), a third-party GGUF of `incoai/Qwen3.6-35B-A3B-DFlash2`.

| configuration | pass 1 mean t/s | pass 2 mean t/s | vs MTP n-max 2 (p1 / p2) | accepted / drafted |
|---|---:|---:|---|---|
| `draft-mtp` n-max 2 (baseline) | 97.2 | 95.6 | | 79% |
| `draft-mtp` n-max 3 | 99.3 | 99.2 | +2.2% / +3.8% | 75% |
| `draft-mtp` n-max 4 | 94.7 | 99.3 | -2.6% / +3.9% | 66% |
| `draft-mtp` n-max 2 + q8_0 draft KV | 96.0 | 97.8 | -1.3% / +2.4% | 81% |
| `draft-dflash2` | **105.4** | **107.0** | **+8.4% / +12.0%** | 76% |

Applied: `draft-dflash2` (the only variant above the 5% bar on both passes). The MTP variants are inside the noise. Router smoke test afterwards: 127.8 t/s, 257 of 274 drafts accepted (single sample).

Limits: short prompts, thinking off, one box, two passes. The drafter is a conversion of another group's checkpoint, trained against the base weights rather than a `Q4_0` quant. Speculation should be output-preserving; not verified here.
