# LFM2.5-24B-A2B

Speed and plumbing of LFM2.5-24B-A2B, and a negative result for its DSpark draft head. Measured 2026-11-11 on llama.cpp b12024, Vulkan RADV. Quality was not measured.

Weights `LFM2.5-24B-A2B-QAD-Q4_0.gguf` (13.58 GB) and the `DSpark-F16` draft (0.66 GB), both sha256-matched to upstream.

## Speed

Through the router, ~5.9k-token prompt:

| model | decode t/s | prefill t/s |
|---|---:|---:|
| lfm2.5 | 99.8 | 2546 |
| gemma4-moe-mtp | 90 | 1341 |
| gpt-oss | 71 | 1551 |
| laguna-xs | 73 | 1182 |

By depth (cold prompt, 600 generated tokens, temperature 0.1):

| context | prefill t/s | decode, no draft | decode, DSpark n=3 | acceptance |
|---:|---:|---:|---:|---:|
| ~1k | 2345 | 93 | | |
| 29k | 2047 | 76.3 | 55.2 | 42% |
| 99k | 1222 | 49.9 | 18.2 | 5.5% |

## DSpark draft head

Nine generations per config (prose, code, whole-file edit; 3 reps each), token-weighted decode t/s:

| config | decode t/s | acceptance | GTT |
|---|---:|---:|---:|
| off | 99.3 / 98.6 / 99.4 (3 servers) | | 16.8 GiB |
| n-max 2 | 97.3 (-2.0%) | 79% | 21.2 GiB |
| n-max 3 | 100.9 (+1.5%) | 72% | 21.1 GiB |
| n-max 5 | 100.4 (+1.1%) | 58% | 21.3 GiB |
| n-max 9 (2 reps) | 0.45-0.8x | 37% | 21.4 GiB |

DSpark is a net loss on this machine: +1 to 2% shallow, 4.3 GiB extra memory, and 28% slower at 29k and 64% slower at 99k, because acceptance collapses with depth while the draft still attends over the full context. An agent session lives at depth. Likely cause, not tested: with 4 of 64 experts active, verifying k tokens touches the union of their experts, so verification is not free the way it is for a dense model.

## ubatch

First request on a fresh server, ~5.9k-token prompt, no draft: ubatch 2048 gave 2681 and 2660 t/s prefill on two servers, 1024 gave 2602 (-3%), 512 gave 2329 (-13%).

## Thinking length

The model decodes fast and thinks long. Nine generations per prompt, no draft:

| prompt | mean completion tokens | empty answers |
|---|---:|---:|
| 250-word prose | 3769 | 1 of 9 |
| code function plus tests | 2978 | 8 of 9 |
| add type hints to a 112-line file | 4000 (cap) | 4 of 9 |

Empty answers are the test's `max_tokens` (3000 or 4000) running out inside the thinking phase; the preset's `reasoning-budget` is 4096, so it never fired. A simple task burns 3 to 4k thinking tokens first, about 30 to 40 s per turn at this speed. Time to a correct answer, not decode t/s, is the open question.

## Plumbing

- `reasoning_effort` accepts all seven values (HTTP 200) and changes nothing: the rendered prompt hash is identical for every value, and output is byte-identical across 11 runs at temperature 0. `enable_thinking: false` is ignored. The only lever on thinking length is `reasoning-budget`.
- Thinking arrives in `reasoning_content`, the answer in `content`. Pythonic tool calls parse into OpenAI `tool_calls`, including a second turn with string `arguments` in history, and streaming reassembly.
- Prompt cache works across turns (3019-token conversation: second turn `prompt_n` 23, `cache_n` 3015).
- Load 2 to 9 s with weights in page cache; resident 16.8 GiB without the draft, 21.2 GiB with.

## Measurement traps seen here

- The first config run in a cold process read 1044 t/s prefill and 58 t/s decode: that is Vulkan shader compilation, not the model. Interleave configs and repeat the baseline at the end.
- A bench label "d32k" was a 7.3k-token file, and re-sending it after a prefix-sharing request partly hit the prompt cache. Depth tables here use real 32k and 110k-token files with a unique nonce per prompt.
