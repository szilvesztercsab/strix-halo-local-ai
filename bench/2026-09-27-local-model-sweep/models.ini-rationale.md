# models.ini rationale — extracted 2026-09-28 before comments were stripped

The live `models.ini` carries settings only (standing rule: no prose in code).
Every explanatory comment it used to hold is preserved verbatim below, by section,
so the reasoning stays recoverable without cluttering the config.

# Per-model presets for the llama.cpp router.
# Mirrors the previous per-model systemd units one flag for one flag.
# Section name becomes --alias, i.e. the model id Pi sees.
# --host/--port are managed by the router and must not be set here.

## [qwen3.8]

# Runaway-thinking backstop (added 2026-09-28; qwen3.6 has had one since earlier).
# Without it a model can spend its whole output budget reasoning and emit a stop token
# with NO text and NO tool call -- pi renders that blank (hideThinkingBlock), which is
# indistinguishable from a hang. Observed live on gemma4-moe-mtp 2026-09-28.
# 4096 tok is a ceiling, not a target: every healthy run in the 2026-09-27 grid is far
# below it, while gpt-oss @high burned 169,233 thinking chars and mistral 51,574.

## [qwen3.6]


## [muse-glimmer]

# Runaway-thinking backstop (added 2026-09-28; qwen3.6 has had one since earlier).
# Without it a model can spend its whole output budget reasoning and emit a stop token
# with NO text and NO tool call -- pi renders that blank (hideThinkingBlock), which is
# indistinguishable from a hang. Observed live on gemma4-moe-mtp 2026-09-28.
# 4096 tok is a ceiling, not a target: every healthy run in the 2026-09-27 grid is far
# below it, while gpt-oss @high burned 169,233 thinking chars and mistral 51,574.

## [tiel-coder]

# Tiel-Coder-35B-A3B (peculiar-ragdoll) -- agentic-coding finetune of
# ornith-ai/Ornith-1.5-35B-A3B, the model this box measured 15/15 on the
# reliability gate (2026-08-28) and dropped only for redundancy vs qwen3.6.
# MoE 35B-A3B, 256 experts / 8 used -> same speed + footprint class as qwen3.6,
# which is the point: it is the head-to-head candidate for the agentic seat.
# Card: "Sampling: temperature 1.0, top_p 0.95, top_k 20. For agentic coding
# we ran temperature 0.6." -> 0.6 here, since that is our use. Not a reasoning
# model. Vision inherited from Ornith-1.5. KV < 5 GB at 262k in f16.
# Runaway-thinking backstop (added 2026-09-28; qwen3.6 has had one since earlier).
# Without it a model can spend its whole output budget reasoning and emit a stop token
# with NO text and NO tool call -- pi renders that blank (hideThinkingBlock), which is
# indistinguishable from a hang. Observed live on gemma4-moe-mtp 2026-09-28.
# 4096 tok is a ceiling, not a target: every healthy run in the 2026-09-27 grid is far
# below it, while gpt-oss @high burned 169,233 thinking chars and mistral 51,574.

## [gemma4-moe-mtp]

# Same weights + the standalone MTP draft head, so the matrix can measure what
# speculation is actually worth here. PR #23398's author saw ">2x on the dense
# model; no speed-up on the MoE" -- this row exists to confirm or refute that on
# Strix Halo. --spec-type is REQUIRED: it defaults to none, so -md alone is a
# silent no-op (BENCHMARKING.md lesson 12).
# Runaway-thinking guard (added 2026-09-28 after a live empty-answer turn).
# Symptom: the model spends its whole output budget on reasoning and emits a stop
# token with NO text and NO tool call -- pi renders it blank (hideThinkingBlock),
# which looks exactly like a hang. Measured that session: 23 healthy turns peaked at
# 3730 thinking chars (~932 tok); the broken turn hit 7263 (~1815 tok).
# reasoning-budget forcibly closes the thinking block at N tokens, so the model MUST
# answer. 1536 sits above every healthy turn and below the observed runaway.

## [gemma4-dense-mtp]

# The row PR #23398 claims >2x for. Also the one with an open Vulkan caveat:
# #24492 (31B MTP "pre-allocated tensor" crash) resolves to multi-device shared-KV
# only, which we are not; #27460 (draft-mtp crash on Vulkan/RADV after kernel
# 7.1.7) is UNVERIFIED on our 7.2.5 -- if this section fails to load, that is the
# first suspect, and per lesson 12 a bad draft takes the whole server offline.
# ubatch pinned to 512: README lists gemma4:31b among the dense models that hit
# ggml_vulkan: device lost past ~53k ctx (upstream #20515/#21724). qwen3.8 survives
# 167k prompts only because it is pinned this way.
# Runaway-thinking guard (added 2026-09-28 after a live empty-answer turn).
# Symptom: the model spends its whole output budget on reasoning and emits a stop
# token with NO text and NO tool call -- pi renders it blank (hideThinkingBlock),
# which looks exactly like a hang. Measured that session: 23 healthy turns peaked at
# 3730 thinking chars (~932 tok); the broken turn hit 7263 (~1815 tok).
# reasoning-budget forcibly closes the thinking block at N tokens, so the model MUST
# answer. 1536 sits above every healthy turn and below the observed runaway.

## [laguna-xs]

# Poolside Laguna-XS-2.1: 33.4B total, 256 experts / top-8, 40 layers, coder-tuned.
# Same weight class as tiel-coder and qwen3.6 (both 35B-A3B), so this is a clean
# three-way MoE comparison at matched Q4.
# NOTE: XS.2 (2026-09-22, Apache-2.0) is newer but has no GGUF yet; this is 2.1
# under OpenMDW-1.1, same architecture and parameter count.
# ubatch 512 from the start: sliding_window = 512 puts it in the same SWA family
# as gemma4, which lost the GPU at 2048 (amdgpu compute watchdog, measured today).
# Sampling is the model's own generation_config: temp 1.0 / top-p 1.0 / top-k 20.
# Runaway-thinking backstop (added 2026-09-28; qwen3.6 has had one since earlier).
# Without it a model can spend its whole output budget reasoning and emit a stop token
# with NO text and NO tool call -- pi renders that blank (hideThinkingBlock), which is
# indistinguishable from a hang. Observed live on gemma4-moe-mtp 2026-09-28.
# 4096 tok is a ceiling, not a target: every healthy run in the 2026-09-27 grid is far
# below it, while gpt-oss @high burned 169,233 thinking chars and mistral 51,574.

## [gpt-oss]

# OpenAI gpt-oss-20b: 20.9B total, 32 experts / top-4, 24 layers, 131k ctx,
# Apache-2.0. MXFP4 is its NATIVE format -- re-quantising it only loses quality,
# so there is no Q4-vs-Q8 rung to run here.
# The repo's history: gpt-oss was the FASTEST model on the box and the only one of
# six to fail the reliability gate. This run is the re-test of that.
# sliding_window = 128, so ubatch 512 for the same watchdog reason as laguna.
# No generation_config sampling upstream; gpt-oss drives effort via its own
# reasoning-effort channel, so leave sampling neutral and let reasoning=auto pass
# pi's --thinking through.
# Runaway-thinking backstop (added 2026-09-28; qwen3.6 has had one since earlier).
# Without it a model can spend its whole output budget reasoning and emit a stop token
# with NO text and NO tool call -- pi renders that blank (hideThinkingBlock), which is
# indistinguishable from a hang. Observed live on gemma4-moe-mtp 2026-09-28.
# 4096 tok is a ceiling, not a target: every healthy run in the 2026-09-27 grid is far
# below it, while gpt-oss @high burned 169,233 thinking chars and mistral 51,574.

## [mistral-small4]

# Mistral-Small-4-119B-2603: 119.4B total, 128 experts / top-4, 36 layers, NO
# sliding window, Apache-2.0. This is the ONLY MoE Mistral currently ships --
# everything they make in the 20-35B roster class (Devstral-Small-2-24B,
# Magistral-Small 24B, Ministral-3-14B) is dense. So it is the Mistral MoE, but
# it is a 119B model sitting beside 26-35B ones; read the comparison accordingly.

# ctx capped to 131072, NOT the 1,048,576 its config advertises. At 36 global-
# attention layers the KV for a 1M window does not fit beside 64.70 GiB of
# weights inside 105.35 GiB of GTT, of which openjev already holds ~16 GiB.
# This model cannot co-reside with anything; the router is --models-max 1 so that
# is handled, but do not start a second server while it is resident.

# ubatch 512 like every other new section: the amdgpu compute watchdog is 2000 ms
# and this is the largest model on the box, so its dispatches are the longest.
# Runaway-thinking backstop (added 2026-09-28; qwen3.6 has had one since earlier).
# Without it a model can spend its whole output budget reasoning and emit a stop token
# with NO text and NO tool call -- pi renders that blank (hideThinkingBlock), which is
# indistinguishable from a hang. Observed live on gemma4-moe-mtp 2026-09-28.
# 4096 tok is a ceiling, not a target: every healthy run in the 2026-09-27 grid is far
# below it, while gpt-oss @high burned 169,233 thinking chars and mistral 51,574.

## openjev.service (systemd user unit)

Deliberately a SEPARATE llama-server, not a models.ini section: the router runs
--models-max 1 with evict-before-load, so a router entry would evict the agent
model and destroy its KV cache on every decision call.
OpenJev is a one-pass decision model -- 16384 is its hard prompt ceiling, and it
emits a single token whose first-position logits carry the answer. Temperature 0
and f16 KV keep that readout faithful; --parallel 1 per the box's standing rule.
