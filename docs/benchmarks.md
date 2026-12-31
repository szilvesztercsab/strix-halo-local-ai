# Benchmarks

One machine (Ryzen AI Max+ 395, 128 GB), one owner, llama.cpp with Vulkan (RADV); nothing here is a general ranking.

Live build: llama.cpp b13146 (verified 2026-12-13). Almost every llama.cpp number below was measured earlier, on b12024 or b12378 (the MTP draft-length write-up did not record its build); each row and bullet carries its own date and build.

## Results

MoE models decode at 60-100 t/s at shallow context and lose 31-51% by 100k; dense models run at 13-33 t/s. Numbers are tokens per second; a blank cell was not measured.

Conditions for every row: router (`--models-max 1`), each model with its own speculation setup, measured 2026-11-11 on llama.cpp b12024, Vulkan RADV, thinking per model. Source: [roster-tuned](../bench/2026-11-11-roster-tuned/RESULTS.md).

- "MTP n-max N": the model's multi-token-prediction head drafts up to N tokens per step. "No MTP head" and "no draft": no speculation. `top-k 40`: sampling setting used for that model.
- Hard battery: 8 reasoning probes on four finalists (see Method); laguna-xs-2.1-33b is in the bullet below the chart.
- The qwen3.8 row is an earlier 27B dense quant, not the `qwen3.8-27b` roster entry. Rows for qwen3.6-35b, nemotron-3.5-lightning-30b, north-mini-code-1.0-30b and minicpm-v-4.7-35b were measured on other quants (K-quants) than the Q4_0 files the router now serves; they describe the pre-swap files.

| model | decode shallow | decode 28k | decode 100k | prefill 28k / 100k | hard battery (accuracy; tokens per correct answer) | setup at measurement |
|---|---:|---:|---:|---|---|---|
| lfm2.5-24b | 100.9 | 78.2 | 51.4 | | | no draft |
| gemma4-26b | 89.9 | 66.7 | 44.2 | 1139 / 598 | 100%; 3240 | MTP n-max 2 |
| qwen3.6-35b | 80.3 | 67.6 | 50.4 | 974 / 561 | 100%; 2867 | MTP n-max 2 |
| gpt-oss-20b | 72.5 | 57.9 | 39.9 | | | `top-k 40` |
| nemotron-3.5-lightning-30b | 71.6 | 60.4 | 58.6 | | | MTP n-max 1 |
| holo4-35b | 70.4 | 57.8 | 41.4 | | | no MTP head |
| north-mini-code-1.0-30b | 64.6 | 49.9 | 35.4 | | | `top-k 40` |
| tiel-coder-35b | 64.5 | 55.3 | 44.3 | 958 / 558 | 100%; 450 | MTP n-max 1 |
| laguna-xs-2.1-33b | 63.8 | 50.3 | 36.3 | | | no draft |
| minicpm-v-4.7-35b | 62.4 | 50.0 | 37.4 | | | no draft |
| gemma4-31b | 32.8 | 22.5 | 12.6 | | | MTP n-max 4 |
| qwen3.8 (27B dense, earlier quant) | 24.8 | 21.2 | 16.4 | | | MTP n-max 2 |
| muse-glimmer | 13.8 | 13.5 | 12.7 | | | no draft |

```mermaid
xychart-beta horizontal
  title "Decode, shallow context (t/s)"
  x-axis ["lfm2.5-24b", "gemma4-moe", "qwen3.6-35b", "gpt-oss-20b", "nemotron", "holo4-35b", "north-mini", "tiel", "laguna", "minicpm-v", "gemma4-dense", "qwen3.8", "muse"]
  y-axis "t/s" 0 --> 110
  bar [100.9, 89.9, 80.3, 72.5, 71.6, 70.4, 64.6, 64.5, 63.8, 62.4, 32.8, 24.8, 13.8]
```

Reading the table:

- Decode is bandwidth-bound: the ceiling is memory bandwidth (about 212 GB/s measured, 83% of the 256 GB/s spec) divided by bytes read per token. Prefill is compute-bound and does not follow this rule.
- Dense models read the whole file per token (a dense ~17 GB file gives ~12 t/s); MoE models read only the active experts (roughly 15-25% of file size in an earlier 2026-09 four-model sweep and in this table; MTP rows read low because speculation emits more than one token per pass), so a 3B-active MoE is several times faster than a dense model of the same size.
- From shallow to 100k the MoEs lose 31-51%; nemotron-3.5-lightning-30b (the exception) loses 18%. Dense models are the slow tail: gemma4-31b decodes 12.6 t/s and prefills 138 t/s at 100k, about 12 minutes for 100k tokens.
- The lead of gemma4-26b is a shallow-depth effect; at 100k it ties tiel-coder-35b. Agent sessions live at 20-100k.
- The hard battery ran on four finalists, n=1 per cell, with unequal probe counts per model (6 to 38 in the run), so one probe moves a score by 17-20 points. qwen3.6-35b, tiel-coder-35b and gemma4-26b were 100% accurate (intelligence score 83%, 83%, 100%); laguna-xs-2.1-33b scored 60% accuracy (80% intelligence, 3451 tokens per correct answer).
- Tokens per correct answer (tiel-coder-35b 450 against about 3000) is a hint, not an efficiency ranking: it comes from `usage`, was not checked against transcripts, and thinking settings differ per model. gemma4-26b is known to under-report thinking in `usage` (see [operator-lessons](operator-lessons.md)), so its 3240 is a lower bound.

A re-sweep of all 24 presets on b13732 (first request after load, shallow, 2k, 28k, 100k) is in [roster-depth](../bench/2026-12-30-roster-depth/RESULTS.md). It supersedes the speeds in the table above, which has not been rewritten. `qwen4-35b` has since changed quant; its current numbers are in [qwen4-q4](../bench/2026-12-31-qwen4-q4/RESULTS.md).

Newer readings. Not comparable with the table above unless stated; each carries its own build and conditions:

- qwen3.6-35b, Q4_0 with DFlash2 drafter and q8_0 KV: 105.4 and 107.0 t/s mean decode on short prompts (2026-11-20, b12378, direct server, two passes), against 95.6-97.2 for MTP n-max 2 on the same file. Not comparable with the table, which used longer prompts through the router. A depth sweep of this configuration was not run.
- qwen3.6-35b quant, depth 0, `llama-bench` decode: Q4_0 74.45, plain Q4_K_M 69.92, UD-IQ4_XS 63.67, UD-Q4_K_M 59.77, MXFP4_MOE 57.99 (2026-11-20, b12378). Speed only. [Details](../bench/2026-11-20-quant-choice/RESULTS.md).
- flint with its drafter, n-max 3: 85.9 mean decode (2026-11-17, b12378, direct server, short prompts). [Details](../bench/2026-11-17-speed-tuning/RESULTS.md).
- Draft length is per model: gemma4-31b best at n-max 4 (n2 loses about 20% of the gain), gemma4-26b and qwen3.8 at 2. [Details](../bench/2026-09-30-qwen38-mtp/README.md).
- A draft head can lose at depth: LFM2.5's DSpark draft head (its speculative-decoding drafter) gave +1-2% shallow and -64% at 99k. [Details](../bench/2026-11-11-lfm2.5/RESULTS.md).
- ubatch 2048 gives 4.5-7% more prefill than 1024 with no decode cost, near the noise floor and one pass (qwen3.6-35b, tiel-coder-35b; 2026-11-17, b12378). q8_0 KV gives +9% to +13% decode at 64k depth, none at depth 0 (qwen3.8, qwen3.6-35b; no MTP; quality not measured).

Image generation (not an LLM; stable-diffusion.cpp master_1043_3be2378, 2026-11-17, 768x768): FLUX.1-dev Q8 64.4 s for 20 steps, 36-39 s with `--cache-mode spectrum`; FLUX.2 klein 4B Q8 7.9-8.4 s for 4 steps. [Details](../bench/2026-11-17-sd-cache/RESULTS.md).

### Tiny seat (2026-12-31, b13732)

Direct `llama-server`, sweep method of the roster sweep. Tool tests are 12 easy cases x 3 seeds. [Details](../bench/2026-12-31-tiny/RESULTS.md).

| model | decode shallow | decode 28k | decode 100k | prefill 28k / 100k | tool tests | vision tests |
|---|---:|---:|---:|---|---:|---:|
| minicpm5-1b (Q8_0) | 204.0 | 116.6 | 60.0 | 3929 / 1490 | 22/36 | no vision |
| lfm3-1.7b (QAD Q4_0) | 148.9 | 119.4 | 81.6 | 4756 / 3209 | 36/36 | no vision |
| **lfm3-vl-2b** (QAD Q4_0, adopted) | 156.7 | 120.2 | 81.1 | 4777 / 3177 | 27/36 | 12/12 |
| minicpm5-2b (Q4_K_M) | 128.7 | 74.4 | 37.2 | 1810 / 775 | 31/36 | no vision |

## Method

**Speed probes.** Decode and prefill rates come from the server's own `timings` in each response, not from wall time. Each prompt carries a unique nonce and `cache_n` is checked, so the prompt cache cannot flatter a repeat run; depth is the real `prompt_tokens` (27-29k and 93-99k for the "28k" and "100k" cells). One model is resident, other GPU services are stopped, and cells are the mean of 4 runs. Kernel-level questions (ubatch, KV type, quant) use `llama-bench -fa 1 -ngl 999`; speculation uses a direct `llama-server` on a spare port with three short prompts (code, prose, edit). Speculation is only believed after `spec_decode_num_drafts_total` in `/metrics` is non-zero.

**Intelligence probes.** Auto-scored questions with answer keys held in code. A first round of 8 probes ceilinged at 16/16 for the three models then tested (2026-09-23); a second "hard battery" of 8 (aliasing, MoE rate algebra, a port puzzle, a memory-budget calculation, a long-context multi-hop lookup, a strict output format, an averaging trap, a state trace) was meant to separate models; on accuracy it separated only one model (three of the four finalists scored 100%, laguna-xs-2.1-33b 60%). Every checker is dry-run against a correct and a wrong answer in the real output shape before a model sees it.

**Agentic task.** A harness (pi) runs a task that inventories seven machines over SSH; the report is scored per host against ground truth collected by hand (CPU, cores, RAM, OS: 28 cells). Metrics are accuracy, tool calls, errors, wall time, and whether claims are grounded in tool output. Cells are mostly n=1. The task and its host fleet are private, so it cannot be reproduced from this repository.

**Long-context sessions.** A needle recall over a ~110k-token haystack, a retention check, and real agent sessions at 20-100k context. Prefill and decode at 28k and 100k come from the speed probes above.

Write-ups with the full method per experiment: [bench/README.md](../bench/README.md).

## Measurement traps

These each produced a wrong conclusion in this project at least once.

- **Also in [gotchas](gotchas.md#measurement-traps):** cold first runs, one-run spread, synthetic filler, depth labels.
- **A scorer can be wrong.** A checker that accepts a wrong answer or rejects a right one mis-scores a whole family of cells at once. Dry-run each checker against a correct and a wrong answer (see Method).
- **A benchmark tuned to the incumbent.** A gate built around the default model crowns it. Unequal handicaps (q8_0 KV, ubatch, reasoning budget on some models only) make a ranking dishonest; normalise what you own, keep what the model maker publishes. Re-run the incumbent the same day as any challenger.
- **A 100% tie means the test is too easy.** Round-1 probes, coder and agentic fixtures all scored 100%; they stopped separating models. Add probes that can fail; a rank 1 in a tied column means "not distinguishable".
- **The gate cannot see 100k+ context.** The agentic gate runs at about 20k context. One model dropped a remote-shell wrapper from its commands eight times in 13 minutes at 128-146k context while it had been clean up to 75k. A model passing the gate can still fail deep.
- **Silent no-ops.** A draft model or MTP head does nothing and logs nothing unless `--spec-type` is set, and `reasoning_effort` is inert on several templates. Prove the setting changed the output; see [gotchas](gotchas.md).
- **Cheap tokens/s are not tasks/s.** Verbosity decides agent cost, because every output token becomes next-turn prefill; for agent use, wall time to a correct answer is usually more telling than tokens/s.

Operator-side lessons from the same runs: [operator-lessons.md](operator-lessons.md).

## Coverage and next steps

Benchmarking is ongoing. The gaps below are the current to-do list, not permanent omissions; this page is rewritten as each one is closed.

- **qwen4-35b** (Qwen4-35B-A3B, UD-Q4_K_XL since 2026-12-31, built-in MTP, the current trial default). Speed on b13732: 65.4 t/s decode shallow, 65.1 at 28k, 57.3 at 100k; prefill 1038 t/s at 100k ([write-up](../bench/2026-12-31-qwen4-q4/RESULTS.md)). Two read-only OpenCode observations were made on the earlier Q2_K file: long-context use at about 14-58k context ran roughly 50-65 t/s decode, derived from request timestamps (2026-12-05); and one repo-audit session at about 58k context made 47 tool calls with 3 errors and no retry loops (2026-12-13). Neither is a benchmark. No hard battery and no quality evaluation.
- **Quality of every quant swap.** The Q4_0 files other than qwen3.6-35b were chosen by analogy from one model's speed result; Q4_0 has a known quality cost against K-quants, and none of this was measured. Same for q8_0 KV, `preserve_thinking`, and drafters (speculation should not change output; not verified).
- **q8_0 KV together with MTP at long context.** The cause of an upstream device-lost report is not established; the live roster runs the combination and no dedicated test was written down. See [gotchas](gotchas.md#q8_0-kv-cache-with-speculative-decoding).
- **Little beyond decode speed:** holo4-35b, minicpm-v-4.7-35b, north-mini-code-1.0-30b and nemotron-3.5-lightning-30b (no prefill at depth, no hard battery; function smoke test only). **No numbers at all:** gemma4-12b, K2 Horizon (three variants), qwen3.6-35b-q3, qwen3.8-27b; flint beyond one speed reading. Rows for qwen3.6-35b, nemotron-3.5-lightning-30b, north-mini-code-1.0-30b, minicpm-v-4.7-35b, tiel-coder-35b and laguna-xs-2.1-33b predate the Q4_0 swap and q8_0 KV or drafter changes.
- **Judged quality** (helpfulness, planning, writing, research): not scored.
- **Anything on b13146** except the qwen4-35b smoke test on its earlier Q2_K file. No roster-wide re-sweep after the llama.cpp or kernel updates.
- **Concurrency.** Every number is single-slot and sequential.
- **Other hardware.** One machine; nothing here transfers by assumption.
