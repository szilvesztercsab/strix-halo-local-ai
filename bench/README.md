# bench

*Experiments are point-in-time snapshots and are not re-run automatically.*

Experiment write-ups and one utility script behind the numbers in [docs/benchmarks.md](../docs/benchmarks.md). Everything was measured on one machine (Ryzen AI Max+ 395, 128 GB) with llama.cpp and Vulkan.

```mermaid
flowchart LR
    G["ggufcheck.py: inspect a GGUF"] --> W["Dated write-up per experiment"]
    W --> B["docs/benchmarks.md: the numbers"]
```

## Script

[`ggufcheck.py`](ggufcheck.py) prints the tensor dtype histogram and the embedding, output and MTP (`nextn`) tensors of a GGUF, from a local path or a URL, reading only the header. Use it before downloading a large file. Stdlib only; `python3 ggufcheck.py <path-or-url>`.

## Write-ups

Each directory holds one dated write-up. They state their own method, build and limits, and separate readings from judgment.

| write-up | topic |
|---|---|
| [2026-09-30-qwen38-mtp](2026-09-30-qwen38-mtp/README.md) | MTP speculation, per-model draft length, dense versus MoE |
| [2026-11-11-roster-tuned](2026-11-11-roster-tuned/RESULTS.md) | decode and prefill at shallow, 28k and 100k context; the `top-k = 0` slowdown |
| [2026-11-11-lfm2.5](2026-11-11-lfm2.5/RESULTS.md) | a fast model that thinks long; a draft head that loses at depth |
| [2026-11-11-roster-additions](2026-11-11-roster-additions/SMOKE.md) | function smoke test of four added models (no speed or quality) |
| [2026-11-17-speed-tuning](2026-11-17-speed-tuning/RESULTS.md) | ubatch size, KV cache type, drafters |
| [2026-11-17-sd-cache](2026-11-17-sd-cache/RESULTS.md) | image generation: step cache, FLUX.2 klein |
| [2026-11-20-quant-choice](2026-11-20-quant-choice/RESULTS.md) | quant versus speed, DFlash2 versus MTP |
| [2026-12-30-roster-depth](2026-12-30-roster-depth/RESULTS.md) | all 24 presets: first request, shallow, 2k, 28k and 100k |
| [2026-12-31-qwen4-q4](2026-12-31-qwen4-q4/RESULTS.md) | Qwen4 moved from Q2_K to UD-Q4_K_XL: sweep and drafter tuning |
| [2026-12-31-tiny](2026-12-31-tiny/RESULTS.md) | the tiny seat: speed, tool calls and vision for LFM3 and MiniCPM5 |
| [2026-12-31-muse-speed](2026-12-31-muse-speed/RESULTS.md) | Muse Glimmer 1.5: drafter quant and draft length, ubatch, KV type, 3-bit quant |
| [2026-12-31-nanbeige](2026-12-31-nanbeige/RESULTS.md) | Nanbeige4.3-3B speed trial; not adopted |

The speed write-ups (speed-tuning, quant-choice, sd-cache, lfm2.5-24b) say at the top that quality was not measured. roster-tuned also reports a small auto-scored capability battery (n=1 per cell); roster-additions is a function check only.

## Model names

Write-ups dated 2026-12-30 or earlier use the old preset names. They were renamed on 2026-12-31:

| old | new |
|---|---|
| `qwen3.6` | `qwen3.6-35b` |
| `qwen3.6-q3kxl` | `qwen3.6-35b-q3` |
| `qwen4-q2` | `qwen4-35b` |
| `qwen4-heretic-dangerous` | `qwen4-35b-heretic` |
| `qwen3.8-iq2xxs` | `qwen3.8-27b` |
| `muse-glimmer-1.5` | `muse-glimmer-1.5-30b` |
| `tiel-coder` | `tiel-coder-35b` |
| `gemma4-moe-mtp` | `gemma4-26b` |
| `gemma4-dense-mtp` | `gemma4-31b` |
| `gemma4-12b-mtp` | `gemma4-12b` |
| `lfm2.5` | `lfm2.5-24b` |
| `minicpm-v-4.7` | `minicpm-v-4.7-35b` |
| `gpt-oss` | `gpt-oss-20b` |
| `laguna-xs` | `laguna-xs-2.1-33b` |
| `holo4` | `holo4-35b` |
| `north-mini-code` | `north-mini-code-1.0-30b` |
| `nemotron-lightning` | `nemotron-3.5-lightning-30b` |
| `k2-horizon` | `k2-horizon-36b` |
| `k2-horizon-q2` | `k2-horizon-36b-q2` |
| `flint-v1.1` | `flint-1.1-40b` |
| `qwen3.8-9b-heretic-dangerous` | `qwen3.8-9b-heretic` |

## How to measure your own

- Read speed from the server's own `timings` (`prompt_per_second`, `predicted_per_second`), not from wall time.
- Method details and traps: [benchmarks](../docs/benchmarks.md#method), [gotchas](../docs/gotchas.md#measurement-traps).
- Minimal read of speed from a running server: `curl -s 127.0.0.1:8100/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"qwen4-35b","messages":[{"role":"user","content":"Write a haiku. nonce 8123"}],"max_tokens":256}' | jq '.timings | {prompt_per_second, predicted_per_second}'` (needs `jq`; through the router `model` is required, so use a section name from your preset; for a direct llama-server drop it and change the port).
