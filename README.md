# 🤖 Local AI on a Mini-PC — GMKtec EVO-X2 (Strix Halo)

A self-hosted local-AI workstation built on a **GMKtec EVO-X2** (AMD Ryzen AI Max+ 395 "Strix Halo", 128 GB unified memory) running **Omarchy / Arch Linux** — local LLMs, a second inference engine on the NPU, and image generation, all on **Vulkan (RADV)** with no cloud dependency and no ROCm.

This document is two things at once: a **feasibility study** — what runs, how fast, and how reliably it does real agentic work on this hardware — and a **technical field-guide to making Arch Linux, AMD Strix Halo (`gfx1151` iGPU + XDNA NPU), and local AI cooperate**: the caveats, the configuration, and the local-LLM details that aren't obvious from a spec sheet. Its **primary purpose is evaluating local *agentic* coding assistance**; chat/RAG, image generation, and the NPU sidekick were explored second, to map what else the hardware makes possible. It is **not a model-intelligence ranking** — for that, use a dedicated source such as [Artificial Analysis](https://artificialanalysis.ai/).

Reference stack: **`llama.cpp`** (Vulkan/RADV — the AUR `llama.cpp-vulkan-bin` prebuilt as of 2026-09-03; *previously* built from git master, see the Current-state box) serving the agent models to **`pi`** (terminal) and **`pi-web`** (web UI), **OpenWebUI** on all-local backends (SearXNG search · whisper STT · FLUX image · NPU chat), **FastFlowLM** on the NPU, **stable-diffusion.cpp** on Vulkan for images, and **whisper.cpp** on Vulkan for speech-to-text. *(ollama was removed 2026-09-02 once nothing consumed it; earlier iterations used it for OpenWebUI and an **OpenClaw** WhatsApp agent — both retired; see the Current-state box.)*

> ⚠️ **A moving target — read the date first.** This is a snapshot of a fast-moving stack (verified mid-2026; see the footer). Several load-bearing choices are workarounds for *today's* gaps — above all **avoiding ROCm on gfx1151**, done only because of specific unresolved bugs (rocWMMA flash-attention deadlocks, slower generation, no official support). ROCm may since have closed those gaps and could **simplify or replace** this whole Vulkan approach — worth checking before you replicate. The same caution applies to model choices and ollama/llama.cpp/Mesa defaults (this doc already had to self-correct on flash attention and KV cache as versions moved). Re-verify the *time-sensitive* assumptions — start with **Part II §1** (Vulkan vs ROCm) and **§7** — before rebuilding.

> 🔄 **Current state at a glance (2026-09-04).** **Service topology (units/providers renamed + ports SWAPPED 2026-09-04):** qwen3.8 (dense reasoner, default) → `:8090`, unit `llama-qwen3.8.service`, pi provider `llama-qwen3.8`; qwen3.6 (MoE fast) → `:8081`, unit `llama-qwen3.6.service`, pi provider `llama-qwen3.6`. This **supersedes** any `:8081=qwen3.8 / :8090=qwen3.6` or `llama-cpp*`-provider mention below. **Both `llama.cpp` servers now run the AUR prebuilt `llama.cpp-vulkan-bin` (`/usr/bin/llama-server`, build b10453) — the box no longer builds llama.cpp from source.** For most of this doc's life we *did* build it from git master; that build's entire reason (the PR #24872 RADV device-lost fix) is now in every current prebuilt, so on 2026-09-03 both units were migrated to the AUR package. Validated before cutover: a **64,326-token prefill ran clean straight through the old 53–62k device-lost zone**, decode parity (~9.5 t/s dense), plus a clean real pi session — then migrated **one server at a time** (never both down) and the hand-built `~/.local/opt/llamacpp-vulkan` tree was **removed**. Deliberately **not** `IgnorePkg`-pinned → `yay -Syu` pulls new builds, so re-verify after an update (smoke + a long-context check) and never let the runtime drop below the #24872 fix. (Official `extra/llama-cpp` is CPU-only 0.2.0 — unusable; the AUR Vulkan prebuilt is the maintained current path.) **ollama remains fully decommissioned and OpenWebUI runs 100% local.** Since the 2026-08-31 pivot noted next, ollama had no consumers left (pi/pi-web are on llama.cpp, OpenClaw is retired) and was **removed entirely** (binary, `/usr/local` libs, `~/.ollama`, user, `ollama.service` unit) — plus ~10 GB of concluded ROCm/Vulkan toolbox Docker images. **OpenWebUI was re-homed onto local services:** STT→`whisper-server` (:8080, OpenAI route), image gen/edit→`sd-server` (:7860, FLUX.1-dev via the A1111 API), web-search→**SearXNG** (:8888), TTS→browser Web Speech API; NPU chat stays `gemma4-it:e4b` (FastFlowLM :52625). **Vision** is enabled on both llama servers (`--mmproj`); **qwen3.6 carries `--reasoning-budget 2048`** (AFK runaway-guard), qwen3.8 left unbounded. Measured live: qwen3.8 **~9.5 t/s** (dense) vs qwen3.6 ~42–47 t/s (MoE) — default `qwen3.8` is the source of interactive "Working…" latency. **Web-search (fixed 2026-09-03):** the long-standing flaky/geo-skewed search was **our own config** — `keep_only: [bing, mojeek, wikipedia, wikidata]` excluded **`google cse`**, the one engine this IP can actually reach (keyless public Custom-Search endpoint, no quota). `use_default_settings: true` restored it → correct, fast (~0.5 s) results, geo-skew gone. The *scrapers* remain IP-blocked (CAPTCHA/429/403), so google cse is a **single working leg** — an API-key second engine (Tavily/Serper/own keyed cse) is the future redundancy upgrade, not an urgent need. See memory `searxng-web-search-config`. Any "ollama backs OpenWebUI / pi on ollama" mention below is now **historical**, and every "**llama.cpp built from git master**" below is likewise historical — the runtime is now the AUR prebuilt (migrated 2026-09-03, above). **—— The 2026-08-31 pivot (still true):** **the agentic harness moved off OpenClaw to `pi` + `pi-web`.** OpenClaw was evaluated as the always-on WhatsApp agent runtime and **retired/removed** — too obtrusive and complex to operate on this box (config sprawled across ~6 stores, a persistent docs-vs-reality gap); the detailed OpenClaw sections below now read as a **concluded POC**. The live harness is **`pi`** (terminal coding agent) + **`pi-web`** (web UI, running as systemd services). **The agent inference engine shifted from ollama to `llama.cpp` built from git master** (Vulkan/RADV, Aug-2026 build): two `llama-server` instances — **`qwen3.6` (:8090, MoE 35B-A3B, the driver)** and **`qwen3.8` (:8081, dense 27B reasoner)** — serve pi/pi-web; **ollama (Vulkan)** now backs OpenWebUI (`gemma4:26b`) and acts as a fallback. **Roster** otherwise unchanged (qwen3.6 MoE driver, qwen3.8 reasoner, gemma4 light/vision, `nomic` embeddings, 4B NPU sidekick); `ornith-1.5`/`gpt-oss`/`muse-glimmer` were dropped (~50 GB reclaimed). **llama.cpp tuning (measured on gfx1151):** keep dense `-ub 512` + 262K context + Qwen3 sampling (temp 0.6 / top-p 0.95 / top-k 20 / min-p 0); **dropped as net-negative** — `-ctk/-ctv q8_0` KV (tanked MoE decode 57→37 t/s via dequant overhead), `--poll 0` / `-t 8` / `RADV_PERFTEST=nogttspill`, and speculative decoding (erratic 16.5↔4.74 t/s — doesn't amortize on this backend). The DeviceLost crash on the dense model at high-context + large-ubatch is **fixed upstream** (UMA auto-disable, PR #24872), so the old `-ub 256` cap is obsolete. Measured decode: MoE ~57–62 t/s, dense ~11–12 t/s (bandwidth-bound); dense prefill ~330 t/s at `-ub 512`. **The OpenClaw POC seeded `OpsBit`** — the user's WIP autonomous ops & observability assistant (core lessons: observe-the-agent-itself, hard/robust runaway guards, context-as-a-resource, model-tier = tool-calling ability, scoped tool surfaces, single-source observable state). The full arc + postmortem live in **`JOURNAL.md`**; the measured agentic benchmarks, operator lessons, and orchestrator/timeout findings in **`BENCHMARKING.md`**.

---

## ⚡ TL;DR

- **The box:** GMKtec EVO-X2 — AMD Ryzen AI Max+ 395 "Strix Halo", 128 GB unified LPDDR5X (~212 GB/s), Arch/Omarchy. **One memory pool shared by CPU + iGPU + NPU** — the feature that lets a cheap integrated GPU hold models bigger than any consumer discrete card can.
- **The point:** run local **agentic coding** (and more) entirely on-device, on **Vulkan — no ROCm, no cloud**.
- **The one rule:** generation speed ≈ 212 GB/s ÷ active-bytes-per-token → favour **low-active MoE** models (fast) over dense (slow). RAM headroom ≠ speed.
- **Daily driver:** `qwen3.6:35b` (MoE 35B-A3B, ~57–62 t/s) — the reliability-gated agentic-benchmark winner (§2.8), now driving **`pi`** (terminal) + **`pi-web`** (web UI) via a local `llama.cpp` server; `gemma4:26b` for fast structured + vision + light chat (OpenWebUI); `qwen3.8` (dense 27B) as the **reasoner** for hard problems. A 4B chat sidekick runs on the **NPU** in parallel. *(OpenClaw/SkaBot on WhatsApp was the earlier harness — a POC, now retired; see Current-state.)*
- **🟢 Working today:** coding/agentic LLMs · web UI with RAG + web-search · image generation & editing (FLUX on Vulkan) · Tailscale access from anywhere.
- **🔑 Headline findings:** tokens/sec ≠ tasks/sec (**the harness matters as much as the model**); flash-attention is auto-on and KV-quant buys nothing here; a single benchmark run *can* lie (we caught one); local agentic is **"good with scaffolding"** — ~90% of tasks local, the hard ~10% still cloud.
- **Verdict:** a 128 GB unified-memory mini-PC is a genuinely capable, private, always-on local-AI workstation for the money — with caveats that are mostly AMD-on-Linux growing pains.

---

# 🗺️ Part I — The high-level view

## 🖥️ The machine, and why this one

| Component | Detail |
|---|---|
| CPU | AMD Ryzen AI Max+ 395, 16C/32T, `amd-pstate-epp` (performance EPP) |
| GPU | Integrated Radeon 8060S, arch `gfx1151` (RDNA 3.5), `amdgpu` driver |
| NPU | XDNA (`RyzenAI-npu5`), `/dev/accel/accel0` — a separate low-power accelerator (Part II §4) |
| Memory | 128 GB unified LPDDR5X; **~212 GB/s** measured (~83% of 256 theoretical) — the hard tg ceiling |
| Storage | 2 TB NVMe, LUKS → btrfs (`compress=zstd:3`) |
| Power | Balanced 85 W TDP is the sweet spot (tg is bandwidth-bound; 120 W buys only ~3% pp for heat/noise) |

Why this box was chosen:
- **🧩 Unified on-chip memory.** CPU, iGPU, and NPU share one 128 GB pool, so a low-cost integrated GPU can hold models that would otherwise need a multi-GPU rig with far more VRAM than any consumer card offers (24–32 GB). The same architectural bet Apple Silicon makes.
- **🐧 Near out-of-the-box Linux support.** `amdgpu` + Mesa/RADV Vulkan run on a current Arch kernel with minimal fuss (one kernel param + two env vars), versus the historically thornier Nvidia-on-Linux path (proprietary-driver friction, CUDA/container quirks). AMD's local-AI software position is improving fast.
- **🍎 Why not Apple.** A comparable unified-memory Mac would skip some driver headaches, but its price is prohibitive here, and macOS doesn't translate to **cloud hosting** (a possible future direction) — a Linux box does.
- **🖥️ Why not a discrete-GPU tower.** Fitting a 70B-plus model onto 24–32 GB cards means multi-GPU cost/complexity or heavy quantization; one 128 GB unified box is simpler and cheaper — at the bandwidth cost the "one rule" centers on.

## ✅ What it can do

| Capability | Tool | Backend | Status |
|---|---|---|---|
| LLM chat / coding / agentic | ollama (qwen3.6, gemma4, qwen3.8) | Vulkan/RADV, 100% iGPU | 🟢 in use |
| Low-power parallel chat | FastFlowLM (gemma4-it:e4b) | **XDNA NPU** | 🟢 in use (open-webui) |
| Agent harness (terminal + web) | **`pi`** + **`pi-web`** | `llama.cpp` server `/v1` | 🟢 in use |
| ~~Always-on WhatsApp agent~~ | ~~OpenClaw / SkaBot~~ | ~~ollama `/api`~~ | ⚪ retired (POC, §3.4) |
| Terminal coding agent | pi (default) · qwen-code (alternative) | ollama `/v1` | 🟢 in use |
| Voice-to-text (STT) | whisper.cpp `large-v3-turbo` (hot server) | Vulkan/RADV, iGPU | 🟢 in use — WhatsApp notes (§3.5) |
| Web UI (chat, RAG / web-search) | open-webui (Docker, host-net) | ollama + NPU | 🟢 Tailscale-only |
| Image generation | stable-diffusion.cpp / FLUX.1-dev | Vulkan/RADV, iGPU | 🟢 in use (open-webui) |
| Image editing (whole + surgical) | FLUX.1-Kontext-dev (`sd-edit`, `sd-insert`) | Vulkan/RADV, iGPU | 🟢 in use (CLI) |
| Access from anywhere | Tailscale | — | 🟢 in use |

Every workload above runs on the single 128 GB unified pool shared by CPU, iGPU, and NPU — the architectural feature that makes a mini-PC punch far above a discrete-GPU card for large-model inference.

## 📏 The one rule that governs everything

**Token-generation speed ≈ memory bandwidth (~212 GB/s) ÷ active-bytes-per-token.** This single fact drives every model and configuration decision:

- **🐢 Dense models are slow** — every token streams *all* weights (a dense ~128B at ~80 GB → ~2.8 t/s; a dense ~28B at ~17 GB → ~12 t/s).
- **🐇 Low-active MoE models can be fast** — only selected experts stream, though attention/routing/shared layers still scale with total size. A 3B-active model at a modest ~30–40B total is fast here; a huge-total MoE still behaves dense-like.
- **📦 RAM headroom does not buy speed** — a *streaming* limit, not a capacity one. Free memory lets you *load* a bigger model; it can't make a dense one generate faster.
- **⏱️ Prompt-processing (pp) is compute-bound and fast** (hundreds of t/s); **generation (tg) is bandwidth-bound and the bottleneck.** Ingesting big prompts / RAG payloads is cheap; producing tokens is the wait.

**The speed/intelligence frontier:** *fast* needs few active params; *smart* needs many total params. MoE reconciles them (many total, few active) — the sweet spot here. Cloud models are smart *and* fast only because datacenter GPUs have 15–40× this bandwidth; at ~212 GB/s you pick a point on the curve.

## 🧠 The model roster at a glance

A six-model roster was benchmarked (§2.8, 2026-08-28) and then **consolidated to three chat models** (2026-08-30): the benchmark showed the fast MoEs were interchangeable on competence, so the extras earned back their ~50 GB. The **live roster**:

| Role | Model | Type | Speed (solo tg) | Use it for |
|---|---|---|---|---|
| **Driver / default** | `qwen3.6:35b` | MoE 35B-A3B | ~60 t/s | Everything interactive/agentic — drives OpenClaw **and** pi; flawless on the agentic gate (§2.8) |
| **Fast structured + vision + light chat** | `gemma4:26b` | MoE 25B-A4B | ~46 t/s | Extraction/inventory, vision, fun chat; the driver's fallback |
| **Opt-in reasoner** | `qwen3.8` | dense 27B (MTP) | ~20 t/s | Hard single-turn reasoning — a tool-less consultant the driver calls *only on explicit request* (§3.4); crash-pinned (`num_batch 128`) |
| **Embeddings** | `nomic-embed-text-v2-moe` (+`nomic-embed-text`) | MoE embed | — | OpenClaw memory / RAG search, on the iGPU |

Plus a 4B chat model (`gemma4-it:e4b`) on the **NPU** (§4) — separate silicon, in parallel.

**Routing:** `qwen3.6` for interactive/agentic/chat · `gemma4:26b` for fast structured jobs + vision + light chat + fallback · `qwen3.8` when quality > latency, **opt-in only**. (Full measured performance, the reliability-gated benchmark, and every removed candidate are in **Part II §2**.) Official sampling is baked into each tag (§2.7); the OpenClaw driver adds explicit per-model `num_ctx` (§3.4). **Dropped in the 2026-08-30 consolidation:** `ornith-1.5:35b`, `gpt-oss`, `muse-glimmer` (recipes saved in `dropped-modelfiles/`, ~50 GB reclaimed). Dropped earlier: `gemma4:31b`, `qwen3-coder`, the small `ornith-1.5:9b` / `gemma4:e4b`, and several **uncensored** merges (agentworld, HauhauCS, DavidAU, tinyrick) barred from an `exec`-capable agent.

## 🔑 What we learned — the key findings

- **🟢 Vulkan beats ROCm here — measured, not assumed.** RADV is stable and faster for MoE generation on `gfx1151`; ROCm's flash-attention path deadlocks large models. A clean 2026-08-29 A/B on gemma4-26B-A4B confirmed it: **Vulkan +8.5% prefill, +13% decode** — ROCm is a regression for our (all-MoE) hot roster. Two env vars (`OLLAMA_VULKAN=1` + `OLLAMA_IGPU_ENABLE=1`) are *mandatory* or everything silently runs on CPU. *(Part II §1; reversible experiment in `rocm-experiment/`.)*
- **🤖 The harness matters as much as the model.** The same weights spanned 3–5× in wall-time and tool-calls across agent harnesses. **pi** (fast, minimal) is the daily driver; **qwen-code** a robust alternative; pi's sweet spot is `thinking=medium`. And a single run can mislead — one pi cell "failed" spectacularly, then re-ran fine three times. *(Part II §3.)*
- **🛡️ The long-session ceiling was a GPU driver bug, not the harness.** Long dense sessions silently died with `Stream ended without finish_reason` — traced (via raw `curl`, *below* any client) to an AMD RADV Vulkan crash (`ErrorDeviceLost`) at ~53k context, a known upstream bug. One line fixes it: a `num_batch=128` Modelfile pin, after which a real pi session ran clean to **122k**. *Slow-but-smart only became usable once it was also stable.* *(Part II §1.2, §2.6, §3.1.)*
- **📉 tokens/sec ≠ tasks/sec.** The fastest generator on the box (Laguna-XS, 86 t/s) *wasted* the most time in the agent loop (54 calls, wrong answers). Route agents by task completion, not tg. *(Part II §2.)*
- **🎛️ Most "tuning" is a no-op or already done.** Flash attention is auto-on (`--flash-attn auto`); KV-cache quantization measurably saves nothing — on MoEs *or* dense models (weights dominate bytes/token, not KV); the real speed levers are model choice and context window. *(Part II §1–§2.)*
- **🎚️ Sampling matters, but "official" isn't automatically better.** Stock tags baked `temperature 1` (the thinking value); the first fix — per-model `-tuned` Modelfiles lowering Qwen to its official instruct profile — **regressed** into canned replies and was reverted (the small-N benchmark that "proved" it was itself untrustworthy). Official sampling is now baked into each *tag* directly; per-model still matters (Qwen 0.7 vs Gemma *stays* 1.0 per Google). What actually settled the roster was a **reliability-gated agentic benchmark** (§2.8): 5 of 6 models are flawless, and the one that isn't — `gpt-oss` — is the *fastest*, which is exactly why you don't pick a driver on tokens/sec. *(Part II §2.7–§2.8.)*
- **🪫 Context sizing is the local-agent trap (and native discovery can't do it).** OpenClaw's built-in ollama auto-discovery gives it no `num_ctx`, so it loads sessions at a 32 K default — and once the ~20 K tool+persona scaffold fills that, replies **truncate at ~64 tokens** ("Reply truncated" / "No reply"). Explicit per-model `num_ctx` is mandatory; discovery was tried and rolled back. *(Part II §3.4.)*
- **🗣️ The iGPU does whisper too — once you find the missing backend.** `ggml-vulkan` alone crashes; it needs `ggml-cpu` installed alongside it, after which STT runs ~12× CPU on the iGPU. WhatsApp voice notes now transcribe locally. *(Part II §3.5.)*
- **🧠 A second engine for free — the NPU.** FastFlowLM runs a 4B chat model on the XDNA NPU *in parallel* with the GPU LLMs (~10 GB RAM, no GPU contention) — a low-power RAG-chat sidekick. *(Part II §4.)*
- **🎨 Beyond text.** FLUX.1-dev generates and FLUX.1-Kontext edits images on Vulkan (no ROCm/PyTorch), wired into open-webui and CLI helpers. *(Part II §5.)*
- **☁️ The cloud line.** On independent agentic benchmarks, box-fitting models resolve far below vendor claims: **local agentic is "good with scaffolding," not cloud-parity.** Practical split: hard ~10% on cloud, everything else local.

## 🛣️ On the roadmap (researched, not yet built)
- **🎙️ Voice — STT now BUILT, TTS next:** **[whisper.cpp](https://github.com/ggml-org/whisper.cpp) speech-to-text is live** — `large-v3-turbo-q5` running *hot on the iGPU* (Vulkan, ~12× CPU) as a resident `whisper-server`, wired into OpenClaw so **WhatsApp voice notes transcribe locally** instead of via the cloud (§3.5). Still to add: [Kokoro](https://github.com/hexgrad/kokoro) or Piper on CPU (TTS) for a fully-local voice loop.
- **🎵 Music generation:** [ACE-Step](https://github.com/ace-step/ACE-Step) / MusicGen / Stable Audio Open — PyTorch, so ROCm-in-Docker or CPU (ACE-Step is small enough for CPU).
- **🎬 Video generation:** the sd.cpp binary supports Wan 2.1/2.2 (`-M vid_gen`) but Vulkan is weak/broken for it; the working gfx1151 paths are ROCm-only (ComfyUI-ROCm, or LTX-2 via [TheRock](https://github.com/ROCm/TheRock)) — the fragile path this stack avoids, and minutes-per-clip on an iGPU regardless.
- **🧑‍🎨 Identity / face reuse:** the current FLUX-dev + FLUX-Kontext stack does scene-generation and editing but **not identity preservation** (reproducing a *specific* person's face). The local-friendly way to add it is **face-swap** — [FaceFusion](https://docs.facefusion.io/) with InsightFace `inswapper`, ONNX on **CPU (no ROCm)** — to drop real faces into generated or existing images (e.g. colleagues into a painting). Identity-adapter diffusion (PuLID / InstantID / IP-Adapter-FaceID) is the alternative but needs the ROCm-PyTorch path this stack avoids and struggles with many identities at once.
- **🤖 Autonomous personal assistant — BUILT (now the box's primary agent):** [OpenClaw](https://openclaw.ai/) is stood up as **SkaBot**, always-on and live on **WhatsApp**, pointed **entirely at local ollama** (native `:11434` API, **not** `/v1`, which breaks tool calling). It turns the box from on-demand tools (pi/open-webui) into a *proactive* assistant. The full write-up — the frozen model roster, the reliability benchmark that picks the driver, the config lessons (native discovery can't size context → explicit `num_ctx` per model), and the WhatsApp operational fixes (truncation, message-splitting, capability under-claiming) — is in **§3.4**; local voice-note transcription in **§3.5**. Caveats stand: the local-model capability ceiling ("good with scaffolding") and a real security surface (messaging + `exec`), so uncensored models are barred from the driver seat and channels stage in deliberately.

---

# 🔧 Part II — The technical reference

## 1. 🏗️ System architecture & setup

### 1.1 GPU memory — the GTT route (not a VRAM carve)
The **BIOS UMA / "Dedicated Graphics Memory" is set to its minimum (512 MB–4 GB)**, and the iGPU is granted memory dynamically via GTT with a kernel parameter. This yields **~105–108 GiB** usable to the GPU while Linux keeps whatever the model is not using — superior to a fixed VRAM carve, which permanently steals RAM and caps the GPU lower.

`/etc/default/limine`, appended to `KERNEL_CMDLINE[default]`:
```
ttm.pages_limit=27648000 ttm.page_pool_size=27648000
```
(27,648,000 × 4 KiB ≈ 105 GiB. `amdgpu.gttsize` is deprecated; `ttm.pages_limit` is the current knob.)

### 1.2 Compute backend — Vulkan (RADV), not ROCm
The backend is the **official ollama install** (`curl -fsSL https://ollama.com/install.sh | sh`). As of **0.32.13 the official build bundles a Vulkan backend** (`/usr/local/lib/ollama/vulkan/libggml-vulkan.so`), so the AUR is no longer required. On `gfx1151`, ROCm's rocWMMA/HIP flash-attention path **deadlocks large models** (notably gpt-oss) at graph-init; RADV is stable and equal-or-faster for MoE generation. This is *not* a driver change — `amdgpu` sits under both, while Vulkan and ROCm are userspace stacks. (ROCm tooling like `rocm-smi` can remain installed; §6 explains why its readouts are unreliable.) ⚠️ **Time-sensitive:** this Vulkan-over-ROCm decision is the single most likely thing here to flip — re-test ROCm on gfx1151 before replicating.

> **✅ Re-tested 2026-08-29 — Vulkan still wins.** A clean A/B on `gemma-4-26B-A4B Q4_0` (`llama-bench`, pp512/tg128, `-r 3`) in kyuz0's ROCm-10.0 and Vulkan-RADV toolbox containers: **Vulkan 1203 pp / 66.3 tg vs ROCm 1109 pp / 58.7 tg — Vulkan +8.5% prefill, +13% decode.** The "ROCm wins prefill +20–50%" claim is real but **dense-model-only**; on a low-active MoE (our entire hot roster) RADV's decode is faster and its prefill holds, so ROCm is a *regression*, not an upgrade. Note ROCm+Vulkan share the `amdgpu` kernel driver → switching would **not** be a system overhaul, just a per-server backend swap. The only place worth revisiting ROCm is a **dense** model on long-context prefill. The full reversible experiment (bench + on-demand ROCm `llama-server` + additive OpenClaw `rocm` provider) is kept in [`rocm-experiment/`](rocm-experiment/).

**Two environment variables are mandatory to use the iGPU** (set in the drop-in, §1.3):
- **`OLLAMA_VULKAN=1`** — Vulkan is **experimental/opt-in**; without it the backend is ignored. (Undocumented in `ollama help serve` but real.)
- **`OLLAMA_IGPU_ENABLE=1`** — the backend **drops integrated GPUs by default** (logs *"dropping integrated GPU; to enable, set OLLAMA_IGPU_ENABLE=1"*). Without it everything runs on CPU.

⚠️ **`GGML_VK_VISIBLE_DEVICES` must not be set to a multi-index list.** There is one real device (index 0); bogus indices (e.g. `0,1,2,3`) **crash the Vulkan enumerator** — a core dump during `--list-devices` → silent CPU fallback. Leave it **unset**.

**On the AUR (`ollama-vulkan-bin`):** it was necessary before upstream shipped Vulkan, but it **lags official** (new models won't pull) and its packaged config set exactly the crashing device list above. Sources are not mixed.

### 1.3 ollama — official **system** service + an owned drop-in
The install script enables a **system** service (`/etc/systemd/system/ollama.service`) as user `ollama`, models in **`/var/lib/ollama/.ollama/models`**. A competing user service is avoided (the next `install.sh` re-enables the system one; they'd collide on `:11434`). Config is layered as an **owned drop-in** that survives upgrades and reinstalls.

**Applied** — `/etc/systemd/system/ollama.service.d/override.conf`:
```
[Service]
Environment="OLLAMA_VULKAN=1"              # enable the (opt-in) Vulkan backend
Environment="OLLAMA_IGPU_ENABLE=1"         # keep the iGPU (dropped by default)
Environment="OLLAMA_KEEP_ALIVE=-1"         # never idle-unload — models stay warm
Environment="OLLAMA_MAX_LOADED_MODELS=3"   # hold three models resident; a 4th evicts the LRU
Environment="OLLAMA_CONTEXT_LENGTH=262144" # full native window — no token-cutting
Environment="OLLAMA_NUM_PARALLEL=1"        # ⚠️ mandatory at full context (see the table below)
```
The first two are the only vars strictly required for the GPU; `KEEP_ALIVE=-1` + `MAX_LOADED_MODELS=3` keep the working set hot (the driver + a light model + an embedder, or the reasoner — memory budget in §6). **`CONTEXT_LENGTH=262144` was raised to the models' full native window** — an operator call (*no token-cutting, even while benchmarking*), lifting an earlier `131072` cap. That is only safe **because `NUM_PARALLEL=1`**: with a single slot one session gets the entire KV budget and a 256k window fits; multi-slot would reserve `N × 262144` of KV and blow past the ~105 GB GTT (the crash documented in the table). Everything else stays at defaults. Optional further tuning:

| Variable | Value | Rationale (vs. default) |
|---|---|---|
| `OLLAMA_CONTEXT_LENGTH` | `262144` **(now applied, above)** | Full native window — *no token-cutting*. An earlier `131072` cap was lifted once `NUM_PARALLEL=1` made the whole KV budget available to a single session; do not raise it without also keeping parallel at 1. |
| `OLLAMA_FLASH_ATTENTION` | *(auto)* | Left unset. ollama launches `--flash-attn auto` and enables FA on Vulkan automatically; setting `1` is redundant (A/B: ±2%, §2). |
| `OLLAMA_NUM_PARALLEL` | `1` | ⚠️ **Keep at 1 if you run models at max context.** `2`+ batches same-model concurrent requests but reserves KV for `N × num_ctx` — with a 262144 window that exceeds the ~105 GB GTT, and any real large-context request **500-crashes the runner** (`GGML tensor not allocated`), measured 2026-08-30. Max-context and multi-slot are mutually exclusive here; only raise this if you *also* cap context so `N × ctx` fits. |
| `OLLAMA_LOAD_TIMEOUT` | `15m` | Default `5m`; 60–90 GB models load slower from disk. |
| `OLLAMA_KV_CACHE_TYPE` | *(f16)* | Left at default. `q8_0`/`q4_0` engage (FA on) and halve/quarter KV, but measured (§2) that's ~5–6% pp for **no tg gain** and a trivial saving on these low-KV MoEs. |

**Per-model settings vs. global.** ollama has two scopes: **per-model** (`num_ctx` + all sampling params, via a Modelfile `PARAMETER` or per-request `options`) and **global-only** (`OLLAMA_KV_CACHE_TYPE`, flash-attention, `OLLAMA_NUM_PARALLEL`). Models differ only on the per-model axis, and the global-only knobs have a universally-safe value (f16 / auto / 1) — so there's no unavoidable conflict. The shipped models already carry correct sampling defaults (Qwen `temp 1 / top_k 20 / top_p 0.95 / pp 1.5`; Gemma `temp 1 / top_k 64 / top_p 0.95`); the only per-model lever worth pinning is `num_ctx` (e.g. cap the dense `qwen3.8` so 256K doesn't reserve ~16 GB of KV up front). A **global** `OLLAMA_CONTEXT_LENGTH` forces one window on every model — fine here because all the retained models share a large native window, so it's set to **262144** — the full window (*no token-cutting*), and the only lever that reaches pi over `/v1`, which can't pass `num_ctx` (safe at `NUM_PARALLEL=1`); use a per-model Modelfile `num_ctx` only when a model needs a *divergent* window.

`OLLAMA_HOST` stays at the default **`127.0.0.1`** (secure); open-webui reaches it over host-networking (§3). `0.0.0.0` only to deliberately expose ollama on the tailnet.

### 1.4 Storage, swap
- **TRIM:** `:allow-discards` on the `cryptdevice=…:root` param (LUKS passthrough) + `fstrim.timer`. btrfs also auto-enables continuous async discard.
- **Swap:** `zram-size = 16384` (zstd) in `/etc/systemd/zram-generator.conf`, and `vm.page-cluster = 0` in `/etc/sysctl.d/95-zram.conf` — keeps swap off the encrypted disk.

### 1.5 As-applied configuration (reproduction reference)
This box runs **Omarchy**, so packages go through its wrappers rather than raw pacman: `omarchy pkg add <pkgs>` (install), `omarchy pkg drop <pkgs>` (remove if present), `omarchy update` (full update — snapshots, git, pacman, AUR, firmware). Raw `pacman`/`yay` still work, but the Omarchy commands are the supported path. Full sequence:
```bash
# 1. GPU memory — GTT route  (BIOS + reboot)
#    BIOS: UMA / dedicated graphics memory set to minimum.
#    /etc/default/limine: append to KERNEL_CMDLINE[default]:
#       ttm.pages_limit=27648000 ttm.page_pool_size=27648000
#    and ":allow-discards" on the cryptdevice=PARTUUID=...:root param
sudo limine-update      # then reboot   (Omarchy: omarchy-refresh-limine)
#    verify: cat /sys/class/drm/card1/device/mem_info_gtt_total  (~108 GB); free -h (~121 GiB)

# 2. Storage TRIM
sudo systemctl enable --now fstrim.timer

# 3. Swap: zram-size = 16384 (zstd); vm.page-cluster = 0
sudo systemctl restart systemd-zram-setup@zram0.service && sudo sysctl --system

# 4. ollama — official install (ships Vulkan as of 0.32.13; sources not mixed)
omarchy pkg drop ollama-rocm ollama-vulkan-bin ollama-bin   # idempotent; ignores any not installed
curl -fsSL https://ollama.com/install.sh | sh

# 5. Config: create the owned drop-in holding the 6-variable override.conf from §1.3
#    (it survives install.sh re-runs), then reload:
sudo install -d /etc/systemd/system/ollama.service.d
sudoedit /etc/systemd/system/ollama.service.d/override.conf   # ← paste the §1.3 block
sudo systemctl daemon-reload && sudo systemctl restart ollama

# 6. Models (§2); 7. Clients (§3); 8. Power: Balanced (85 W)
```
Sanity checks: `curl -s localhost:11434/api/version`; `cat /sys/class/drm/card1/device/mem_info_gtt_total` (~108 GB); a loaded model shows `100% GPU` in `ollama ps` and `using device Vulkan0 (… RADV STRIX_HALO)` in the journal.

---

## 2. 📊 Models, performance & benchmarks

*Reminder: these figures measure **feasibility and fit on this box** — speed, memory, agentic reliability — **not** model intelligence. Intelligence rankings come from [Artificial Analysis](https://artificialanalysis.ai/); "AA" scores below are quoted from there.*

**How the numbers were measured** — three test types, all on this box:
- **Raw throughput (pp / tg):** a single uncontended `/api/generate` request, timed from its own metrics (`prompt_eval_count ÷ prompt_eval_duration` for pp, `eval_count ÷ eval_duration` for tg). pp on a fixed multi-thousand-token prompt; tg on the reply.
- **The seven-machine pi test (agentic):** one identical single-turn prompt per model in the [pi](https://github.com/parsaghaffari/pi) harness — read `~/.ssh/config`, SSH into six managed hosts and inspect localhost (seven systems), report each one's hardware/OS/software. Scored on wall time, tool-call count, hard failures (tool errors), cumulative input tokens (agent-loop waste), and accuracy vs known ground truth. The primary *real-work* comparison.
- **Controlled A/Bs** (flash attention, KV type, context depth): one variable at a time via a temporary systemd drop-in + restart, same prompt.

### 2.1 Measured performance (official 0.32.13, Vulkan, FA auto-on, num_ctx 8192)
Solo/uncontended; pp on a ~1.5–5k-token prompt, tg on a 400-token reply.

| Model | active/token | pp (t/s) | tg (t/s) | resident / status |
|---|---|---|---|---|
| gemma4:26b | ~1.6 GB (**MoE** ~4B-A) | 1205 | 46 | 17 GB |
| qwen3.6:35b | ~1.7 GB (**MoE** 3B-A) | 906 | 60 | 22 GB |
| muse-glimmer:30b | ~17 GB (**dense** 27.9B) | 183 | 12 | 17 GB |
| gemma4:31b *(reference)* | ~19 GB (**dense**) | 148 | 9.5 | 19 GB |
| laguna-xs-2.1:q4_K_M | ~1.8 GB (**MoE** 33B-A3B) | 747 | **86** | 20 GB — **removed** |
| laguna-s-2.1:q4_K_M | **MoE** 118B-**A8B** | 195 | **11.7** | 96 GB (87 GiB loaded) — **removed** |
| nemotron-3.5-lightning:30b | hybrid **Mamba+MoE** | ~1024 | ~10 | 25 GB — **removed** |
| mistral-medium-3.5 | ~80 GB (**dense**) | 24 | 2.8 | 80 GB — **removed** |

- **Laguna-S fit 100% GPU** (87 GiB / 108 GTT) but ran at **~12 t/s despite MoE-A8B** — a 118B model's always-on layers dominated, so "8B active" behaved dense-like. Lesson: efficiency needs a low active count **and** a modest total size.
- **Laguna-XS was the raw-throughput winner (~86 t/s)**, ~44% faster than Qwen 3.6 — yet poor tool discipline turned the task into 54 calls / 11m40s vs Qwen's 5 / 2m17s. **Tokens per second is not tasks per second.**
- **Flash attention is on automatically.** 0.32.13 launches `--flash-attn auto` → *"Flash Attention enabled"* on Vulkan without `OLLAMA_FLASH_ATTENTION` set. An earlier A/B showed FA on-vs-off within **±2%** anyway; nothing to tune.
- **KV-cache quantization barely moves.** FA held on, varying only `OLLAMA_KV_CACHE_TYPE` (qwen3.6, 32k, ~16k-token prompt): f16 → **932 pp / 56.4 tg**, q8_0 → **884 / 55.2**, q4_0 → **876 / 55.6**. KV shrinks ½/¼ (640→340→180 MiB) but costs ~5–6% pp for **no tg** and a trivial saving on low-KV MoEs → stays **f16** (the old "~40% pp / 30% slower than Q4" figures were simply wrong). Re-confirmed 2026-08-27 on the **dense** `qwen3.8` (`q8_0` vs `f16`: 30.4→30.5 tg @1k, 25.8→25.3 @16k = **0%**): at usable depth the ~18 GB of *weights* dominate bytes/token, not the ~0.5 GB KV — so KV-quant is a **capacity** lever (more context room), never a speed one. It also *arms* the upstream RADV device-lost combo (`q8_0` KV + MTP + long context, llama.cpp #27076) — a second reason to leave KV at **f16** for long agentic (OpenClaw) sessions.
- **Context depth decays *gradually*:** qwen3.6 tg 2k→68, 5k→60, 35k→50, 65k→45 t/s (~1.5× to 65k), not the "7–8× collapse" once claimed.
- **Thinking is a token-volume axis, not a speed axis:** tg *rate* is unchanged think-off vs on (qwen ~61, muse-glimmer ~12.4); thinking just emits more tokens. Lowering it cuts *latency*, not throughput.
- **The dense law holds:** muse-glimmer predicted 212 ÷ (27.9B × 0.6 B) = 12.7, measured 12.
- **Nemotron caveat:** fast prefill (~1024 pp, Mamba) but dense-slow tg (~10 t/s; unoptimized Vulkan SSM) and ~30-min hangs mid-generation → removed.
- **Roster additions (2026-08-28):** `ornith-1.5:35b` (same 35B-A3B class as qwen3.6 → similar raw tg) and `gpt-oss:latest` (21B-A3.6B, MXFP4 — the fastest raw generator on the box) joined; `gemma4:31b` was dropped. What matters for a *driver* is agentic throughput through the full scaffold, measured in **§2.8** — where raw speed and usefulness diverge (gpt-oss is fastest yet the least reliable).

### 2.2 The pi agent benchmark — same real task, eight models
On 2026-08-12/13, every model got the identical seven-machine prompt at `thinking=high`. "Input" = cumulative tokens reprocessed across turns (agent-loop waste). Hard failures = tool results marked as errors.

| Model | Wall time | Tool calls | Hard failures | Cumulative input | Result | Decision |
|---|---:|---:|---:|---:|---|---|
| `gemma4:26b` | **1m16s** | **3** | 0 | **16k** | Correct core HW/OS on all 7; shallow SW; Debian counts +5 (`dpkg -l` headers) | **Keep — efficiency winner** |
| `qwen3.6:35b` | **2m17s** | 5 | 0 | 28k | Broad and useful, but wrong core counts, mislabeled MEDION, unsupported infra claims | **Keep — best daily balance** |
| `gemma4:31b` | 7m14s | 4 | 0 | 22k | Best single report: comprehensive, nearly exact; bad `kubectl`/`tmux` version switches | **Keep as slow reference** |
| `muse-glimmer:30b` | 11m04s | 19 | 1 | 141k | Highly accurate and exhaustive; recovered from a failed probe and a bad script | **Keep — careful/deep** |
| `laguna-s-2.1:q4_K_M` | 10m21s | 11 | 0* | 72k | Mostly correct but noisy, thin SW, contradictions, speculation | **Removed** |
| `laguna-xs-2.1:q4_K_M` | 11m40s | **54** | **10** | **1.03M** | Repetitive loop; arithmetic errors; wrong OS on 3/7, wrong hardware labels | **Removed** |
| `nemotron-3.5-lightning:30b` | **34m12s** | 9 | 0* | 53k | Runtime stall; omitted CPU/RAM/storage/software; localhost identity corrupted | **Removed** |
| `mistral-medium-3.5:latest` | **39m26s** | 1 | 0 tool / 1 model err | 1.5k | Never progressed past reading SSH config; no final answer | **Removed** |

`*` The harness reported success, but stderr in "successful" shell results still contained probe/auth failures — so hard-failure count alone understates bad behavior.

**Central lesson: native tg measures token production, not autonomous-work efficiency.** Laguna XS generated fastest yet wasted the most time and context; Gemma 26B and Qwen did useful work with an order of magnitude fewer turns. Evaluate agents on task completion, evidence fidelity, recovery, and total wall time — not tokens/sec.

### 2.3 Interactive vs batch
A dense reasoner (today `qwen3.8` ~20 t/s; the since-dropped `muse-glimmer` was ~12 t/s) is fine for a single deep interactive question, but the delay **compounds across an agentic loop**. It fits a batch seat where no human waits: overnight corpus jobs (summarize/classify/tag), codebase-wide passes (docs, test stubs, audits), RAG prep, one-shot "think hard about X." Rule of thumb: **interactive → fast MoE; batch or single deep question → smart dense is fine.**

### 2.4 Best-local reality and the cloud line
`qwen3.6:35b` is the best all-rounder — a strong coder near the top of the intelligence ranking (AA v4.1 = 32) *and* fast; it beat the coding-specialist `qwen3-coder-next` in real agentic tests. `muse-glimmer:30b` carries a stronger broad quality signal at ~5× the latency. `gemma4:31b` winning one inventory cautions against declaring a universal "smartest" model from a tiny sample.

Stronger-on-paper models are **cloud-only** on ollama (MiniMax-M2, GLM-5.x/4.7, DeepSeek-V4, Kimi) — running one locally needs a GGUF sideloaded into standalone llama.cpp. On independent agentic benchmarks ([SWE-Bench Pro](https://scale.com/leaderboard)), box-fitting models resolve far below vendor claims: **local agentic is "good with scaffolding," not cloud-parity.** Practical split: the hard agentic ~10% on cloud, everything else local.

**Removed models (2026-08-13, ~221 GB):** `laguna-xs` (86 t/s but 54 calls/10 fails/wrong OSes), `laguna-s` (96 GB, 11.7 t/s, noisy), `nemotron-3.5-lightning` (Vulkan SSM stalls), `mistral-medium-3.5` (2.8 t/s, no final answer). Earlier: `gpt-oss:120b` (underperformed smaller peers), `qwen3-coder-next` (lost to qwen3.6).

### 2.5 qwen3.8, and the harness dimension
`qwen3.8` shows **benchmark rank ≠ agentic reliability in a harness**: a strong raw reasoner, but its pi re-run made 26 tool calls at a **27% hard-error rate** (race conditions launching async probes, lost working dirs), ~35 min, a verbose 6,875-char report. In open-webui web-search chat the same trait shows as a long silent "thinking" gap. Mitigation: lower reasoning effort for interactive/RAG.

**The harness matters as much as the model.** The identical `muse-glimmer` task across four harnesses spanned 3× wall time and 5× tool calls on scaffolding + thinking budget alone: `codex` (16 calls / 12 min, batched, cleanest) > `copilot` (27 / 14 min) > `opencode` (67 / 22 min, literal) > `pi` at `thinking=high` (88 / 39 min, deepest but thrashy). A later retest (§3.3) sharpened it: the same pi + qwen3.6 discovery took **33 tool calls at `thinking=high` but 5–9 at medium/low** — and one high-thinking run once punted entirely before re-running fine, a caution that a single run can mislead as much as a harness can.

### 2.6 Long context
- **Runs at ollama's auto-by-VRAM default** (§1.3). With ~108 GB GTT, large windows fit (up to a model's native limit); the retained 17–23 GB models have ample KV room.
- **Deep context slows tg gradually** (§2.1): qwen3.6 ~68→45 t/s from 2k→65k. KV stays cheap on MoE/hybrids, so a large ceiling is fine to leave on — cost is paid only as the conversation deepens, and mildly.
- **Pinning a window:** `OLLAMA_CONTEXT_LENGTH` (global) or, better, a per-model Modelfile `num_ctx` (§1.3) — including for pi over `/v1`, which can't pass `num_ctx` and inherits the global.
- **⚠️ The dense-model crash at ~53k — and the one-line fix.** On RADV Vulkan a dense model (`qwen3.8`, `muse-glimmer`, `gemma4:31b`) **loses the GPU** (`ggml_vulkan: device lost on Vulkan0` / `ErrorDeviceLost`, core-dumping the runner) once context passes ~53k: a single Vulkan submit whose **`ubatch × context`** work exceeds the kernel's GPU-job watchdog — a *known upstream bug* (llama.cpp #20515/#21724), not a stale package (the box is already on the latest Mesa/kernel/firmware). It is **below the harness** — reproduced with raw `curl`, so pi *and* opencode inherit it equally, and no client-side timeout (`httpIdleTimeoutMs`) prevents it. **Fix: pin `num_batch=128`** in a per-model Modelfile (`modelfiles/qwen3.8.Modelfile`, applied as `qwen3.8`) → smaller submits stay under the watchdog. Verified stable to **122k**, ~10% slower prefill, **no** tg cost (batch only affects prefill). `num_batch` can't be set via `/v1`, so the Modelfile is the correct — and universal — layer; re-apply after any `ollama pull`. Escape hatch that dodges Vulkan entirely: the NPU (§4).

### 2.7 Sampling — and why the `-tuned` Modelfiles were reverted (2026-08-28)
Every stock tag ships baking **`temperature 1`** — the *thinking/creative* default, and the wrong default for instruction-following and tool-calling. Worse, `qwen3.6` also baked **`presence_penalty 1.5`** (a creative-writing value; Qwen's own card warns it "may result in language mixing and a slight decrease in model performance"). Stacked — maximum randomness *plus* pressure toward off-distribution tokens — that combo is the prime suspect for the OpenClaw WhatsApp failure where the model emitted the `NO_REPLY` silence sentinel instead of answering direct questions. *(The deeper cause is capability: a 3B-active MoE is weak at the meta-judgment "answer vs. stay silent"; sampling is the free lever, not a cure.)*

First attempt: dedicated per-model `-tuned` Modelfiles lowering Qwen to its official instruct profile (`temperature 0.7`, `top_p 0.80`, `top_k 20`). **That regressed reliability and was reverted.** Two lessons fell out: (1) lower temp + tighter top_p pushed the small Qwen MoEs toward *canned, low-variety* replies — worse, not better, for a chat driver; and (2) the small-N benchmark that had "measured" the improvement was itself untrustworthy — a caution that quietly recurs across this whole doc. So **the `-tuned` tags were deleted**, and each model's official sampling is now **baked directly into its own tag** via an `ollama create` param-overlay (single-owner Modelfile params, no parallel `-tuned` tags) — while `FROM` inherits template/renderer/parser so native tool-calling is untouched. Per-model settings still matter: what's right for Qwen (0.7/0.80) would be wrong for Gemma (Google's `1.0/0.95/64` "across all use cases") and for the always-reasoning models (gpt-oss `1.0/1.0`, muse-glimmer `1.0/0.95/64`). The dense crash-pinned tags (`qwen3.8`, `muse-glimmer`) keep their `num_batch 128` from §2.6.

The roster then **froze to six** (§ roster / §2.1) — later trimmed to **three** in consolidation (see the roster section) — and, crucially, model *choice* was settled not by tokens/sec or a trivia quiz but by a proper **reliability-gated agentic benchmark (§2.8)**.

The sampling change is **throughput-neutral** (tuned ≈ stock within run-to-run noise), so it was never a speed question — it was a *reliability* one, and reliability is settled properly below.

### 2.8 The fair agentic benchmark — reliability-gated (2026-08-28)

Model choice was finally decided by measuring the **job**, not tokens/sec. Every model ran through **OpenClaw's real 39-tool + persona scaffold** (`openclaw agent exec` — the scaffold *is* the test, not a bare model call), each in its true operating mode (non-thinking MoEs off; the mandatory-reasoners at low effort), **N=3 per task** for a noise floor. Six *outcome-verified* agentic tasks — read a file → report a line; refuse to fabricate a missing file; multi-step read→compute→write (verified on disk); count files; "reply only PONG"; terminate without looping — plus eff-tok/s through the scaffold and a base-smarts quiz.

| Model | Arch | Reliability (gate) | Smarts | eff tok/s |
|---|---|---|---:|---:|
| **qwen3.6:35b** | MoE | 15/15 | 6/6 | **12.4** |
| ornith-1.5:35b | MoE | 15/15 | 6/6 | 11.9 |
| gemma4:26b | MoE | 15/15 | 6/6 | 11.9 |
| muse-glimmer | dense·reason | 15/15 | 6/6 | 4.2 |
| qwen3.8 | dense | 15/15 | 6/6 | 3.5 |
| **gpt-oss** | MoE·reason | **13/15** ⚠️ | 6/6 | **17.7** |

**Five of six are flawless** — agentic competence is *table-stakes* for this roster, so reliability doesn't separate them and speed does (the fast MoEs cluster ~12 t/s; dense pays ~3× for the same competence). The exception vindicates the whole exercise: **gpt-oss is the fastest raw generator (17.7) yet the only model to break the gate** — it *fabricated* a missing-file total and botched a multi-step. **Pick on speed and you pick gpt-oss — and you're wrong**; it's kept for sandboxed use, barred from the exec-capable driver seat. (Reasoning ≠ fabrication: muse-glimmer reasons too and stayed 15/15.) Honest caveats: the top-three speed gaps are within noise, and these are *competence* tasks, not stress — separating the leaders would need a harder round. Net: **qwen3.6 / ornith are the co-equal drivers; gpt-oss stays sandboxed.**

> **↪ What consolidation then did (2026-08-30):** with the fast MoEs interchangeable on competence, the roster was trimmed to one driver — **`qwen3.6`** (it edged ornith on eff-tok/s and needed no second co-driver) — plus `gemma4:26b` (light + fallback) and `qwen3.8` demoted to an **opt-in reasoner**. `ornith`, `gpt-oss`, and `muse-glimmer` were dropped (~50 GB back). The benchmark *result* stands; the roster it fed is now three (§ roster).

---

## 3. 💻 Clients & the software stack

Two inference **engines** run side by side (ollama on the GPU, FastFlowLM on the NPU), with three **clients** on top.

| | **ollama** (GPU) | **FastFlowLM / `flm`** (NPU) |
|---|---|---|
| Silicon | iGPU (Vulkan/RADV) | XDNA NPU |
| Port / APIs | `:11434` — native `/api` + OpenAI `/v1` | `:52625` — OpenAI `/v1` + Ollama-style `/api` |
| Lifecycle | always-on **system** daemon; auto-loads on request | you run `flm serve <model>` (a **user** service here) |
| Models resident | up to **3** at once (`MAX_LOADED_MODELS=3`) | **one** at a time; swaps on request |
| `list` | **installed only** — what you've pulled | the **whole catalog** with ✅ installed / ⏬ downloadable |
| "what's loaded?" | `ollama ps` (resident, GPU split, ctx, keep-alive) | no `ps` — observe with `xrt-smi examine` |
| REPL / pull / remove | `ollama run` / `pull` / `rm` | `flm run` / `pull` / `remove` |

The verbs line up, but **`list` is the trap** — the two answer different questions:
```
$ ollama list          # ← only what's actually pulled (roster consolidated to 3 chat + 2 embed)
qwen3.6:35b · gemma4:26b · qwen3.8 · nomic-embed-text-v2-moe · nomic-embed-text

$ ollama ps            # ← what is resident right now (GPU split, context, keep-alive)
qwen3.6:35b   100% GPU   262144   Forever

$ flm list             # ← the entire downloadable catalog, install-state flagged
  - gemma4-it:e4b ✅   - qwen3.6-moe:35b-a3b ✅   - llama3.2:1b ⏬   … (37 total)
$ flm list --filter installed   # ← just the ✅ ones
```
`ollama list` = *"what do I have?"*; `flm list` = *"what could I run?"*. Consequence: FLM's `/v1/models` advertises all ~37 catalog entries, so open-webui's FLM connection is restricted to the ✅ shortlist.

**Mental model:** pick the **engine by silicon** (GPU/ollama for smart/fast/agentic; NPU/flm for a low-power parallel chat sidekick) and the **client by task** (pi for agents, open-webui for chat/RAG/images, `run` for a quick REPL).

### 3.1 pi (`ollama launch pi`) — the daily agentic harness
**Why pi holds the daily-driver seat** (a full head-to-head against qwen-code is in §3.3 — pi held the seat):
- **🔓 Local-first and open.** A terminal-native, open agent fitting the no-cloud premise. The mainstream alternatives — Claude Code, GitHub Copilot CLI, OpenAI Codex CLI — are cloud-assistant tools that only *tolerate* a local backend, built around cloud models, accounts, and telemetry.
- **🔌 Native ollama integration.** `ollama launch pi` regenerates its model list from ollama each launch, so the local roster works with no per-model wiring.
- **🪶 Minimal by design.** A lean system prompt and little per-turn ceremony (its own positioning is a "minimal coding agent"). This is about *fixed per-turn overhead*, not total spend — pi trades tokens for depth, a knob you turn down with `thinking=medium`.
- **🔎 Depth on real work.** In the four-harness comparison (§2.5) pi went furthest past a literal reading of the task; its one weakness — thrashiness at `thinking=high` — is a tunable knob, not a design flaw.
- **🧪 The alternatives fell short.** Claude Code on local ollama API-errored and was unusable; `opencode` was literal (5/7 hosts, one command each) and didn't persist its report; `codex` won the one-off benchmark but didn't hold up as a daily driver; `copilot` was competent but cloud-oriented. The one alternative that held up in a full benchmark is **qwen-code** — open and local-first like pi (§3.3) — a robust second choice, though pi matched or beat it on the Qwen models.

**Mechanics.** `ollama launch pi` auto-generates `~/.pi/agent/models.json` from ollama each launch — a **disposable cache; ollama is the source of truth** (edits are wiped; always start via `ollama launch pi`). The only maintained file is `settings.json` (`defaultModel`, thinking, theme). pi speaks OpenAI `/v1`, which can't pass `num_ctx`, so its window is ollama's global `OLLAMA_CONTEXT_LENGTH` (or a per-model Modelfile `num_ctx`). **Thinking:** pi's built-in default is `medium` — the agentic sweet spot (§3.3); note pi **persists the last-used model/thinking** back to `settings.json`, so those drift with use. **Endurance for slow (dense) models — the corrected story.** Long dense sessions *were* dying with `Stream ended without finish_reason`, and this doc once blamed pi's stream-idle timeout. That was **wrong**: the real cause is a **GPU driver crash** — RADV Vulkan `ErrorDeviceLost` at ~53k context (§2.6) — reproducible with raw `curl` below any harness. Raising pi's `httpIdleTimeoutMs` (still `900000` here) does **not** prevent it; it only guards genuine idle stalls. The actual fix lives in the *engine*: a **`num_batch=128` Modelfile pin** (`modelfiles/qwen3.8.Modelfile`, run as `qwen3.8`), after which a real pi session ran clean to **122k**. `keep_alive=-1` remains the other pillar (model + KV stay hot → each turn re-prefills only the *new* tokens, not the whole history); the MoE `qwen3.6` is still the pick when speed matters over depth. Long-session operator hygiene: run pi under **tmux** (a stray terminal `EIO` will otherwise kill the TUI) and **`/compact`** periodically (restores speed at depth, avoids silent context-shift near the cap). The only tg *increase* lever is speculative decoding, which ollama auto-enables where a model ships a multi-token-prediction head — currently just `qwen3.8` (its MTP boosts it to ~20 t/s vs a same-size non-MTP dense at ~13).

### 3.2 open-webui (Docker, host networking) + Tailscale
Runs with **`--network host`** (not `-p`), port 8181:
```bash
docker run -d --name open-webui --network host --restart always \
  -e PORT=8181 --add-host host.docker.internal:127.0.0.1 \
  -v open-webui:/app/backend/data ghcr.io/open-webui/open-webui:main
```
- **ollama link:** `--add-host host.docker.internal:127.0.0.1` maps open-webui's saved URL to localhost. With host networking, ollama is just `localhost:11434`; the NPU engine (§4) is a second OpenAI connection at `localhost:52625`.
- **Access is Tailscale-only:** `http://100.x.x.x:8181`, reachable from any tailnet device.
- 🔑 **Firewall insight — no ufw rule needed for Tailscale.** Tailscale installs its own iptables ACCEPT on `tailscale0`, so tailnet→host traffic reaches the app despite ufw's default-deny — *only because the app is host-networked*. Docker's `-p` publishing NATs the port into the FORWARD path, bypassing that accept-rule and silently dropping tailnet traffic (why an earlier `-p 3000:8080` was unreachable). LAN access hits INPUT and *does* need a rule: `sudo ufw allow in on wlan0 to any port 8181 proto tcp`. ollama stays on `127.0.0.1`; `11434` is never exposed.

### 3.3 pi vs qwen-code — the head-to-head (and a single-run cautionary tale)
`qwen-code` (the Qwen team's open, Apache-licensed agentic CLI — a Gemini-CLI fork) runs fully local against ollama (`qwen --model <m> --auth-type openai -y`). Benchmarked head-to-head against pi on the identical LAN-discovery task ("hardware/software/OS **+ current vs ideal usage/purpose**"), across the three most-used models, headless and solo. pi ran at its then-default (`thinking=high`, since removed); qwen-code at `-y`.

The first pass looked dramatic — pi *appeared* to fail the daily-driver-model (qwen3.6) cell with **zero tool calls** (it emitted a script and told the user to run it). That single run did not survive scrutiny; three reruns across thinking levels showed the "failure" was **non-reproducible noise**:

| pi + qwen3.6 | wall | tool calls | hosts | outcome |
|---|---:|---:|---:|---|
| first benchmark run | 1m11s | **0** | 0 | punted (a one-off) |
| retest, `thinking=high` | 7m15s | 33 | 7/7 | full, thorough (verbose) |
| retest, `thinking=medium` | **2m47s** | **9** | 6/7 | full, efficient |
| retest, `thinking=low` | **2m01s** | **5** | 6/7 | full, leanest |

pi + qwen3.6 is in fact **fast and reliable** (5–9 calls in ~2 min at medium/low). With that corrected, the matrix reads differently:

| Model | pi | qwen-code |
|---|---|---|
| **qwen3.6** (native) | ✅ fast — 5–9 calls / **~2 min** (medium/low), 7/7 at high | ✅ good — 14 calls / 7m21s, 7/7 |
| **gemma4:26b** | ◑ partial — 16 calls, 6/7, some "Unknown" | ◑ partial — 4 calls; localhost "unreachable", m52ad wrong |
| **qwen3.8** (native) | ✅ excellent — 27 calls / **15m**, 7/7 | ✅ excellent — 14 calls / **31m**, 7/7 |

**Verdict — pi keeps the default seat.** pi **matched or beat** qwen-code on both Qwen models (2× faster on qwen3.8; faster/leaner on qwen3.6 at medium), and the one result that suggested otherwise was single-run noise. gemma4:26b was too shallow in *either* harness (a model limit) — and qwen-code showed **no edge on the non-Qwen model**, consistent with a Qwen-tuned harness helping most on Qwen weights. qwen-code stays a **robust alternative** (its batched "one probe script piped to every host via `ssh 'bash -s'`" strategy is clean, and it never flaked) — reach for it if pi misbehaves, but it doesn't displace a fast, minimal tool that finishes in two minutes.

**Tuning that fell out:** pi's sweet spot is **`thinking=medium`** — medium (9 calls / 2m47s) and low (5 / 2m01s) do the task in a fraction of high's 33 / 7m15s, at ~1 host of depth. This *is* pi's built-in default; the box had pinned `thinking=high` in `settings.json`, since removed so pi falls back to `medium`.

*(⚠️ Methodology honesty: this section is the doc's own cautionary tale. A single run flagged pi as broken and briefly led to the wrong conclusion; only re-running it three times revealed the truth. **N=1 cells can lie** — the qwen-code cells are single runs too.)*

---

### 3.4 OpenClaw (SkaBot) — the always-on agent
The box's *proactive* layer (vs. pi/open-webui's on-demand tools): a self-hosted [OpenClaw](https://openclaw.ai/) gateway running **SkaBot**, live on **WhatsApp**, driven by the local roster over ollama's native `:11434` API. The hard-won lessons are all about making a cloud-shaped agent framework behave on local models:

- **🪫 Context sizing is the whole game — and native discovery can't do it.** OpenClaw *does* auto-discover ollama models (drop the `models.providers.ollama` block, set `OLLAMA_API_KEY` in the gateway's systemd env) — but discovery gives it **no way to set `num_ctx`, so it loads every session at its 32768 default.** With the ~20 k-token tool+persona scaffold plus a growing conversation, that window fills and replies get **guillotined at ~64 output tokens** → constant *"⚠️ Reply truncated"* and *"No reply generated."* The fix is **explicit per-model entries carrying `params.num_ctx`** (MoE 256 K, dense 128 K, `maxTokens 8192`) — i.e. discovery was tried and **rolled back**. A companion trap: running a benchmark (`agent exec`) against the live driver re-pins it to a 32 K load that `KEEP_ALIVE=-1` then freezes onto the WhatsApp session — evict + explicit `num_ctx` to cure.
- **🔑 Auth lives in the gateway's env.** Removing the models block for discovery also drops ollama's auth; a `~/.config/systemd/user/openclaw-gateway.service.d/*.conf` drop-in with `Environment=OLLAMA_API_KEY=…` is what keeps routing alive (the config `apiKey` alone doesn't reach the gateway process).
- **🧠 Reasoning per model.** `reasoning:false` on the Qwen/Gemma MoEs kills the thinking-tax over native `/api`; `gpt-oss` and `muse-glimmer` are **mandatory reasoners** (can't be turned off) → `reasoning:true`, and OpenClaw separates their thought channel so it never leaks into replies.
- **💬 WhatsApp delivery.** `channels.whatsapp.streaming.chunkMode` defaults to **`newline`**, which sends *every line* (every bullet!) as its own message — spammy. Set it to **`length`** for one message per reply. (Requires a gateway restart.)
- **🗣️ Capability awareness beats re-learning.** SkaBot repeatedly claimed "no Google access" while `gog` was fully authed — because `AGENTS.md` delegates *how tools work* to skills but never **declares** the tools exist. It even self-authors skills from its own failures (`gog-delete-recurring-series`, `fallback-web-search`), but the foundational "you already have `gog`/whisper/…" belongs in the persona, once.
- **🔒 Security.** The agent has `exec` on a live host, so **uncensored/abliterated models are barred from the driver seat** (prompt-injection→RCE with no refusal backstop); they're sandbox-only. `agentworld` was dropped outright once identified as an *abliterated environment-simulator* whose "tool fabrication" is its literal training objective.

### 3.5 Voice-to-text — whisper.cpp, hot on the iGPU
WhatsApp voice notes now transcribe **locally** (they used to go to OpenAI's cloud). ollama has **no audio endpoint** (`/api/audio` → 404), so STT can't run "on ollama" — it's a standalone whisper reached through OpenClaw's `tools.media` pipeline.

- **Engine (Arch native):** `whisper-cpp` + `ggml` + `ggml-cpu` + `ggml-vulkan`. **The gotcha:** Arch ships ggml's compute backends as *separate packages*, and `ggml-vulkan` **alone crashes** `GGML_ASSERT(device)` — it needs **`ggml-cpu` installed alongside it** for device registration. With both present the gfx1151 iGPU works and runs whisper **~12× faster than CPU** (1.1 s vs 14 s for an 11 s clip). *(This corrected an earlier "GPU broken, use CPU" dead-end — the real fix was the missing CPU backend, not the NPU.)*
- **Hot model:** `ggml-large-v3-turbo-q5_0` (548 MB, multilingual — RO/HU/EN) kept resident by a **`whisper-server` systemd user service** on the iGPU → **~300 ms/note** (vs. a per-call CLI that reloads the 548 MB model each time).
- **Format bridge:** the server decodes its upload buffer itself and wants **16 kHz mono WAV** — it does *not* ffmpeg-decode OGG (the CLI does; the server doesn't). A `~/.local/bin/whisper-hot` wrapper `ffmpeg`-converts any input → POSTs to the server → clean single-line text, with a `whisper-cli` fallback if the server is down.
- **Wiring:** OpenClaw `tools.media.models` as a **`type:"cli"` entry** pointing at `whisper-hot` — deliberately *not* an OpenAI-`baseUrl` HTTP provider, which silently fails (OpenClaw bug #9494). Verify with `openclaw infer audio transcribe --file x.ogg --json` → expect `"transport":"local"`.

---

## 4. ⚡ The NPU — FastFlowLM

The Ryzen AI Max+ 395 carries an **XDNA NPU** (`/dev/accel/accel0`, `RyzenAI-npu5`) — a separate low-power accelerator running **in parallel** with the iGPU, driven by **[FastFlowLM (FLM)](https://github.com/FastFlowLM/FastFlowLM)**, a C++ engine exposing dual APIs (OpenAI `/v1` + Ollama `/api`) on `:52625` as a systemd user service. Observe it with `xrt-smi examine` — amdgpu tooling can't see the NPU.

**Role — a low-power parallel chat sidekick, not an agent.** It serves **`gemma4-it:e4b`** (4B) for web-search chat in open-webui, alongside the GPU LLMs without competing for GPU memory (~10 GB system RAM). Not used for agentic work: small models bail on multi-step loops — a gemma-e4b pi run made **1** tool call where the GPU `gemma4:26b` made **88**.

**Why a 4B on the NPU rather than the smart 35B:** for RAG chat, retrieval supplies the facts (erasing most of a 35B's knowledge edge → the job shrinks to synthesis, which a grounded 4B does about as well), and RAG stuffs 20–50k tokens/turn so *prefill* dominates — the 4B prefills ~2.7× faster on the NPU. The split: **smart web-search chat → `qwen3.6` on the GPU; low-power parallel RAG chat → `gemma4-it:e4b` on the NPU.** The 35B-class `qwen3.6-moe` remains the smartest NPU-servable model, reachable via hotswap.

**Configuration** — `~/.config/systemd/user/flm.service`:
```
ExecStart=/usr/bin/flm serve gemma4-it:e4b --ctx-len 65536 --pmode turbo --prefill-chunk-len 32768
```
- **Hotswap:** the `serve` arg is only the boot default — any installed model loads on demand (one resident at a time), so the open-webui dropdown "just works."
- **Prerequisite:** `RLIMIT_MEMLOCK` unlimited (via `/etc/security/limits.d` + systemd `conf.d` drop-ins) — FLM won't load otherwise.
- **Tuning (A/B-measured):** `--prefill-chunk-len 32768` gives the best prefill (~15% over default); `--pmode` makes no measurable difference; `--ctx-len` is nearly free (KV scales with actual tokens). Trimmed 256K→64K once the everything-hot budget got tight (§6); a genuine 256K window is available by hotswapping `qwen3.6-moe`.

**Delegating to the NPU as a *subagent*** (built 2026-08-24 — full write-up in [`SUBAGENTS.md`](SUBAGENTS.md)). The "not an agent" caveat above is about the NPU as a *primary* agent. As a *subagent* it's viable: pi's official `subagent` extension lets the GPU master delegate small, self-contained clerical tasks (summarize / classify / extract) to a `handyman` agent pinned to `flm/gemma4-it:e4b` on the NPU — separate silicon, in parallel, zero iGPU contention. Additive and reversible (`pi-npu-doctor --undo`). ⚠️ On a no-per-token-cost box the payoff is *parallelism*, not token savings, and the spawn+NPU round-trip may be slower than doing a small task inline — **unbenchmarked**, so keep it a documented capability, not a reflex.

---

## 5. 🎨 Image generation & editing — stable-diffusion.cpp on Vulkan

ollama can't generate images (its experimental image-gen is macOS/MLX only; the Linux build 404s `/images/generations`). The image stack is the visual twin of the ollama-on-Vulkan decision: **[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) on RADV Vulkan** — no ROCm, no PyTorch. (ComfyUI would need ROCm-PyTorch on gfx1151 — fragile, GPU-hang history; see §7.)

**Install — official prebuilt.** The AUR `stable-diffusion.cpp-vulkan-git` failed to compile (`ggml_quantize_i8_convrot` undeclared = ggml symbol skew); the prebuilt Ubuntu binary runs on Arch (newer glibc):
```bash
# github.com/leejet/stable-diffusion.cpp releases: sd-*-bin-Linux-Ubuntu-24.04-x86_64-vulkan.zip
mkdir -p ~/.local/opt/sdcpp ~/.local/share/sdcpp/models
unzip sd-*-vulkan.zip -d ~/.local/opt/sdcpp        # ships sd-cli + sd-server + libggml-vulkan.so
printf '#!/bin/bash\nexec env LD_LIBRARY_PATH="$HOME/.local/opt/sdcpp" "$HOME/.local/opt/sdcpp/%s" "$@"\n' sd-cli    > ~/.local/bin/sd-cli
printf '#!/bin/bash\nexec env LD_LIBRARY_PATH="$HOME/.local/opt/sdcpp" "$HOME/.local/opt/sdcpp/%s" "$@"\n' sd-server > ~/.local/bin/sd-server
chmod +x ~/.local/bin/sd-cli ~/.local/bin/sd-server
sd-cli --list-devices    # shows:  Vulkan0  AMD Radeon 8060S Graphics (RADV STRIX_HALO)
```

**Generation — systemd user service.** `sd-server` natively exposes the **AUTOMATIC1111 `sdapi`**, so open-webui needs no shim. `~/.config/systemd/user/sd-server.service` serves **FLUX.1-dev Q8**:
```ini
[Service]
Environment=LD_LIBRARY_PATH=%h/.local/opt/sdcpp
ExecStart=%h/.local/opt/sdcpp/sd-server \
  --diffusion-model %h/.local/share/sdcpp/models/flux/flux1-dev-q8_0.gguf \
  --vae %h/.local/share/sdcpp/models/flux/ae.safetensors \
  --clip_l %h/.local/share/sdcpp/models/flux/clip_l.safetensors \
  --t5xxl %h/.local/share/sdcpp/models/flux/t5xxl_fp16.safetensors \
  --diffusion-fa --listen-ip 127.0.0.1 --listen-port 7860
Restart=on-failure
```
`--diffusion-fa` matters — it ~halved sampling time *and* cured a Vulkan pinned-memory `ErrorOutOfDeviceMemory` warning. ~23 GB resident.

**Model files** (GGUF, ungated re-hosts — BFL's repos are gated; ~23 GB): `flux1-dev-q8_0.gguf` 12.8 GB ([leejet/FLUX.1-dev-gguf](https://huggingface.co/leejet/FLUX.1-dev-gguf)) · `t5xxl_fp16` 9.8 GB + `clip_l` ([comfyanonymous/flux_text_encoders](https://huggingface.co/comfyanonymous/flux_text_encoders)) · `ae.safetensors` VAE ([ffxvs/vae-flux](https://huggingface.co/ffxvs/vae-flux)), in `~/.local/share/sdcpp/models/flux/`.

**open-webui wiring** — built-in AUTOMATIC1111 engine → `localhost:7860`:
- `image_generation.engine = "automatic1111"` · `…base_url = "http://127.0.0.1:7860"` · `model = "flux1-dev-q8_0"` · `steps = 20` · `768x768`
- ⚠️ **`cfg_scale = 1` is critical, or FLUX comes out blurry/washed.** FLUX.1-dev is guidance-distilled; sd-server defaults `--cfg-scale` to **7** and open-webui sends none → soft/overexposed. Force it via `image_generation.automatic1111.api_params = {"cfg_scale": 1}` (open-webui merges `api_params` into the txt2img request). `--guidance` already defaults to 3.5 (correct).

**Measured (FLUX.1-dev Q8, iGPU/Vulkan, flash-attn, 20 steps):** 512² ≈ 45 s · **768² ≈ 99 s** · 1024² ≈ 3 min. A 12B model, a large jump over SD 1.5, at ~min/image. **SD 1.5** (~12 s/512²) kept as a fast fallback.

**Editing — two CLI helpers on FLUX.1-Kontext-dev** (12B instruction-edit; shares VAE/CLIP/T5). open-webui's edit endpoint only branches `openai`/`gemini`/`comfyui`, so editing lives in the CLI. Both keep the input's exact size (render native, long-side capped at 1536, fit to input dims; `--cfg-scale 1.0 --guidance 2.5 --steps 28 --diffusion-fa`):
```bash
sd-edit   in.png "<instruction>" out.png [cap]   # whole-image transform
sd-insert in.png "<instruction>" out.png [cap]   # SURGICAL: only the changed region differs
```
- **`sd-edit`** — Kontext re-renders the whole frame (rest softens/drifts). For global/style changes.
- **`sd-insert`** — mask-free surgical edit: runs the Kontext edit, then diff-composites the ORIGINAL back everywhere the edit barely changed (PIL `ImageChops.difference` > thresh → dilate/feather → `Image.composite`) → only the edited region differs; the rest stays pixel-identical. Prints a "changed area %" (a moustache = 3.3%) and keeps a `-raw.png`.

**Prompting for realism:** describe MATERIAL + LIGHT ("fine individual hairs, dark-brown, matched lighting"), name the target, add "keep everything else unchanged"; avoid "drawn/wavy/cartoon". Speed: ~7 min @1024, ~16 min @1536 — iterate at 1024, render the keeper at 1536. **Other models** swap the same way: Z-Image Turbo (6B, fast), SDXL, Qwen-Image (20B, best in-image text), FLUX.2-dev/klein.

---

## 6. 🛠️ Operational notes & gotchas

- ⚠️ **`rocm-smi` power/clock readouts are unreliable.** It warns "low-power state" and shows N/A even at 100 W / 96% busy — it can't read the Strix Halo SMU. Use amdgpu sysfs + lm_sensors:
  - `cat /sys/class/drm/card1/device/gpu_busy_percent` — utilization
  - `sensors | grep PPT` — SoC power (~15 W idle → ~100 W load)
  - `cat /sys/class/drm/card1/device/mem_info_gtt_used` — GPU memory in use
- **Memory budget with everything hot.** The resident models (~34–41 GB — up to three now, `MAX_LOADED_MODELS=3`: e.g. qwen3.6 23 + gemma4 17 + nomic 1) + sd-server FLUX (~21 GB idle) + NPU model (~10 GB) + OS still fit (~80 GB used / ~41 GB free); KV grows with *active* context, but `NUM_PARALLEL=1` caps it to one session's window at a time. The trap: **sd-server retains ~22 GB of compute buffers after a generation** (a one-time graph workspace, freed only on restart) — with everything else resident, that tips the box into swap. A **`sd-reclaim.timer`** (systemd user, 10 min) restarts sd-server when idle >20 min and holding the bloat — hot in use, lean when idle.
- **GTT "used" lingers after unload** — the TTM page pool retains freed pages (reclaimable under pressure). `OLLAMA_GPU_OVERHEAD` reserves headroom if the desktop is squeezed.
- ⚠️ **CPU-instead-of-GPU — two Vulkan gotchas:** (1) missing `OLLAMA_IGPU_ENABLE=1` → iGPU dropped → CPU; (2) `GGML_VK_VISIBLE_DEVICES` as a multi-index list → enumerator core-dumps → CPU. Fix: `OLLAMA_VULKAN=1` + `OLLAMA_IGPU_ENABLE=1`, `GGML_VK_VISIBLE_DEVICES` unset. Diagnostic: **100% CPU = backend failed; a partial split = model didn't fit.** (`nvidia_icd.json` is a harmless red herring — hyprland/steam depend on it.)
- **`install.sh` re-enables the system service.** After each upgrade the `override.conf` drop-in and models persist; `ollama ps` confirms the GPU came back.
- **linux-firmware caution:** a late-2025 MES firmware caused GPU page faults with ROCm on gfx1151. If inference breaks after a firmware update, downgrade `linux-firmware` first.
- **Escape hatch:** the sharpest gfx1151 work (rocWMMA FA, newest Vulkan, sideloaded GGUFs) lands in **standalone llama.cpp** before ollama.

---

## 7. 🚫 Evaluated & rejected

| Tweak / option | Verdict |
|---|---|
| `amd_iommu=off` | <2% tg gain; disables the XDNA NPU + USB4 DMA protection. |
| `iommu=pt` | Measured no-op on Strix Halo. |
| `amdgpu.gttsize` | Deprecated — `ttm.pages_limit` instead. |
| 90–96 GB BIOS VRAM carve | Worse than GTT: caps GPU memory lower, starves the OS, no live resize. tg is bandwidth-limited regardless. |
| `HSA_OVERRIDE_GFX_VERSION` | Unneeded with current ROCm; irrelevant on Vulkan. |
| CPU governor tweaks | Already performance EPP; tg is bandwidth-bound. |
| Quantized KV cache (`q8_0`/`q4_0`) | Measured (§2.1): engages with FA on and halves/quarters KV, but ~5–6% pp for **no tg gain** on low-KV MoEs — nothing to save. Left at f16. |
| Manual `OLLAMA_FLASH_ATTENTION=1` | Redundant on 0.32.13 — engine already launches `--flash-attn auto`; A/B ±2%. |
| ollama in Docker (ROCm images) | Broken on Strix Halo — ollama runs native. |
| AUR `ollama-vulkan` / `-bin` | Lags official (new models won't pull); its config crashed Vulkan (`GGML_VK_VISIBLE_DEVICES=0,1,2,3`). |
| ollama Vulkan → ROCm | *(⚠️ time-sensitive — re-test)* gfx1151 mid-2026: ~+20% pp but **~−25% tg** (the bottleneck); no official gfx1151 ROCm. Vulkan wins for generation **today** — most likely assumption to be overturned by a ROCm release. |
| Ubuntu ("AMD's official distro") | Arch kernel/Mesa (7.1.x / 26.1.x) is **newer than Ubuntu 26.04 LTS**; gfx1151 ROCm unsupported on any distro; the NPU already works. A downgrade for this chip. |
| ollama for image generation | Experimental image-gen is macOS/MLX only; Linux 404s. sd.cpp-Vulkan instead (§5). |
| ComfyUI for image generation | PyTorch → ROCm-only on gfx1151; GPU-hang history. sd.cpp-Vulkan instead, unless the full node/LoRA/ControlNet ecosystem is required (then the [`comfyui-gfx1151`](https://github.com/IgnatBeresnev/comfyui-gfx1151) ROCm Docker). |
| [FreeToken](https://github.com/FlashML-org/FreeToken) (edge MoE co-exec engine) | N/A here — **NVIDIA-only** (RTX 30/40/50); its CPU↔GPU expert-offload thesis is moot on a unified-memory APU (no VRAM/RAM split to optimize), and it targets huge **MoE**, not our slow *dense* qwen3.8. |
| eGPU (external NVIDIA GPU) | **Viable future path, parked** — see sidenote ↓. |

> **↪ Sidenote — the eGPU escape hatch (considered 2026-09-01, not adopted).** The two chronic pains are both consequences of *this* silicon: dense qwen3.8 at ~9 t/s (the ~212 GB/s bandwidth ceiling) and RADV `ErrorDeviceLost` crashes. A discrete **24 GB NVIDIA eGPU** (3090/4090, ~1000 GB/s) fixes both — qwen3.8 (16 GB, fits) → **~45 t/s (~5×)**, prefill much faster, and **CUDA is crash-free** (no RADV). The eGPU link (USB4/OCuLink) is only a one-time weight-load cost, not per-token, so it isn't the bottleneck. **Best config = hybrid:** keep qwen3.6 on the iGPU (~57 t/s, fine), move qwen3.8 to the eGPU. **The catch:** it caps GPU-resident models to ~24 GB — surrendering this box's whole *128 GB unified-memory, run-huge-models* thesis — plus cost (~$900–2k), a USB4/OCuLink port (**verify on the EVO-X2**; OCuLink > USB4 for load speed), NVIDIA-on-Linux + eGPU-hotplug friction, and a bulky enclosure. **Verdict:** worth it *only if* fast + stable qwen3.8-class inference matters more than big-model capacity — and since we've trimmed to ≤24 GB models anyway, it aligns with actual usage. Bookmarked, not bought.

---

## 8. 📚 References
- [Strix Halo homelab wiki](https://strixhalo.wiki) · [llm-tracker.info — Strix Halo](https://llm-tracker.info/_TOORG/Strix-Halo) · [kyuz0/amd-strix-halo-toolboxes](https://github.com/kyuz0/amd-strix-halo-toolboxes)
- [Jeff Geerling — VRAM allocation on AMD AI APUs under Linux](https://www.jeffgeerling.com/blog)
- [ollama GPU docs](https://github.com/ollama/ollama/blob/main/docs/gpu.md) · [llama.cpp Vulkan flash-attention PR #19625](https://github.com/ggml-org/llama.cpp/pull/19625) · ROCm gfx1151 gpt-oss deadlock reports ([ollama #16480](https://github.com/ollama/ollama/issues/16480), [ROCm #6027](https://github.com/ROCm/ROCm/issues/6027))
- [stable-diffusion.cpp (leejet)](https://github.com/leejet/stable-diffusion.cpp) · [FastFlowLM](https://github.com/FastFlowLM/FastFlowLM) · [Artificial Analysis](https://artificialanalysis.ai) · [Scale SWE-Bench Pro leaderboard](https://scale.com/leaderboard)

*Verified on this box: official ollama 0.33.2 (bundled Vulkan/RADV, `--flash-attn auto`) + FastFlowLM (XDNA NPU) + stable-diffusion.cpp Vulkan + whisper.cpp Vulkan (STT) + OpenClaw (agent runtime, qwen3.6 driver + opt-in qwen3.8 `reasoner`), 2026-08-30. See `JOURNAL.md` for the full build history + postmortem and `BENCHMARKING.md` for measured agentic results.*
