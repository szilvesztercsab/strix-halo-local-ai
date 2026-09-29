# FLM fleet sweep — which model deserves the NPU seat

**2026-09-29 · FastFlowLM 1.0.6 · Ryzen AI Max+ 395 (Strix Halo, XDNA2)**

20 models measured under one harness: 17 full-protocol candidates plus 3 flash
builds on a restricted protocol. Raw per-model JSON in `run/`, harness in
`scripts/`, formatted table in `run/RESULTS.txt`.

Reproduce the table:

    FLEET_DIR=run FLM_CATALOG=run/flm-catalog-1.0.6.json python3 scripts/report2.py

## Verdict

`gemma4-it:e2b` keeps the seat. It is not the highest-scoring model — `e4b` and
`qwen3.6-moe:35b-a3b` both reached 30/30 — but it is the only one that is
simultaneously fast, small and good enough, and the two models that beat it do
so by a single point that cannot be defended at n=1.

| | footprint | decode | prefill @6k | TTFT | score |
|---|---|---|---|---|---|
| **gemma4-it:e2b** | 6.0 GB | **25.35 tok/s** | **966** | **0.82 s** | 29/30 |
| gemma4-it:e4b | 9.1 GB | 13.77 | 609 | 1.17 s | 30/30 |
| qwen3.6-moe:35b-a3b | 22.1 GB | 17.12 | 230 | 3.35 s | 30/30 |
| gemma4-it:12b | 9.4 GB | 6.83 | 328 | 1.53 s | 28/30 |

Buying that one point costs 1.8x the decode latency and 3 GB (`e4b`), or 1.5x
the latency and 16 GB (`qwen3.6-moe`).

## Findings

### The bigger gemma is dominated on every axis

`gemma4-it:12b` is the slowest, the largest and the lowest-scoring of the three
gemma4 sizes. It also failed the tool round-trip: handed a tool result of `32`,
it answered "This machine has 8 CPU cores". `e2b` and `e4b` each passed the same
case 5/5 on repeat.

### Flash builds optimise prefill only, and only at very short prompts

The 1.0.6 flash variants reuse the same weights through a faster prompt-ingest
kernel. Their advertised figures reproduce exactly — and are prefill, not decode.

| prompt tokens | `gemma4-it:e2b` | `gemma4e-flash:e2b` | advantage |
|---|---|---|---|
| 146 | 174.7 | 421.3 | 2.4x |
| 524 | 450.5 | 594.6 | 1.32x |
| 882 | 656.9 | 674.8 | 1.03x |

Decode is unchanged (25.35 vs 25.12). The gain is gone by ~900 tokens, which is
where a real title prompt sits. Flash also drops the `tool-calling` label, is
single-turn only, and caps at 1k context — so it cannot hold a general seat.

### Reasoning-tuned models are the wrong shape for a small-model seat

Every reasoning-tuned model finished in the bottom five. Sorted by output cost:

| model | output tokens | truncations | score |
|---|---|---|---|
| nanbeige4.1:3b | 24,108 | 4 | 6/30 |
| lfm2.5-tk:1.2b | 21,697 | 0 | 8/30 |
| deepseek-r1-0528:8b | 15,126 | 12 | 13/30 |
| gpt-oss:20b | 11,355 | 9 | 15/30 |
| **gemma4-it:e2b** | **2,393** | **0** | **29/30** |

For short-output duty — titles, tool calls, format compliance — deliberation is
pure overhead. Note the caveat under *Known biases*: token caps contributed to
this result and the conclusion is about fitness for this seat, not model quality.

### Tool calling is the cliff, and it tracks the catalogue label

Eleven of twenty models scored 1/4 or worse on tool calling, and that set
matches the absence of a `tool-calling` label in FLM's catalogue exactly. Models
that do tool-calling fine upstream (`llama3.2:3b`, `phi4-mini-it:4b`) score 1/4
here. That column measures FLM's template support, not model capability.

### Embeddings co-reside on the NPU for free

`flm serve <chat-model> --embed 1` loads `embed-gemma:300m` alongside the seat
model. Measured interleave:

| | |
|---|---|
| chat before embed | 1.443 s @ 25.62 tok/s |
| chat after single embed | 1.450 s @ 25.68 tok/s |
| chat after batch-8 embed | 1.462 s @ 25.62 tok/s |
| RSS across the test | 3.64 -> 3.67 GiB |
| single embed | 0.177 s, 768 dims |
| batch of 8 | 1.388 s (0.174 s/item — sequential, batching gains nothing) |

No swap, no eviction, no reload penalty. Do **not** put an embedding model in
`llama-router/models.ini`: with `--models-max 1 --models-autoload` every call
would evict the resident roster model.

### Deep context is real but slow at the far end

`gemma4-it:e2b` recovers a planted needle at 27k tokens, but pays 39.1 s to
first token there. Practical interactive envelope is the first 6–12k.

| depth | prompt_n | prefill | decode | TTFT | needle |
|---|---|---|---|---|---|
| 12k | 11,911 | 909.7 | 16.47 | 13.1 s | found |
| 28k | 26,939 | 689.6 | 11.61 | 39.1 s | found |

### The roster sampling preset is safe for e2b

Re-run at the live client preset `t1.0 / top_p 0.95 / top_k 64`:
`e2b` 24/24 (identical to `t0.3/k20`), `e4b` 23/24. The sampling cliff that
destroyed the 12B fine-tune on 2026-09-29 was a property of that fine-tune, not
of the preset or of gemma4.

### The strongest challenger the sweep surfaced

`qwen3.5:2b` — 24/30 in **3.1 GB at 28.83 tok/s**, prefill 1410, TTFT 0.44 s.
Faster than `e2b` on every timing axis at half the footprint. Its lost points are
concentrated in `pyfunc` (1/3) and `xform` (0/1) — general coding gates that no
seat model will ever exercise. On seat duty it is close to intact: titles 5/6,
tools 3/4, bash 3/3, recall 2/2, chain 3/3. This is the result most likely to be
obscured by the biases below.

### The NPU keeps 75% of its throughput while the iGPU is saturated

This is the measurement the seat's premise rests on: both engines share the same
LPDDR5X, so "free parallel capacity" had to be proven rather than assumed.
`scripts/concur.py`, `gemma4-it:e2b` on the NPU against `tiel-coder` saturating
the iGPU through the router:

| NPU decode | tok/s |
|---|---|
| iGPU idle | 25.21 / 25.15 / 25.12 -> **25.16** |
| iGPU saturated | 19.03 / 18.95 / 18.35 -> **18.78** |
| retention | **74.6%** |

A 25% bandwidth tax, not a collapse. ~18.8 tok/s of genuinely parallel capacity
that costs the roster no evictions, which is what justifies the seat.

**Gap: the symmetric test was not run.** This measures the NPU's loss under iGPU
load, not the iGPU's loss under NPU load. `igpu_reqs_done: 4` was recorded with
no idle baseline, so it proves nothing. If the seat quietly costs `tiel-coder`
10% on every long generation the arithmetic changes.

### Vision and audio both work; neither is fully wired

| | result |
|---|---|
| vision | works — `image_url` data-URI on `/v1/chat/completions`, accurate description of a 448px image |
| audio | works — `/v1/audio/transcriptions` with `--asr 1` + `whisper-v3:turbo`, correct transcription of a known phrase |
| `--asr 1` | **breaks the chat model** — see below |

The first vision probe reported a false negative: it sent a 4.5 MB PNG (~6 MB of
base64) and the harness surfaced the resulting `KeyError: 'choices'` instead of
the server's response body, hiding an oversized-payload failure as a missing
capability. Resized to 448px it works first try. `--img-pre-resize` governs FLM's
own downscale of an image it *accepts*; it does not rescue an oversized request
body, so clients must resize before sending.

**`--asr 1` is mutually exclusive with the chat model on this box.** A/B on the
bench port, same model, one flag apart:

| serve flags | text chat | vision | asr |
|---|---|---|---|
| `--embed 1 --asr 1` | `{"error":"Failed to load gemma4-it:e2b model!"}` | same error | works |
| `--embed 1` | OK | OK | correctly absent |

With `--asr 1` the process starts, `/v1/models` returns 200 and systemd reports
the unit `active`, but every chat request fails to load the model. A readiness
check that only polls `/v1/models` will call this healthy. **Assert a real chat
completion, not just a listening socket.** Whisper and the chat model cannot
co-reside, and the NPU's exclusivity forbids a second `flm serve` for audio, so
NPU transcription is an either/or with the seat. `--asr 1` is deliberately NOT
in `flm.service`.

Declared capability by client, at time of writing:

| client | vision declared |
|---|---|
| OpenWebUI | yes (`capabilities.vision: true`) |
| opencode | no — no `attachment` or `modalities` key on the flm model |
| omp | no — `"input": ["text"]` |

## Known biases in this benchmark

Recorded so the numbers are not over-trusted later.

1. **The gate was built while watching `e2b`.** The harness was smoke-tested
   against `gemma4-it:e2b` twice before any other model ran; it scored 19/19, so
   a harder tier was added and tuned until `e2b` sat at 29/30. No other model was
   used for calibration.
2. **n=1.** No seeds, no repeats, no variance. Gaps of 1–2 points are inside
   noise. Repeats were only run after a surprising *failure*, never a success.
3. **The task mix mirrors the incumbent's current job.** Titles are 6 of 30
   points because `e2b` is opencode's `small_model`. There is no long-form
   coherence gate, no multi-turn conversation gate, and no vision or audio gate —
   the last being the capability the gemma4 family uniquely has.
4. **`tools` measures FLM integration, not model ability** (see above).
5. **Token caps (600–1800) penalise reasoning models** which then truncate.
   Truncations are recorded, but lost points are still lost.
6. **Checkers encode gemma's output conventions.** The 12B was scored 0 for
   answering "show me /etc/hostname" with `run_bash{"cmd":"cat /etc/hostname"}`
   instead of `read_file` — a defensible substitution.
7. **One uniform sampling preset** (`t0.3/k20`) for all models, which is not what
   several of them recommend for themselves.
8. **Host RSS is meaningless here.** It reads 2.75 GiB for a 9.4 GB model because
   NPU-side allocation is not visible in `/proc`. Footprint figures come from the
   FLM catalogue; the `rss` column is host-side only.

### Harness defect, unfixed at time of run

`gate_pyfunc` runs candidates with `subprocess.run(..., timeout=30)`. A generated
function that never terminates raises `TimeoutExpired`, which escapes the
per-task loop and is caught by the gate-level handler, zeroing all 3 points
instead of the one task. Hit `qwen3.5:0.8b` once (it emitted an infinite loop for
`dedupe_keep_order`), so its 19/30 is a floor; true value 19–21. Not patched
mid-sweep because changing the scorer between models would have made the 20 runs
non-comparable. Fix before the next run: catch `TimeoutExpired` per task.

## De-biasing runs not yet done

1. `e2b` vs `qwen3.5:2b` vs `e4b`, 3 runs each with different seeds, for error bars.
2. Re-weight to seat duty only (titles, tools, format, chain); drop `pyfunc`/`xform`.
3. Held-out task set written without looking at any model's output.
4. Reasoning models at a 4k token budget — does `gpt-oss` climb?
5. Vision/audio as a pass/fail capability column.
6. The symmetric contention test: iGPU throughput with and without NPU load.

## Method

- One isolated `flm serve <model> --pmode turbo --port 52626` per model, killed
  between runs so RAM is reclaimed. `flm.service` stopped throughout: the NPU is
  exclusive and a second `flm serve` fails with
  `DRM_IOCTL_AMDXDNA_CREATE_HWCTX IOCTL failed (err=-22)`.
- Sampling fixed at `temperature 0.3 / top_p 0.95 / top_k 20` for every model.
- Speed figures come from FLM's own `usage` block
  (`prefill_speed_tps`, `decoding_speed_tps`, `prefill_duration_ttft`), not
  wall-clock timing.
- Candidate set: newest per family from the 1.0.6 catalogue. Excluded as
  non-generalist: `embed-gemma:300m` (embeddings), `whisper-v3:turbo` (ASR),
  `medgemma1.5:4b` (medical), `translategemma:4b` / `lfm2-trans:2.6b` /
  `hy-mt2:1.8b` (translation), `gpt-oss-sg:20b` (safeguard variant of a model
  already tested).
- Scores: title 6, instruct 4, tools 4, bash 3, summ 2, recall 2, xform 1,
  python 3, chain 3, stream 2 = 30. Flash builds omit summ/recall/chain (they
  need multi-turn or >1k context) and score out of 23.

An earlier partial sweep on FLM 1.0.4 was discarded: 1.0.6 fixes a bug where
truncated tool calls reported `finish_reason: "tool_calls"` instead of
`"length"`, which makes tool scores across the two versions incomparable.
