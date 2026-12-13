# Benchmarks

What was measured on this machine, how, what the numbers are, and which measurement mistakes to avoid. One machine (Ryzen AI Max+ 395, 128 GB), one owner, llama.cpp with Vulkan (RADV); nothing here is a general ranking.

Live build: llama.cpp b13146 (verified 2026-12-13). Almost every llama.cpp number below was measured earlier, on b12024 or b12378 (the MTP draft-length write-up did not record its build); each row and bullet carries its own date and build.

## Results

MoE models decode at 60-100 t/s at shallow context and lose 31-51% by 100k; dense models run at 13-33 t/s. Numbers are tokens per second; a blank cell was not measured.

Conditions for every row: router (`--models-max 1`), each model with its own speculation setup, measured 2026-11-11 on llama.cpp b12024, Vulkan RADV, thinking per model. Source: [roster-tuned](../bench/2026-11-11-roster-tuned/RESULTS.md).

- Decode is tokens generated per second; prefill is prompt tokens read per second.
- "MTP n-max N": the model's multi-token-prediction head drafts up to N tokens per step. "No MTP head" and "no draft": no speculation. `top-k 40`: sampling setting used for that model.
- Hard battery: 8 reasoning probes, three models only (see Method).
- The qwen3.6 row is the quant live on 2026-11-11, before the later Q4_0 swap.

| model | decode shallow | decode 28k | decode 100k | prefill 28k / 100k | hard battery (accuracy; tokens per correct answer) | setup at measurement |
|---|---:|---:|---:|---|---|---|
| lfm2.5 | 100.9 | 78.2 | 51.4 | | | no draft |
| gemma4-moe-mtp | 89.9 | 66.7 | 44.2 | 1139 / 598 | 100%; 3240 | MTP n-max 2 |
| qwen3.6 | 80.3 | 67.6 | 50.4 | 974 / 561 | 100%; 2867 | MTP n-max 2 |
| gpt-oss | 72.5 | 57.9 | 39.9 | | | `top-k 40` |
| nemotron-lightning | 71.6 | 60.4 | 58.6 | | | MTP n-max 1 |
| holo4 | 70.4 | 57.8 | 41.4 | | | no MTP head |
| north-mini-code | 64.6 | 49.9 | 35.4 | | | `top-k 40` |
| tiel-coder | 64.5 | 55.3 | 44.3 | 958 / 558 | 100%; 450 | MTP n-max 1 |
| laguna-xs | 63.8 | 50.3 | 36.3 | | | no draft |
| minicpm-v-4.7 | 62.4 | 50.0 | 37.4 | | | no draft |
| gemma4-dense-mtp | 32.8 | 22.5 | 12.6 | | | MTP n-max 4 |
| qwen3.8 (27B dense) | 24.8 | 21.2 | 16.4 | | | MTP n-max 2 |
| muse-glimmer | 13.8 | 13.5 | 12.7 | | | no draft |

```mermaid
xychart-beta horizontal
  title "Decode, shallow context (t/s)"
  x-axis ["lfm2.5", "gemma4-moe", "qwen3.6", "gpt-oss", "nemotron", "holo4", "north-mini", "tiel", "laguna", "minicpm-v", "gemma4-dense", "qwen3.8", "muse"]
  y-axis "t/s" 0 --> 110
  bar [100.9, 89.9, 80.3, 72.5, 71.6, 70.4, 64.6, 64.5, 63.8, 62.4, 32.8, 24.8, 13.8]
```

Reading the table:

- Decode is bandwidth-bound: the ceiling is memory bandwidth (about 212 GB/s measured, 83% of the 256 GB/s spec) divided by bytes read per token. Prefill is compute-bound and does not follow this rule.
- Dense models read the whole file per token (a dense ~17 GB file gives ~12 t/s); MoE models read only the active experts (implied 16-26% of file size here), so a 3B-active MoE is several times faster than a dense model of the same size.
- From shallow to 100k the MoEs lose 31-51%; nemotron-lightning (the exception) loses 18%. Dense models are the slow tail: gemma4-dense-mtp decodes 12.6 t/s and prefills 138 t/s at 100k, about 12 minutes for 100k tokens.
- The lead of gemma4-moe-mtp is a shallow-depth effect; at 100k it ties tiel-coder. Agent sessions live at 20-100k.
- The hard battery ran only on the three finalists, n=1 per cell, so one probe moves a score by 17-20 points. All three were 100% accurate; on the separate intelligence score qwen3.6 and tiel-coder reached 83% and gemma4-moe-mtp 100%. Tokens per correct answer differ (tiel-coder 450 against about 3000), but they come from `usage`, were not checked against transcripts, and thinking settings differ per model: read it as a hint, not an efficiency ranking.
- Two coder tasks through pi, omp and opencode took qwen3.6 27 / 42 / 31 s, tiel-coder 29 / 59 / 31 s and gemma4-moe-mtp 64 / 72 / 62 s wall.

Newer readings. Not comparable with the table above unless stated; each carries its own build and conditions:

- qwen3.6, Q4_0 with DFlash2 drafter and q8_0 KV: 105.4 and 107.0 t/s mean decode on short prompts (2026-11-20, b12378, direct server, two passes), against 95.6-97.2 for MTP n-max 2 on the same file. Not comparable with the table, which used longer prompts through the router. A depth sweep of this configuration was not run.
- qwen3.6 quant, depth 0, `llama-bench` decode: Q4_0 74.45, plain Q4_K_M 69.92, UD-IQ4_XS 63.67, UD-Q4_K_M 59.77, MXFP4_MOE 57.99 (2026-11-20, b12378). Speed only. [Details](../bench/2026-11-20-quant-choice/RESULTS.md).
- flint with its drafter, n-max 3: 85.9 mean decode (2026-11-17, b12378, direct server, short prompts). [Details](../bench/2026-11-17-speed-tuning/RESULTS.md).
- Draft length is per model: gemma4-dense-mtp best at n-max 4 (n2 loses about 20% of the gain), gemma4-moe-mtp and qwen3.8 at 2. [Details](../bench/2026-09-30-qwen38-mtp/README.md).
- A draft head can lose at depth: LFM2.5's DSpark draft head (its speculative-decoding drafter) gave +1-2% shallow and -64% at 99k. [Details](../bench/2026-11-11-lfm2.5/RESULTS.md).
- ubatch 2048 gives 4.5-7% more prefill than 1024 with no decode cost (qwen3.6, tiel-coder; 2026-11-17, b12378). q8_0 KV gives +9% to +13% decode at 64k depth, none at depth 0 (qwen3.8, qwen3.6; no MTP; quality not measured).

Image generation (not an LLM; stable-diffusion.cpp master_1043_3be2378, 2026-11-17, 768x768): FLUX.1-dev Q8 64.4 s for 20 steps, 36-39 s with `--cache-mode spectrum`; FLUX.2 klein 4B Q8 7.9-8.4 s for 4 steps. [Details](../bench/2026-11-17-sd-cache/RESULTS.md).

## 🧪 Method

```mermaid
flowchart LR
  A["Unique nonce prompt"] --> B["Server timings"] --> C["Check cache_n, prompt_tokens"] --> D["Mean of 4 runs"]
```

**Speed probes.** Decode and prefill rates come from the server's own `timings` in each response, not from wall time. Each prompt carries a unique nonce and `cache_n` is checked, so the prompt cache cannot flatter a repeat run; depth is the real `prompt_tokens` (27-29k and 93-99k for the "28k" and "100k" cells). One model is resident, other GPU services are stopped, and cells are the mean of 4 runs. Kernel-level questions (ubatch, KV type, quant) use `llama-bench -fa 1 -ngl 999`; speculation uses a direct `llama-server` on a spare port with three short prompts (code, prose, edit). Speculation is only believed after `spec_decode_num_drafts_total` in `/metrics` is non-zero.

**Intelligence probes.** Auto-scored questions with answer keys held in code. A first round of 8 probes ceilinged at 100% for every model; a second "hard battery" of 8 (aliasing, MoE rate algebra, a port puzzle, a memory-budget calculation, a long-context multi-hop lookup, a strict output format, an averaging trap, a state trace) separates models better. Every checker is dry-run against a correct and a wrong answer in the real output shape before a model sees it.

**Agentic task.** A harness (pi) runs a task that inventories seven machines over SSH; the report is scored per host against ground truth collected by hand (CPU, cores, RAM, OS: 28 cells). Metrics are accuracy, tool calls, errors, wall time, and whether claims are grounded in tool output. Cells are mostly n=1. The task and its host fleet are private, so it cannot be reproduced from this repository.

**Long-context sessions.** A needle recall over a ~110k-token haystack, a retention check, and real agent sessions at 20-100k context. Prefill and decode at 28k and 100k come from the speed probes above.

Write-ups with the full method per experiment: [bench/README.md](../bench/README.md).

## ⚠️ Measurement traps

These each produced a wrong conclusion in this project at least once.

- **Scorer faults.** String-shape scoring graded format, not meaning: first line containing a hostname, a kernel string donating digits to the number pool, Unicode multiplication signs, physical against logical cores. 26% of 42 cells were mis-scored, mostly undercounts; a fabricated report scored 8/28 and then 5/28 after the fix (private fleet, scorer not kept: anecdote, not checkable). Give a scorer its own regression set: known-good and known-fabricated outputs in the real format.
- **Uncalibrated sampling.** A 12B fine-tune at temperature 1.0 / top-k 64 failed `bash -n` on 0 of 3 samples and passed 3 of 3 at 0.3 / 20. `top-k = 0` from a vendor card cost about 25% decode on three models. Sweep sampling before calling a model broken or slow.
- **A benchmark tuned to the incumbent.** A gate built around the default model crowns it. Unequal handicaps (q8_0 KV, ubatch, reasoning budget on some models only) make a ranking dishonest; normalise what you own, keep what the model maker publishes. Re-run the incumbent the same day as any challenger.
- **A 100% tie means the test is too easy.** Round-1 probes, coder and agentic fixtures all scored 100%; they stopped separating models. Add probes that can fail; a rank 1 in a tied column means "not distinguishable".
- **The gate cannot see 100k+ context.** The agentic gate runs at about 20k context. One model dropped a remote-shell wrapper from its commands eight times in 13 minutes at 128-146k context while it had been clean up to 75k. A model passing the gate can still fail deep.
- **Depth labels and cold starts.** A probe labelled 32k was 7.3k real tokens and partly hit the prompt cache; the first request in a fresh process read 1044 t/s prefill (shader compilation). Check `prompt_tokens`, interleave configs, repeat the baseline. See also [gotchas](gotchas.md#measurement-traps).
- **Silent no-ops.** `--spec-type` defaults to `none`, so a draft model or MTP head does nothing and logs nothing; `reasoning_effort` is inert on several templates (lfm2.5, flint, minicpm-v-4.7, north-mini-code; for the last, only the top-level field is inert, send it via `chat_template_kwargs`). Prove the setting changed the output.
- **Cheap tokens/s are not tasks/s.** Verbosity decides agent cost, because every output token becomes next-turn prefill; the metric that matters is wall time to a correct answer.
- **Run-to-run spread.** Under about 5% at one or two repetitions is noise; the same qwen3.6 file read 59.8 and 62.3 t/s on two days with a different power setting.

Operator-side lessons from the same runs: [operator-lessons.md](operator-lessons.md).

## Coverage and next steps

Benchmarking is ongoing. The gaps below are the current to-do list, not permanent omissions; this page is rewritten as each one is closed.

- **qwen4-q2** (Qwen4-35B-A3B, Q2_K, MTP, the current trial default). Only a smoke test on b13146: 86.3 t/s decode and 62.7% draft acceptance (126 of 201) on one short prompt. Two read-only OpenCode observations: long-context use at about 14-58k context ran roughly 50-65 t/s decode, derived from request timestamps (2026-12-05); and one repo-audit session at about 58k context made 47 tool calls with 3 errors and no retry loops (2026-12-13). Neither is a benchmark. No depth sweep, no hard battery, and no quality evaluation at Q2.
- **Quality of every quant swap.** The Q4_0 files other than qwen3.6 were chosen by analogy from one model's speed result; Q4_0 has a known quality cost against K-quants, and none of this was measured. Same for q8_0 KV, `preserve_thinking`, and drafters (speculation should not change output; not verified).
- **q8_0 KV together with MTP at long context.** The cause of an upstream device-lost report is not established; the live roster runs the combination and no dedicated test was written down. See [gotchas](gotchas.md#q8_0-kv-cache-with-speculative-decoding).
- **Models without depth or capability numbers:** gemma4-12b-mtp, minicpm5-1b, holo4, minicpm-v-4.7, north-mini-code and nemotron-lightning beyond the table (function smoke only for the last four), K2 Horizon (three variants), flint's capability, qwen3.6-q3kxl, qwen3.8-iq2xxs. Depth numbers for qwen3.6, tiel-coder and laguna-xs predate q8_0 KV, drafter and quant changes.
- **Judged quality** (helpfulness, planning, writing, research): not scored.
- **Anything on b13146** except the qwen4-q2 smoke test. No roster-wide re-sweep after the llama.cpp or kernel updates.
- **Concurrency.** Every number is single-slot and sequential.
- **Other hardware.** One machine; nothing here transfers by assumption.
