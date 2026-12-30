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

The speed write-ups (speed-tuning, quant-choice, sd-cache, lfm2.5) say at the top that quality was not measured. roster-tuned also reports a small auto-scored capability battery (n=1 per cell); roster-additions is a function check only.

## How to measure your own

- Read speed from the server's own `timings` (`prompt_per_second`, `predicted_per_second`), not from wall time.
- Method details and traps: [benchmarks](../docs/benchmarks.md#method), [gotchas](../docs/gotchas.md#measurement-traps).
- Minimal read of speed from a running server: `curl -s 127.0.0.1:8100/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"qwen4-q2","messages":[{"role":"user","content":"Write a haiku. nonce 8123"}],"max_tokens":256}' | jq '.timings | {prompt_per_second, predicted_per_second}'` (needs `jq`; through the router `model` is required, so use a section name from your preset; for a direct llama-server drop it and change the port).
