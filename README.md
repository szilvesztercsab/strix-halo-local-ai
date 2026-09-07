# 🤖 Local AI on a Mini-PC — GMKtec EVO-X2 (Strix Halo)

A self-hosted local-AI workstation on a **GMKtec EVO-X2** (AMD Ryzen AI Max+ 395 "Strix Halo", 128 GB unified memory) running **Omarchy / Arch Linux** — local LLMs, a second inference engine on the NPU, STT, and image generation, all on **Vulkan (RADV)** with **no cloud dependency and no ROCm**.

This doc is two things: a **feasibility study** — what runs, how fast, and how reliably it does real agentic work on this hardware — and a **field guide** to making Arch Linux, AMD Strix Halo (`gfx1151` iGPU + XDNA NPU), and local AI cooperate. Its **primary purpose is evaluating local *agentic* coding assistance**; chat/RAG, image generation, and the NPU sidekick were explored second. It is **not a model-intelligence ranking** — for that, use [Artificial Analysis](https://artificialanalysis.ai/).

**Reference stack (current):** **`llama.cpp`** (Vulkan/RADV — the AUR `llama.cpp-vulkan-bin` prebuilt since 2026-09-03) serving the agent models to **`pi`** (terminal) and **`pi-web`** (web UI) · **OpenWebUI** on all-local backends (SearXNG search · whisper STT · FLUX image · NPU chat) · **FastFlowLM** on the NPU · **stable-diffusion.cpp** on Vulkan for images · **whisper.cpp** on Vulkan for STT. *(ollama was removed 2026-09-02 once nothing consumed it — earlier iterations used it for OpenWebUI and an OpenClaw WhatsApp agent; both retired.)*

> ⚠️ **A moving target — read the date first.** This is a snapshot of a fast-moving stack (verified 2026-09-04, see footer). Several load-bearing choices are workarounds for *today's* gaps — above all **avoiding ROCm on gfx1151**, done only because of specific unresolved bugs (rocWMMA flash-attention deadlocks, slower generation, no official support). ROCm may since have closed those gaps and could **simplify or replace** this whole Vulkan approach. The same caution applies to model choices and llama.cpp/Mesa defaults (this doc already had to self-correct on flash attention and KV cache as versions moved). Re-verify the *time-sensitive* assumptions — start with **§1.2** (Vulkan vs ROCm) and **§7** — before replicating.

---

## 🔄 Current state (2026-09-04)

The canonical port/topology table. **This supersedes every `:8081=qwen3.8` / `:8090=qwen3.6` or `llama-cpp*`-provider mention anywhere in this repo** (units/providers renamed + ports swapped 2026-09-04).

| Port | What | Unit / how | Notes |
|---|---|---|---|
| `:8090` | llama-server — **qwen3.8** (dense 27B reasoner, **pi default**) | `llama-qwen3.8.service` | pi provider `llama-qwen3.8` · vision `--mmproj` · reasoning unbounded |
| `:8081` | llama-server — **qwen3.6** (MoE 35B-A3B driver) | `llama-qwen3.6.service` | pi provider `llama-qwen3.6` · vision `--mmproj` · `--reasoning-budget 2048` AFK runaway-guard |
| `:8080` | whisper-server (STT, OpenAI route) | systemd user | `ggml-large-v3-turbo-q5_0` hot, ~300 ms/note (§3.5) |
| `:7860` | sd-server (FLUX.1-dev, AUTOMATIC1111 sdapi) | systemd user | `sd-reclaim.timer` reclaims its ~22 GB post-gen bloat (§5, §6) |
| `:8888` | SearXNG (Docker) | docker | OpenWebUI web-search (fixed 2026-09-03, below) |
| `:52625` | FastFlowLM (XDNA NPU) | `flm.service` (user) | `gemma4-it:e4b` · OpenAI `/v1` + Ollama `/api` (§4) |
| `:8181` | OpenWebUI (Docker, host-net) | docker | Tailscale-only: `http://100.x.x.x:8181` (§3.2) |
| ~~`:11434`~~ | ~~ollama~~ | **removed 2026-09-02** | historical → [JOURNAL.md](JOURNAL.md) |
| `:8091` / `:8092` | SWA experiment / MTP test servers | retired | [gemma4-swa/](gemma4-swa/README.md) · `mtp-test.log` |

```mermaid
flowchart LR
  subgraph iGPU["iGPU — Vulkan/RADV, ~105–108 GiB GTT"]
    Q38["llama-qwen3.8 :8090<br/>qwen3.8 dense 27B reasoner"]
    Q36["llama-qwen3.6 :8081<br/>qwen3.6 MoE 35B-A3B driver"]
    W["whisper-server :8080 (STT)"]
    S["sd-server :7860 (FLUX.1-dev)"]
  end
  subgraph NPU["XDNA NPU — ~10 GB RAM, parallel"]
    F["FastFlowLM :52625<br/>gemma4-it:e4b"]
  end
  X["SearXNG :8888 (Docker)"]
  PI["pi / pi-web (systemd services)"]
  OW["OpenWebUI :8181 (Tailscale-only)"]
  PI -->|"provider llama-qwen3.8 (default)"| Q38
  PI -->|"provider llama-qwen3.6"| Q36
  OW -->|"chat (OpenAI /v1)"| F
  OW -->|"STT (OpenAI route)"| W
  OW -->|"images (A1111 sdapi)"| S
  OW -->|"web-search"| X
```

- **📦 Both llama servers run the AUR prebuilt `llama.cpp-vulkan-bin`** (`/usr/bin/llama-server`, build b10453) — the box no longer builds llama.cpp from source. For most of this doc's life we *did* build from git master; that build's entire reason (the [PR #24872](https://github.com/ggml-org/llama.cpp/pull/24872) RADV device-lost fix) is now in every current prebuilt, so on 2026-09-03 both units were migrated to the AUR package — validated first by a **64,326-token prefill clean straight through the old 53–62k device-lost zone** (decode parity ~9.5 t/s) plus a clean real pi session, then migrated **one server at a time** (never both down); the hand-built `~/.local/opt/llamacpp-vulkan` tree (713 MB) was removed. Deliberately **not** `IgnorePkg`-pinned → `yay -Syu` pulls new builds; re-verify after an update (smoke + long-context check) and never let the runtime drop below the #24872 fix. (Official `extra/llama-cpp` is CPU-only 0.2.0 — unusable; the AUR Vulkan prebuilt is the maintained path.) Full record: [JOURNAL.md](JOURNAL.md).
- **🪦 ollama is fully decommissioned** (binary, `/usr/local` libs, `~/.ollama`, user, `ollama.service` unit) + ~10 GB of concluded ROCm/Vulkan toolbox Docker images reclaimed. **OpenWebUI runs 100% local:** STT→whisper-server `:8080` (OpenAI route) · image gen/edit→sd-server `:7860` (FLUX.1-dev, A1111 API) · web-search→SearXNG `:8888` · TTS→browser Web Speech API · NPU chat→`gemma4-it:e4b` (FLM `:52625`).
- **⚡ Measured live:** qwen3.8 **~9.5 t/s** (dense, bandwidth-bound) vs qwen3.6 **~42–47 t/s** (MoE) — the default qwen3.8 is the source of interactive "Working…" latency; switch to qwen3.6 for snappy turns.
- **🔎 Web-search (fixed 2026-09-03):** the long-standing flaky/geo-skewed search was **our own config** — `keep_only: [bing, mojeek, wikipedia, wikidata]` excluded **`google cse`**, the one engine this IP can actually reach (keyless public Custom-Search endpoint, no quota). `use_default_settings: true` restored it → correct, fast (~0.5 s), geo-skew gone. The *scrapers* remain IP-blocked (CAPTCHA/429/403), so google cse is a **single working leg** — an API-key second engine (Tavily/Serper/keyed cse) is the future redundancy upgrade, not an urgent need. Memory: `searxng-web-search-config`. Full record: [JOURNAL.md](JOURNAL.md).
- **🔄 Harness pivot (2026-08-31, still true):** the agentic harness moved off **OpenClaw** (retired — POC; config sprawled across ~6 stores, a persistent docs-vs-reality gap) to **`pi` + `pi-web`** as systemd services on llama.cpp. The pivot's pre-swap topology (qwen3.6 `:8090` / qwen3.8 `:8081`, engine = git-master build, ollama backing OpenWebUI) is historical — the table above is current. The OpenClaw POC seeded **`OpsBit`** (WIP autonomous ops & observability assistant; core lessons: observe-the-agent-itself, hard runaway guards, context-as-a-resource, model-tier = tool-calling ability, scoped tool surfaces, single-source observable state). Full arc + postmortem: [JOURNAL.md](JOURNAL.md).
- **🔧 llama.cpp tuning (settled on gfx1151):** keep dense `-ub 512` + 262K context + Qwen3 sampling (temp 0.6 / top-p 0.95 / top-k 20 / min-p 0); dropped as net-negative — `-ctk/-ctv q8_0` KV (tanked MoE decode 57→37 t/s), `--poll 0`, `-t 8`, `RADV_PERFTEST=nogttspill`, speculative decoding (erratic 16.5↔4.74 t/s). Measured decode: MoE ~57–62 t/s, dense ~11–12 t/s; dense prefill ~330 t/s @ `-ub 512`. Full keep/drop table: [BENCHMARKING.md](BENCHMARKING.md).

---

## ⚡ TL;DR

- **The box:** GMKtec EVO-X2 — AMD Ryzen AI Max+ 395 "Strix Halo", 128 GB unified LPDDR5X (~212 GB/s), Arch/Omarchy. **One memory pool shared by CPU + iGPU + NPU** — the feature that lets a cheap integrated GPU hold models bigger than any consumer discrete card can.
- **The point:** run local **agentic coding** (and more) entirely on-device, on **Vulkan — no ROCm, no cloud**.
- **The one rule:** generation speed ≈ 212 GB/s ÷ active-bytes-per-token → favour **low-active MoE** models (fast) over dense (slow). RAM headroom ≠ speed.
- **The roster:** `qwen3.6:35b` (MoE 35B-A3B, ~57–62 t/s) — the reliability-gated agentic-benchmark winner, the fast interactive/agentic driver; `qwen3.8` (dense 27B) — the **reasoner**, current pi default for quality-over-latency work; `gemma4:26b` — fast structured + vision + light chat (OpenWebUI fallback); a 4B chat sidekick on the **NPU** in parallel. *(OpenClaw/SkaBot on WhatsApp was the earlier harness — a POC, retired 2026-08-31.)*
- **🟢 Working today:** coding/agentic LLMs · web UI with RAG + web-search · image generation & editing (FLUX on Vulkan) · local STT · Tailscale access from anywhere.
- **🔑 Headline findings:** tokens/sec ≠ tasks/sec (**the harness matters as much as the model**); flash-attention is auto-on and KV-quant buys nothing here; a single benchmark run *can* lie (we caught one); local agentic is **"good with scaffolding"** — ~90% of tasks local, the hard ~10% still cloud.
- **Verdict:** a 128 GB unified-memory mini-PC is a genuinely capable, private, always-on local-AI workstation for the money — with caveats that are mostly AMD-on-Linux growing pains.

---

# 🗺️ Part I — The high-level view

## 🖥️ The machine, and why this one

| Component | Detail |
|---|---|
| CPU | AMD Ryzen AI Max+ 395, 16C/32T, `amd-pstate-epp` (performance EPP) |
| GPU | Integrated Radeon 8060S, arch `gfx1151` (RDNA 3.5), `amdgpu` driver |
| NPU | XDNA (`RyzenAI-npu5`), `/dev/accel/accel0` — a separate low-power accelerator (§4) |
| Memory | 128 GB unified LPDDR5X; **~212 GB/s** measured (~83% of 256 theoretical) — the hard tg ceiling |
| Storage | 2 TB NVMe, LUKS → btrfs (`compress=zstd:3`) |
| Power | Balanced 85 W TDP is the sweet spot (tg is bandwidth-bound; 120 W buys only ~3% pp for heat/noise) |

Why this box:

| Bet | Why |
|---|---|
| 🧩 **Unified on-chip memory** | CPU, iGPU, NPU share one 128 GB pool — a low-cost iGPU holds models that would otherwise need a multi-GPU rig with far more VRAM than any consumer card (24–32 GB). The same architectural bet Apple Silicon makes. |
| 🐧 **Near OOTB Linux** | `amdgpu` + Mesa/RADV Vulkan run on a current Arch kernel with minimal fuss (one kernel param + two env vars), versus the historically thornier Nvidia-on-Linux path. AMD's local-AI software position is improving fast. |
| 🍎 **Why not Apple** | A comparable unified-memory Mac would skip some driver headaches, but its price is prohibitive here, and macOS doesn't translate to **cloud hosting** (a possible future direction) — a Linux box does. |
| 🖥️ **Why not a discrete-GPU tower** | Fitting a 70B-plus model onto 24–32 GB cards means multi-GPU cost/complexity or heavy quantization; one 128 GB unified box is simpler and cheaper — at the bandwidth cost the "one rule" centers on. |

## ✅ What it can do

| Capability | Tool | Backend | Status |
|---|---|---|---|
| LLM chat / coding / agentic | llama.cpp (qwen3.6, qwen3.8) | Vulkan/RADV, 100% iGPU | 🟢 in use (pi/pi-web) |
| Low-power parallel chat | FastFlowLM (gemma4-it:e4b) | **XDNA NPU** | 🟢 in use (open-webui) |
| Agent harness (terminal + web) | **`pi`** + **`pi-web`** | llama.cpp `/v1` | 🟢 in use |
| ~~Always-on WhatsApp agent~~ | ~~OpenClaw / SkaBot~~ | ~~ollama `/api`~~ | ⚪ retired (POC, §3.4) |
| Terminal coding agent | pi (default) · qwen-code (alternative) | llama.cpp `/v1` | 🟢 in use |
| Voice-to-text (STT) | whisper.cpp `large-v3-turbo` (hot server) | Vulkan/RADV, iGPU | 🟢 in use — WhatsApp notes (§3.5) |
| Web UI (chat, RAG / web-search) | open-webui (Docker, host-net) | all-local backends | 🟢 Tailscale-only |
| Image generation | stable-diffusion.cpp / FLUX.1-dev | Vulkan/RADV, iGPU | 🟢 in use (open-webui) |
| Image editing (whole + surgical) | FLUX.1-Kontext-dev (`sd-edit`, `sd-insert`) | Vulkan/RADV, iGPU | 🟢 in use (CLI) |
| Access from anywhere | Tailscale | — | 🟢 in use |

Every workload runs on the single 128 GB unified pool shared by CPU, iGPU, and NPU — the architectural feature that makes a mini-PC punch far above a discrete-GPU card for large-model inference.

## 📏 The one rule that governs everything

**Token-generation speed ≈ memory bandwidth (~212 GB/s) ÷ active-bytes-per-token.** This single fact drives every model and configuration decision:

- **🐢 Dense models are slow** — every token streams *all* weights (a dense ~128B at ~80 GB → ~2.8 t/s; a dense ~28B at ~17 GB → ~12 t/s).
- **🐇 Low-active MoE models can be fast** — only selected experts stream, though attention/routing/shared layers still scale with total size. A 3B-active model at a modest ~30–40B total is fast here; a huge-total MoE still behaves dense-like.
- **📦 RAM headroom does not buy speed** — a *streaming* limit, not a capacity one. Free memory lets you *load* a bigger model; it can't make a dense one generate faster.
- **⏱️ Prompt-processing (pp) is compute-bound and fast** (hundreds of t/s); **generation (tg) is bandwidth-bound and the bottleneck.** Ingesting big prompts / RAG payloads is cheap; producing tokens is the wait.

**The speed/intelligence frontier:** *fast* needs few active params; *smart* needs many total params. MoE reconciles them (many total, few active) — the sweet spot here. Cloud models are smart *and* fast only because datacenter GPUs have 15–40× this bandwidth; at ~212 GB/s you pick a point on the curve.

## 🧠 The model roster at a glance

A six-model roster was benchmarked (2026-08-28) and then **consolidated to three chat models** (2026-08-30): the benchmark showed the fast MoEs were interchangeable on competence, so the extras earned back their ~50 GB. The **live roster**:

| Role | Model | Type | Speed (solo tg) | Use it for |
|---|---|---|---|---|
| **Fast driver** | `qwen3.6:35b` | MoE 35B-A3B | ~57–62 t/s | Everything interactive/agentic — the reliability-gated agentic-benchmark winner; flawless on the gate |
| **Reasoner (pi default)** | `qwen3.8` | dense 27B (MTP) | ~20 t/s (MTP) · ~9.5 live | Hard reasoning — quality > latency; the current pi default (Current state). Crash-pinned `num_batch 128` in the ollama era (§2.5) |
| **Fast structured + vision + light chat** | `gemma4:26b` | MoE 25B-A4B | ~46 t/s | Extraction/inventory, vision, fun chat; the driver's fallback |
| **Embeddings** | `nomic-embed-text-v2-moe` (+`nomic-embed-text`) | MoE embed | — | RAG search, on the iGPU |

Plus a 4B chat model (`gemma4-it:e4b`) on the **NPU** (§4) — separate silicon, in parallel.

**Routing:** `qwen3.6` for interactive/agentic/chat when speed matters · `qwen3.8` when quality > latency (pi default) · `gemma4:26b` for fast structured jobs + vision + light chat + fallback. Full measured performance, the reliability-gated benchmark, and every benchmarked candidate (18-model ranked table): [BENCHMARKING.md](BENCHMARKING.md). Official sampling is baked per model (§2.6).

**Dropped in the 2026-08-30 consolidation:** `ornith-1.5:35b`, `gpt-oss`, `muse-glimmer` (recipes saved in `dropped-modelfiles/`, ~50 GB reclaimed). Dropped earlier: `gemma4:31b`, `qwen3-coder`, the small `ornith-1.5:9b` / `gemma4:e4b`, and several **uncensored** merges (agentworld, HauhauCS, DavidAU, tinyrick) barred from an `exec`-capable agent.

## 🔑 What we learned — the key findings

- **🟢 Vulkan beats ROCm here — measured, not assumed.** A clean 2026-08-29 A/B on gemma4-26B-A4B: **Vulkan +8.5% prefill, +13% decode** — ROCm is a regression for our (all-MoE) hot roster. *(§1.2; the verdict + reversible experiment: [rocm-experiment/](rocm-experiment/README.md).)*
- **🤖 The harness matters as much as the model.** The same weights spanned 3–5× in wall-time and tool-calls across agent harnesses. **pi** (fast, minimal) is the daily driver; **qwen-code** a robust alternative; pi's sweet spot is `thinking=medium`. And a single run can mislead — one pi cell "failed" spectacularly, then re-ran fine three times. *(§3.3; numbers: [BENCHMARKING.md](BENCHMARKING.md).)*
- **🛡️ The long-session ceiling was a GPU driver bug, not the harness.** Long dense sessions silently died with `Stream ended without finish_reason` — traced (via raw `curl`, *below* any client) to an AMD RADV Vulkan crash (`ErrorDeviceLost`) at ~53k context, a known upstream bug. Ollama-era fix: a `num_batch=128` Modelfile pin, stable to **122k**. Current fix: upstream PR #24872. *Slow-but-smart only became usable once it was also stable.* *(§2.5.)*
- **📉 tokens/sec ≠ tasks/sec.** The fastest generator on the box (Laguna-XS, 86 t/s) *wasted* the most time in the agent loop (54 calls, wrong answers). Route agents by task completion, not tg. *([BENCHMARKING.md](BENCHMARKING.md).)*
- **🎛️ Most "tuning" is a no-op or already done.** Flash attention is auto-on (`--flash-attn auto`); KV-cache quantization measurably saves nothing — on MoEs *or* dense models (weights dominate bytes/token, not KV); the real speed levers are model choice and context window. *([BENCHMARKING.md](BENCHMARKING.md).)*
- **🎚️ Sampling matters, but "official" isn't automatically better.** Stock tags baked `temperature 1` (the thinking value); the first fix — per-model `-tuned` Modelfiles — **regressed** into canned replies and was reverted. Official sampling is now baked per model; per-model still matters (Qwen 0.7 vs Gemma *stays* 1.0 per Google). What actually settled the roster was a **reliability-gated agentic benchmark**: 5 of 6 models flawless, and the one that isn't — `gpt-oss` — is the *fastest*, which is exactly why you don't pick a driver on tokens/sec. *(§2.6; the benchmark: [BENCHMARKING.md](BENCHMARKING.md).)*
- **🪫 Context sizing is the local-agent trap (and native discovery can't do it).** Auto-discovery gives no `num_ctx`, so sessions loaded at a 32 K default — and once the ~20 K tool+persona scaffold fills that, replies **truncate at ~64 tokens**. Explicit per-model context is mandatory. *(§3.4, historical POC.)*
- **🗣️ The iGPU does whisper too — once you find the missing backend.** `ggml-vulkan` alone crashes; it needs `ggml-cpu` installed alongside it, after which STT runs ~12× CPU on the iGPU. WhatsApp voice notes now transcribe locally. *(§3.5.)*
- **🧠 A second engine for free — the NPU.** FastFlowLM runs a 4B chat model on the XDNA NPU *in parallel* with the GPU LLMs (~10 GB RAM, no GPU contention) — a low-power RAG-chat sidekick. *(§4.)*
- **🎨 Beyond text.** FLUX.1-dev generates and FLUX.1-Kontext edits images on Vulkan (no ROCm/PyTorch), wired into open-webui and CLI helpers. *(§5.)*
- **☁️ The cloud line.** On independent agentic benchmarks, box-fitting models resolve far below vendor claims: **local agentic is "good with scaffolding," not cloud-parity.** Practical split: hard ~10% on cloud, everything else local. *(§2.4.)*

## 🛣️ On the roadmap (researched, not yet built)

- **🎙️ Voice — STT now BUILT, TTS next:** [whisper.cpp](https://github.com/ggml-org/whisper.cpp) speech-to-text is **live** — `large-v3-turbo-q5` running *hot on the iGPU* (Vulkan, ~12× CPU) as a resident `whisper-server` (`:8080`), so **WhatsApp voice notes transcribe locally** instead of via the cloud (§3.5). Still to add: [Kokoro](https://github.com/hexgrad/kokoro) or Piper on CPU (TTS) for a fully-local voice loop.
- **🎵 Music generation:** [ACE-Step](https://github.com/ace-step/ACE-Step) / MusicGen / Stable Audio Open — PyTorch, so ROCm-in-Docker or CPU (ACE-Step is small enough for CPU).
- **🎬 Video generation:** the sd.cpp binary supports Wan 2.1/2.2 (`-M vid_gen`) but Vulkan is weak/broken for it; the working gfx1151 paths are ROCm-only (ComfyUI-ROCm, or LTX-2 via [TheRock](https://github.com/ROCm/TheRock)) — the fragile path this stack avoids, and minutes-per-clip on an iGPU regardless.
- **🧑‍🎨 Identity / face reuse:** the current FLUX-dev + FLUX-Kontext stack does scene-generation and editing but **not identity preservation** (reproducing a *specific* person's face). The local-friendly way to add it is **face-swap** — [FaceFusion](https://docs.facefusion.io/) with InsightFace `inswapper`, ONNX on **CPU (no ROCm)** — to drop real faces into generated or existing images (e.g. colleagues into a painting). Identity-adapter diffusion (PuLID / InstantID / IP-Adapter-FaceID) is the alternative but needs the ROCm-PyTorch path this stack avoids and struggles with many identities at once.
- **🤖 A small task/utility model for OpenWebUI:** add ONE 1–3B model (titles/tags/RAG-rewrite) on a cheap second iGPU llama.cpp server — *not* on the NPU, *not* for pi. Analysis: [is-4b-for-me.md](is-4b-for-me.md).
- **🤖 Autonomous personal assistant — BUILT, then retired (POC):** [OpenClaw](https://openclaw.ai/) was stood up as **SkaBot**, always-on and live on **WhatsApp**, pointed entirely at local ollama (native `:11434` API, **not** `/v1`, which breaks tool calling). It turned the box from on-demand tools into a *proactive* assistant — then was **retired 2026-08-31** (too obtrusive/complex; ~6 config stores; docs-vs-reality gap) with its lessons seeded into `OpsBit`. The ops lessons remain instructive (§3.4); the full arc: [JOURNAL.md](JOURNAL.md); the portable SDLC playbook it distilled: [OPENCLAW_SDLC.md](OPENCLAW_SDLC.md).

---

# 🔧 Part II — The technical reference

## 1. 🏗️ System architecture & setup

### 1.1 GPU memory — the GTT route (not a VRAM carve)

The **BIOS UMA / "Dedicated Graphics Memory" is set to its minimum (512 MB–4 GB)**, and the iGPU is granted memory dynamically via GTT with a kernel parameter. This yields **~105–108 GiB** usable to the GPU while Linux keeps whatever the model is not using — superior to a fixed VRAM carve, which permanently steals RAM and caps the GPU lower.

`/etc/default/limine`, appended to `KERNEL_CMDLINE[default]`:
```
ttm.pages_limit=27648000 ttm.page_pool_size=27648000
```
(27,648,000 × 4 KiB ≈ 105 GiB. `amdgpu.gttsize` is deprecated; `ttm.pages_limit` is the current knob. Verify: `cat /sys/class/drm/card1/device/mem_info_gtt_total` → ~108 GB; `free -h` → ~121 GiB.)

### 1.2 Compute backend — Vulkan (RADV), not ROCm

The backend is **Vulkan/RADV on the `amdgpu` kernel driver**, for both llama servers. Why not ROCm:

- On `gfx1151`, ROCm's rocWMMA/HIP flash-attention path **deadlocks large models** (notably gpt-oss) at graph-init; RADV is stable and equal-or-faster for MoE generation.
- This is *not* a driver change — `amdgpu` sits under both; Vulkan and ROCm are userspace stacks. Switching would be a per-server backend swap, not a system overhaul. (ROCm tooling like `rocm-smi` can remain installed; §6 explains why its readouts are unreliable.)
- **✅ Re-tested 2026-08-29 — Vulkan still wins:** A/B on `gemma-4-26B-A4B Q4_0` (`llama-bench`, pp512/tg128, `-r 3`): **Vulkan 1203 pp / 66.3 tg vs ROCm-10.0 1109 pp / 58.7 tg (+8.5% prefill, +13% decode)**. The "ROCm wins prefill +20–50%" claim is real but **dense-model-only**; on a low-active MoE (our entire hot roster) RADV's decode is faster and its prefill holds. Only a **dense** model on long-context prefill is worth revisiting ROCm for. The full reversible experiment + verdict: [rocm-experiment/README.md](rocm-experiment/README.md).
- ⚠️ **Time-sensitive:** mid-2026, ROCm 7.13 finally got gfx1151 and wins prefill on big MoE — but RADV still wins decode (our binding metric) + stability. This Vulkan-over-ROCm decision is the single most likely thing here to flip — re-test before replicating.

**Historical (ollama era):** the two mandatory env vars (`OLLAMA_VULKAN=1`, `OLLAMA_IGPU_ENABLE=1` — without them everything silently runs on CPU), the `GGML_VK_VISIBLE_DEVICES` multi-index enumerator crash, and the AUR `ollama-vulkan-bin` dead end are recorded in [JOURNAL.md](JOURNAL.md). The **migration decision record** (why llama.cpp over ollama, why llama-swap was rejected): [MIGRATION.md](MIGRATION.md).

### 1.3 ollama — system service + owned drop-in (HISTORICAL)

🪦 *ollama was decommissioned 2026-09-02 — this section is a historical pointer, not a live config.*

The ollama-era setup: official install as a **system** service (user `ollama`, models `/var/lib/ollama/.ollama/models`), an owned drop-in `/etc/systemd/system/ollama.service.d/override.conf` with six vars (`OLLAMA_VULKAN=1`, `OLLAMA_IGPU_ENABLE=1`, `KEEP_ALIVE=-1`, `MAX_LOADED_MODELS=3`, `CONTEXT_LENGTH=262144`, `NUM_PARALLEL=1`), `LOAD_TIMEOUT 15m`, KV f16 default, `OLLAMA_HOST 127.0.0.1`, per-model `num_ctx` vs global-only scoping. Full detail: [JOURNAL.md](JOURNAL.md). The one constraint that outlived ollama — **`NUM_PARALLEL=1` ↔ 262144 context are mutually exclusive** (N>1 reserves N×ctx KV → `GGML tensor not allocated` 500-crash on real large requests) — is documented in [BENCHMARKING.md](BENCHMARKING.md).

### 1.4 Storage, swap

- **TRIM:** `:allow-discards` on the `cryptdevice=…:root` param (LUKS passthrough) + `fstrim.timer`. btrfs also auto-enables continuous async discard.
- **Swap:** `zram-size = 16384` (zstd) in `/etc/systemd/zram-generator.conf`, and `vm.page-cluster = 0` in `/etc/sysctl.d/95-zram.conf` — keeps swap off the encrypted disk.

### 1.5 Omarchy

This box runs **Omarchy**, so packages go through its wrappers rather than raw pacman:

| Command | What it does |
|---|---|
| `omarchy pkg add <pkgs>` | install |
| `omarchy pkg drop <pkgs>` | remove (if present) |
| `omarchy update` | full update — snapshots, git, pacman, AUR, firmware |
| `omarchy-refresh-limine` | re-flush limine after `KERNEL_CMDLINE` edits |

Raw `pacman`/`yay` still work, but the Omarchy commands are the supported path. The full as-applied reproduction sequence (limine + reboot → fstrim → zram → engine install → drop-in → models → clients → power Balanced 85 W) and its sanity checks are the ollama-era record in [JOURNAL.md](JOURNAL.md).

---

## 2. 📊 Models, performance & benchmarks

*Reminder: these figures measure **feasibility and fit on this box** — speed, memory, agentic reliability — **not** model intelligence. Intelligence rankings come from [Artificial Analysis](https://artificialanalysis.ai/); "AA" scores are quoted from there.*

**All the measured tables live in [BENCHMARKING.md](BENCHMARKING.md)** — the ranked 18-model table, raw throughput + KV/FA findings, the pi 8-model benchmark, the 4-harness comparison, the reliability-gated agentic benchmark, the gemma4-vs-qwen3.6 A/B, the cold re-prefill budget, and the NUM_PARALLEL hard constraint. The methodology (raw `/api/generate` timings · the seven-machine pi task · controlled one-variable A/Bs) is there too. Where each old section went:

| Old section | Now in |
|---|---|
| §2.1 raw throughput table + KV/FA/context-decay notes | [BENCHMARKING.md — Raw throughput + KV/FA findings](BENCHMARKING.md) |
| §2.2 pi 8-model benchmark | [BENCHMARKING.md — Agentic benchmarks](BENCHMARKING.md) |
| §2.5 qwen3.8 re-run + 4-harness comparison | [BENCHMARKING.md — The harness dimension](BENCHMARKING.md) |
| §2.8 reliability-gated agentic benchmark + consolidation | [BENCHMARKING.md — The fair agentic benchmark](BENCHMARKING.md) |
| SWA / gemma fresh-session penalty | [gemma4-swa/README.md](gemma4-swa/README.md) + [BENCHMARKING.md — A/B](BENCHMARKING.md) |

### 2.3 Interactive vs batch

A dense reasoner (today `qwen3.8` ~20 t/s; the since-dropped `muse-glimmer` was ~12 t/s) is fine for a single deep interactive question, but the delay **compounds across an agentic loop**. It fits a batch seat where no human waits: overnight corpus jobs (summarize/classify/tag), codebase-wide passes (docs, test stubs, audits), RAG prep, one-shot "think hard about X." Rule of thumb: **interactive → fast MoE; batch or single deep question → smart dense is fine.**

### 2.4 Best-local reality and the cloud line

`qwen3.6:35b` is the best all-rounder — a strong coder near the top of the intelligence ranking (AA v4.1 = 32) *and* fast; it beat the coding-specialist `qwen3-coder-next` in real agentic tests. `muse-glimmer:30b` carried a stronger broad quality signal at ~5× the latency. `gemma4:31b` winning one inventory cautions against declaring a universal "smartest" model from a tiny sample.

Stronger-on-paper models are **cloud-only** (MiniMax-M2, GLM-5.x/4.7, DeepSeek-V4, Kimi) — running one locally needs a GGUF sideloaded into standalone llama.cpp. On independent agentic benchmarks ([SWE-Bench Pro](https://scale.com/leaderboard)), box-fitting models resolve far below vendor claims: **local agentic is "good with scaffolding," not cloud-parity.** Practical split: the hard agentic ~10% on cloud, everything else local.

**Removed earlier (2026-08-13, ~221 GB):** `laguna-xs` (86 t/s but 54 calls/10 fails/wrong OSes), `laguna-s` (96 GB, 11.7 t/s, noisy), `nemotron-3.5-lightning` (Vulkan SSM stalls), `mistral-medium-3.5` (2.8 t/s, no final answer); before that `gpt-oss:120b` (underperformed smaller peers) and `qwen3-coder-next` (lost to qwen3.6). Every candidate's fate is in the [BENCHMARKING.md](BENCHMARKING.md) ranked table.

### 2.5 Long context & the DeviceLost crash (canonical)

- **Windows:** both llama servers run at 262K context (`-c 262144`); pi's `contextWindow` matches (262144, set 2026-09-04). With ~108 GB GTT, large windows fit; the 17–23 GB models have ample KV room.
- **Deep context slows tg *gradually*:** qwen3.6 ~68→45 t/s from 2k→65k (~1.5×, not the "7–8× collapse" once claimed); decode drops ~50–60% at full 262K. KV stays cheap on MoE/hybrids, so a large ceiling is fine to leave on — cost is paid only as the conversation deepens, and mildly. (Curves: [BENCHMARKING.md](BENCHMARKING.md).)
- **⚠️ The dense-model crash at ~53k — and its fixes.** On RADV Vulkan a dense model (`qwen3.8`, `muse-glimmer`, `gemma4:31b`) **loses the GPU** (`ggml_vulkan: device lost on Vulkan0` / `ErrorDeviceLost`, core-dumping the runner) once context passes ~53k: a single Vulkan submit whose **`ubatch × context`** work exceeds the kernel's GPU-job watchdog — a *known upstream bug* (llama.cpp [#20515](https://github.com/ggml-org/llama.cpp/issues/20515)/[#21724](https://github.com/ggml-org/llama.cpp/issues/21724)), not a stale package (the box is already on the latest Mesa/kernel/firmware). It is **below the harness** — reproduced with raw `curl`, so pi *and* opencode inherit it equally, and no client-side timeout (`httpIdleTimeoutMs`) prevents it.

| Era | Fix | Status |
|---|---|---|
| ollama (historical) | pin `num_batch=128` in a per-model Modelfile ([`modelfiles/qwen3.8.Modelfile`](modelfiles/qwen3.8.Modelfile)) → smaller submits stay under the watchdog. Verified stable to **122k**, ~10% slower prefill, **no** tg cost (batch only affects prefill). `num_batch` can't be set via `/v1`, so the Modelfile was the correct universal layer; re-apply after any `ollama pull`. | 🪦 removed with ollama — [JOURNAL.md](JOURNAL.md) |
| llama.cpp (current) | [PR #24872](https://github.com/ggml-org/llama.cpp/pull/24872) (UMA auto-disable) fixed it upstream — in every current prebuilt since the 2026-09-03 migration (Current state). The old `-ub 256` cap is obsolete. | 🟢 live |

- **Arming combo:** `q8_0` KV + MTP + long context is the known trigger (llama.cpp [#27076](https://github.com/ggml-org/llama.cpp/issues/27076)) — a second reason to keep KV at f16 for long agentic sessions.
- **Escape hatch that dodges Vulkan entirely:** the NPU (§4).

### 2.6 Sampling — and why the `-tuned` Modelfiles were reverted (2026-08-28)

Every stock tag shipped baking **`temperature 1`** — the *thinking/creative* default, and the wrong default for instruction-following and tool-calling. Worse, `qwen3.6` also baked **`presence_penalty 1.5`** (a creative-writing value; Qwen's own card warns it "may result in language mixing and a slight decrease in model performance"). Stacked — maximum randomness *plus* pressure toward off-distribution tokens — that combo is the prime suspect for the OpenClaw WhatsApp failure where the model emitted the `NO_REPLY` silence sentinel instead of answering direct questions. *(The deeper cause is capability: a 3B-active MoE is weak at the meta-judgment "answer vs. stay silent"; sampling is the free lever, not a cure.)*

First attempt: dedicated per-model `-tuned` Modelfiles lowering Qwen to its official instruct profile (`temperature 0.7`, `top_p 0.80`, `top_k 20`). **That regressed reliability and was reverted.** Two lessons fell out: (1) lower temp + tighter top_p pushed the small Qwen MoEs toward *canned, low-variety* replies — worse, not better, for a chat driver; and (2) the small-N benchmark that had "measured" the improvement was itself untrustworthy — a caution that quietly recurs across this whole doc. So **the `-tuned` tags were deleted**, and each model's official sampling is now **baked directly into its own tag** (single-owner params, no parallel `-tuned` tags) — while the chat template/renderer/parser is inherited, so native tool-calling is untouched. Per-model settings still matter: what's right for Qwen (0.7/0.80) would be wrong for Gemma (Google's `1.0/0.95/64` "across all use cases") and for the always-reasoning models (gpt-oss `1.0/1.0`, muse-glimmer `1.0/0.95/64`).

> 🪦 *The mechanics above (`ollama create` param-overlay, Modelfiles, tags, crash-pinned `num_batch 128`) are **ollama-era** — the record is in [JOURNAL.md](JOURNAL.md). The **llama.cpp-era** values (Qwen3: temp 0.6 / top-p 0.95 / top-k 20 / min-p 0) live in the [BENCHMARKING.md](BENCHMARKING.md) tuning box.*

The sampling change is **throughput-neutral** (tuned ≈ stock within run-to-run noise), so it was never a speed question — it was a *reliability* one, settled by the reliability-gated agentic benchmark ([BENCHMARKING.md](BENCHMARKING.md)).

---

## 3. 💻 Clients & the software stack

Two inference **engines** run side by side — llama.cpp on the iGPU, FastFlowLM on the NPU — with the clients on top:

| | **llama.cpp ×2** (iGPU) | **FastFlowLM / `flm`** (NPU) |
|---|---|---|
| Silicon | iGPU (Vulkan/RADV) | XDNA NPU |
| Port / APIs | `:8090` (qwen3.8) / `:8081` (qwen3.6) — OpenAI `/v1` | `:52625` — OpenAI `/v1` + Ollama-style `/api` |
| Lifecycle | always-on **system** services; both models resident | **one** model resident at a time; swaps on request |
| `list` | — (two fixed servers) | the **whole catalog** with ✅ installed / ⏬ downloadable |
| "what's loaded?" | `systemctl status llama-*` | no `ps` — observe with `xrt-smi examine` |

**`flm list` is the trap** — it answers *"what could I run?"* (the entire downloadable catalog, 37 entries), not *"what do I have?"* Consequence: FLM's `/v1/models` advertises all ~37 catalog entries, so open-webui's FLM connection is restricted to the ✅ shortlist. **Mental model:** pick the **engine by silicon** (iGPU/llama.cpp for smart/fast/agentic; NPU/flm for a low-power parallel chat sidekick) and the **client by task** (pi for agents, open-webui for chat/RAG/images).

### 3.1 pi — the daily agentic harness (canonical config)

**Why pi holds the daily-driver seat** (full head-to-head vs qwen-code in §3.3 — pi kept the seat):

- **🔓 Local-first and open.** A terminal-native, open agent fitting the no-cloud premise. The mainstream alternatives — Claude Code, GitHub Copilot CLI, OpenAI Codex CLI — are cloud-assistant tools that only *tolerate* a local backend, built around cloud models, accounts, and telemetry.
- **🪶 Minimal by design.** A lean system prompt and little per-turn ceremony (its own positioning is a "minimal coding agent"). This is about *fixed per-turn overhead*, not total spend — pi trades tokens for depth, a knob you turn down with `thinking=medium`.
- **🔎 Depth on real work.** In the four-harness comparison ([BENCHMARKING.md](BENCHMARKING.md)) pi went furthest past a literal reading of the task; its one weakness — thrashiness at `thinking=high` — is a tunable knob, not a design flaw.
- **🧪 The alternatives fell short.** Claude Code on a local backend API-errored and was unusable; `opencode` was literal (5/7 hosts, one command each) and didn't persist its report; `codex` won the one-off benchmark but didn't hold up as a daily driver; `copilot` was competent but cloud-oriented. The one alternative that held up in a full benchmark is **qwen-code** — open and local-first like pi (§3.3) — a robust second choice, though pi matched or beat it on the Qwen models.

**Mechanics (current):**
- **`~/.pi/agent/models.json`** declares the two providers — `llama-qwen3.8` (`:8090`) and `llama-qwen3.6` (`:8081`). *(Historical: it used to be a **disposable cache** regenerated by `ollama launch pi`, with ollama as the source of truth — edits were wiped, always start via `ollama launch pi`. That era is over; the file is now maintained by hand.)*
- **`settings.json` is the only maintained config** (`defaultModel`, thinking, theme). Note pi **persists the last-used model/thinking** back to it, so those drift with use.
- **2026-09-04 settings:** `contextWindow 262144` (matches the servers) · `modelThinkingLevels` (qwen3.8 `medium` / qwen3.6 `minimal`) · `retry.provider.timeoutMs 3600000` · `httpIdleTimeoutMs 900000`.
- **Thinking:** pi's built-in default is `medium` — the agentic sweet spot (§3.3). The box once pinned `thinking=high` in `settings.json`; that pin was removed, and a *stale* `PI_REASONING_LEVEL=high` env export was later found to cause a blank-bubble/stray-`</tool_call>` glitch (a client env, not a server flag — [JOURNAL.md](JOURNAL.md)).
- **Endurance for slow (dense) models — the corrected story.** Long dense sessions *were* dying with `Stream ended without finish_reason`, and this doc once blamed pi's stream-idle timeout. That was **wrong**: the real cause is a **GPU driver crash** — RADV Vulkan `ErrorDeviceLost` at ~53k context (§2.5) — reproducible with raw `curl` below any harness. Raising pi's `httpIdleTimeoutMs` does **not** prevent it; it only guards genuine idle stalls. The fix lives in the *engine* (ollama era: `num_batch=128` Modelfile → clean to 122k; now: PR #24872 upstream). Keeping model + KV hot means each turn re-prefills only the *new* tokens, not the whole history — the warm-KV latency budget is in [BENCHMARKING.md](BENCHMARKING.md).
- **Speculative decoding** is the only tg-*increase* lever, auto where a model ships a multi-token-prediction head — currently just `qwen3.8` (its MTP boosts it to ~20 t/s vs a same-size non-MTP dense at ~13).
- **Long-session hygiene:** run pi under **tmux** (a stray terminal `EIO` will otherwise kill the TUI) and **`/compact`** periodically (restores speed at depth, avoids silent context-shift near the cap).

### 3.2 open-webui (Docker, host networking) + Tailscale (canonical)

Runs with **`--network host`** (not `-p`), port 8181:
```bash
docker run -d --name open-webui --network host --restart always \
  -e PORT=8181 --add-host host.docker.internal:127.0.0.1 \
  -v open-webui:/app/backend/data ghcr.io/open-webui/open-webui:main
```
- **All-local backends:** `--add-host host.docker.internal:127.0.0.1` maps open-webui's saved URLs to localhost. With host networking: NPU chat = second OpenAI connection at `localhost:52625` · STT = whisper-server `localhost:8080` (OpenAI route) · images = sd-server `localhost:7860` (A1111 engine) · web-search = SearXNG `localhost:8888` · TTS = browser Web Speech API.
- **Access is Tailscale-only:** `http://100.x.x.x:8181`, reachable from any tailnet device.
- 🔑 **Firewall insight — no ufw rule needed for Tailscale.** Tailscale installs its own iptables ACCEPT on `tailscale0`, so tailnet→host traffic reaches the app despite ufw's default-deny — *only because the app is host-networked*. Docker's `-p` publishing NATs the port into the FORWARD path, bypassing that accept-rule and silently dropping tailnet traffic (why an earlier `-p 3000:8080` was unreachable). LAN access hits INPUT and *does* need a rule: `sudo ufw allow in on wlan0 to any port 8181 proto tcp`. There is **no Tailscale exit-node escape** — every fixed node shares the same home public IP. The inference engines stay on `127.0.0.1`; nothing on the tailnet but `:8181`.

### 3.3 pi vs qwen-code — the head-to-head (and a single-run cautionary tale)

`qwen-code` (the Qwen team's open, Apache-licensed agentic CLI — a Gemini-CLI fork) runs fully local against the llama servers (`qwen --model <m> --auth-type openai -y`). Benchmarked head-to-head against pi on the identical LAN-discovery task ("hardware/software/OS **+ current vs ideal usage/purpose**"), across the three most-used models, headless and solo. pi ran at its then-default (`thinking=high`, since removed); qwen-code at `-y`.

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

**Tuning that fell out:** pi's sweet spot is **`thinking=medium`** — medium (9 calls / 2m47s) and low (5 / 2m01s) do the task in a fraction of high's 33 / 7m15s, at ~1 host of depth. This *is* pi's built-in default.

*(⚠️ Methodology honesty: this section is the doc's own cautionary tale. A single run flagged pi as broken and briefly led to the wrong conclusion; only re-running it three times revealed the truth. **N=1 cells can lie** — the qwen-code cells are single runs too.)*

### 3.4 OpenClaw (SkaBot) — ops lessons (HISTORICAL — POC, retired 2026-08-31)

🪦 *The box's former *proactive* layer: a self-hosted [OpenClaw](https://openclaw.ai/) gateway running **SkaBot**, live on **WhatsApp**, driven by the local roster over ollama's native `:11434` API (native, **not** `/v1` — the OpenAI shim broke tool calling). OpenClaw was **retired 2026-08-31** (POC concluded → `pi`/`pi-web`; lessons → `OpsBit`). The lessons below remain instructive for running a cloud-shaped agent framework on local models; the full arc: [JOURNAL.md](JOURNAL.md), the distilled playbook: [OPENCLAW_SDLC.md](OPENCLAW_SDLC.md).*

| Lesson | What happened |
|---|---|
| 🪫 **Context sizing is the whole game — and native discovery can't do it** | Auto-discovery gives **no way to set `num_ctx`, so it loads every session at its 32768 default.** With the ~20 k-token tool+persona scaffold plus a growing conversation, that window fills and replies get **guillotined at ~64 output tokens** → constant *"⚠️ Reply truncated"* / *"No reply generated."* Fix = **explicit per-model entries carrying `params.num_ctx`** (MoE 256 K, dense 128 K, `maxTokens 8192`) — discovery was tried and **rolled back**. Companion trap: benchmarking (`agent exec`) against the live driver re-pinned it to a 32 K load that `KEEP_ALIVE=-1` froze onto the WhatsApp session (evict + explicit `num_ctx` cures). |
| 🔑 **Auth lives in the gateway's env** | Removing the models block for discovery also drops ollama's auth; a systemd user drop-in with `Environment=OLLAMA_API_KEY=…` is what keeps routing alive (the config `apiKey` alone doesn't reach the gateway process). |
| 🧠 **Reasoning per model** | `reasoning:false` on the Qwen/Gemma MoEs kills the thinking-tax over native `/api`; `gpt-oss` and `muse-glimmer` are **mandatory reasoners** (can't be turned off) → `reasoning:true`, and OpenClaw separates their thought channel so it never leaks into replies. |
| 💬 **WhatsApp delivery** | `channels.whatsapp.streaming.chunkMode` defaults to **`newline`** — sends *every line* (every bullet!) as its own message, spammy. Set **`length`** for one message per reply (gateway restart). |
| 🗣️ **Capability awareness beats re-learning** | SkaBot claimed "no Google access" while `gog` was fully authed — `AGENTS.md` delegates *how tools work* to skills but never **declares** the tools exist. It even self-authored skills from its own failures (`gog-delete-recurring-series`, `fallback-web-search`), but the foundational "you already have `gog`/whisper/…" belongs in the persona, once. |
| 🔒 **Security** | The agent has `exec` on a live host, so **uncensored/abliterated models are barred from the driver seat** (prompt-injection→RCE with no refusal backstop); sandbox-only. `agentworld` was dropped outright once identified as an *abliterated environment-simulator* whose "tool fabrication" is its literal training objective. |

### 3.5 Voice-to-text — whisper.cpp, hot on the iGPU (canonical)

WhatsApp voice notes transcribe **locally** (they used to go to OpenAI's cloud). ollama has **no audio endpoint** (`/api/audio` → 404), so STT can't run "on ollama" — it's a standalone whisper server.

- **Engine (Arch native):** `whisper-cpp` + `ggml` + `ggml-cpu` + `ggml-vulkan`. **The gotcha:** Arch ships ggml's compute backends as *separate packages*, and `ggml-vulkan` **alone crashes** `GGML_ASSERT(device)` — it needs **`ggml-cpu` installed alongside it** for device registration. With both present the gfx1151 iGPU works and runs whisper **~12× faster than CPU** (1.1 s vs 14 s for an 11 s clip). *(This corrected an earlier "GPU broken, use CPU" dead-end — the real fix was the missing CPU backend, not the NPU.)*
- **Hot model:** `ggml-large-v3-turbo-q5_0` (548 MB, multilingual — RO/HU/EN) kept resident by a **`whisper-server` systemd user service** on `:8080` (OpenAI route) → **~300 ms/note** (vs. a per-call CLI that reloads the 548 MB model each time).
- **Format bridge:** the server decodes its upload buffer itself and wants **16 kHz mono WAV** — it does *not* ffmpeg-decode OGG (the CLI does; the server doesn't). A `~/.local/bin/whisper-hot` wrapper `ffmpeg`-converts any input → POSTs to the server → clean single-line text, with a `whisper-cli` fallback if the server is down.
- **Wiring:** OpenWebUI's built-in OpenAI STT route points at the server (repathed to `/v1/audio/transcriptions` on 2026-09-02). *(Historical: the POC wired it through OpenClaw `tools.media.models` as a `type:"cli"` entry pointing at `whisper-hot` — deliberately *not* an OpenAI-`baseUrl` HTTP provider, which silently fails, OpenClaw bug #9494; verified with `openclaw infer audio transcribe --file x.ogg --json` → `"transport":"local"`.)*

---

## 4. ⚡ The NPU — FastFlowLM (canonical)

The Ryzen AI Max+ 395 carries an **XDNA NPU** (`/dev/accel/accel0`, `RyzenAI-npu5`) — a separate low-power accelerator running **in parallel** with the iGPU, driven by **[FastFlowLM (FLM)](https://github.com/FastFlowLM/FastFlowLM)**, a C++ engine exposing dual APIs (OpenAI `/v1` + Ollama `/api`) on `:52625` as a systemd user service. Observe it with `xrt-smi examine` — amdgpu tooling can't see the NPU.

**Role — a low-power parallel chat sidekick, not an agent.** It serves **`gemma4-it:e4b`** (4B) for web-search chat in open-webui, alongside the GPU LLMs without competing for GPU memory (~10 GB system RAM). Not used for agentic work: small models bail on multi-step loops — a gemma-e4b pi run made **1** tool call where the GPU `gemma4:26b` made **88**. (NPU *embeddings* were tried and failed — 4-bit quant collapses vector geometry — so the NPU stays generation-only: [JOURNAL.md](JOURNAL.md).)

**Why a 4B on the NPU rather than the smart 35B:** for RAG chat, retrieval supplies the facts (erasing most of a 35B's knowledge edge → the job shrinks to synthesis, which a grounded 4B does about as well), and RAG stuffs 20–50k tokens/turn so *prefill* dominates — the 4B prefills ~2.7× faster on the NPU. The split: **smart web-search chat → `qwen3.6` on the GPU; low-power parallel RAG chat → `gemma4-it:e4b` on the NPU.** The 35B-class `qwen3.6-moe` remains the smartest NPU-servable model, reachable via hotswap.

**Configuration** — `~/.config/systemd/user/flm.service`:
```
ExecStart=/usr/bin/flm serve gemma4-it:e4b --ctx-len 65536 --pmode turbo --prefill-chunk-len 32768
```
- **Hotswap:** the `serve` arg is only the boot default — any installed model loads on demand (one resident at a time), so the open-webui dropdown "just works."
- **Prerequisite:** `RLIMIT_MEMLOCK` unlimited (via `/etc/security/limits.d` + systemd `conf.d` drop-ins) — FLM won't load otherwise.
- **Tuning (A/B-measured):** `--prefill-chunk-len 32768` gives the best prefill (~15% over default); `--pmode` makes no measurable difference; `--ctx-len` is nearly free (KV scales with actual tokens). Trimmed 256K→64K once the everything-hot budget got tight (§6); a genuine 256K window is available by hotswapping `qwen3.6-moe`.

**Delegating to the NPU as a *subagent*** (built 2026-08-24 — the write-up it referenced, `SUBAGENTS.md`, is missing from the repo; the verdict lives in [is-4b-for-me.md](is-4b-for-me.md)). The "not an agent" caveat above is about the NPU as a *primary* agent. As a *subagent* it's viable: pi's official `subagent` extension lets the GPU master delegate small, self-contained clerical tasks (summarize / classify / extract) to a `handyman` agent pinned to `flm/gemma4-it:e4b` on the NPU — separate silicon, in parallel, zero iGPU contention. Additive and reversible (`pi-npu-doctor --undo`). ⚠️ On a no-per-token-cost box the payoff is *parallelism*, not token savings, and the spawn+NPU round-trip may be slower than doing a small task inline — **unbenchmarked**, so keep it a documented capability, not a reflex.

---

## 5. 🎨 Image generation & editing — stable-diffusion.cpp on Vulkan (canonical)

ollama can't generate images (its experimental image-gen is macOS/MLX only; the Linux build 404s `/images/generations`). The image stack is the visual twin of the Vulkan decision: **[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) on RADV Vulkan** — no ROCm, no PyTorch. (ComfyUI would need ROCm-PyTorch on gfx1151 — fragile, GPU-hang history; see §7.)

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

## 6. 🛠️ Operational notes & gotchas (canonical)

- ⚠️ **`rocm-smi` power/clock readouts are unreliable.** It warns "low-power state" and shows N/A even at 100 W / 96% busy — it can't read the Strix Halo SMU. Use amdgpu sysfs + lm_sensors:
  - `cat /sys/class/drm/card1/device/gpu_busy_percent` — utilization
  - `sensors | grep PPT` — SoC power (~15 W idle → ~100 W load)
  - `cat /sys/class/drm/card1/device/mem_info_gtt_used` — GPU memory in use
- **Memory budget with everything hot.** The resident models (~34–41 GB — up to three: e.g. qwen3.6 23 + gemma4 17 + nomic 1) + sd-server FLUX (~21 GB idle) + NPU model (~10 GB) + OS still fit (~80 GB used / ~41 GB free); KV grows with *active* context, but one session at a time caps it to one window. The trap: **sd-server retains ~22 GB of compute buffers after a generation** (a one-time graph workspace, freed only on restart) — with everything else resident, that tips the box into swap. A **`sd-reclaim.timer`** (systemd user, 10 min) restarts sd-server when idle >20 min and holding the bloat — hot in use, lean when idle.
- **GTT "used" lingers after unload** — the TTM page pool retains freed pages (reclaimable under pressure).
- ⚠️ **CPU-instead-of-GPU — two Vulkan gotchas** *(ollama-era env vars; the diagnostic still applies to any Vulkan backend)*: (1) the iGPU-enable flag missing → iGPU dropped → CPU; (2) `GGML_VK_VISIBLE_DEVICES` as a multi-index list → enumerator core-dumps → CPU. Diagnostic: **100% CPU = backend failed; a partial split = model didn't fit.** (`nvidia_icd.json` is a harmless red herring — hyprland/steam depend on it.)
- **linux-firmware caution:** a late-2025 MES firmware caused GPU page faults with ROCm on gfx1151. If inference breaks after a firmware update, downgrade `linux-firmware` first.
- **Escape hatch:** the sharpest gfx1151 work (rocWMMA FA, newest Vulkan, sideloaded GGUFs) lands in **standalone llama.cpp** before any wrapper — which is exactly what the current stack is.

---

## 7. 🚫 Evaluated & rejected (canonical)

| Tweak / option | Verdict |
|---|---|
| `amd_iommu=off` | <2% tg gain; disables the XDNA NPU + USB4 DMA protection. |
| `iommu=pt` | Measured no-op on Strix Halo. |
| `amdgpu.gttsize` | Deprecated — `ttm.pages_limit` instead. |
| 90–96 GB BIOS VRAM carve | Worse than GTT: caps GPU memory lower, starves the OS, no live resize. tg is bandwidth-limited regardless. |
| `HSA_OVERRIDE_GFX_VERSION` | Unneeded with current ROCm; irrelevant on Vulkan. |
| CPU governor tweaks | Already performance EPP; tg is bandwidth-bound. |
| Quantized KV cache (`q8_0`/`q4_0`) | Measured: engages with FA on and halves/quarters KV, but ~5–6% pp for **no tg gain** on low-KV MoEs (and on dense, 0%) — nothing to save. Left at f16. ([BENCHMARKING.md](BENCHMARKING.md)) |
| Manual flash-attention flag | Redundant — the engine already launches `--flash-attn auto`; A/B ±2%. |
| ollama in Docker (ROCm images) | Broken on Strix Halo — native install instead. |
| AUR `ollama-vulkan` / `-bin` | Lags official (new models won't pull); its config crashed Vulkan (`GGML_VK_VISIBLE_DEVICES=0,1,2,3`). |
| Vulkan → ROCm | *(⚠️ time-sensitive — re-test)* gfx1151 mid-2026: ~+20% pp but **~−25% tg** (the bottleneck); no official gfx1151 ROCm. Vulkan wins for generation **today** — most likely assumption to be overturned by a ROCm release. ([rocm-experiment/](rocm-experiment/README.md)) |
| Ubuntu ("AMD's official distro") | Arch kernel/Mesa (7.1.x / 26.1.x) is **newer than Ubuntu 26.04 LTS**; gfx1151 ROCm unsupported on any distro; the NPU already works. A downgrade for this chip. |
| ollama for image generation | Experimental image-gen is macOS/MLX only; Linux 404s. sd.cpp-Vulkan instead (§5). |
| ComfyUI for image generation | PyTorch → ROCm-only on gfx1151; GPU-hang history. sd.cpp-Vulkan instead, unless the full node/LoRA/ControlNet ecosystem is required (then the [`comfyui-gfx1151`](https://github.com/IgnatBeresnev/comfyui-gfx1151) ROCm Docker). |
| [FreeToken](https://github.com/FlashML-org/FreeToken) (edge MoE co-exec engine) | N/A here — **NVIDIA-only** (RTX 30/40/50); its CPU↔GPU expert-offload thesis is moot on a unified-memory APU (no VRAM/RAM split to optimize), and it targets huge **MoE**, not our slow *dense* qwen3.8. |
| eGPU (external NVIDIA GPU) | **Viable future path, parked** — see sidenote ↓. |

> **↪ Sidenote — the eGPU escape hatch (considered 2026-09-01, not adopted).** The two chronic pains are both consequences of *this* silicon: dense qwen3.8 at ~9 t/s (the ~212 GB/s bandwidth ceiling) and RADV `ErrorDeviceLost` crashes. A discrete **24 GB NVIDIA eGPU** (3090/4090, ~1000 GB/s) fixes both — qwen3.8 (16 GB, fits) → **~45 t/s (~5×)**, prefill much faster, and **CUDA is crash-free** (no RADV). The eGPU link (USB4/OCuLink) is only a one-time weight-load cost, not per-token, so it isn't the bottleneck. **Best config = hybrid:** keep qwen3.6 on the iGPU (~57 t/s, fine), move qwen3.8 to the eGPU. **The catch:** it caps GPU-resident models to ~24 GB — surrendering this box's whole *128 GB unified-memory, run-huge-models* thesis — plus cost (~$900–2k), a USB4/OCuLink port (**verify on the EVO-X2**; OCuLink > USB4 for load speed), NVIDIA-on-Linux + eGPU-hotplug friction, and a bulky enclosure. **Verdict:** worth it *only if* fast + stable qwen3.8-class inference matters more than big-model capacity — and since we've trimmed to ≤24 GB models anyway, it aligns with actual usage. Bookmarked, not bought.

---

## 8. 📚 References

**In this repo:**
- [JOURNAL.md](JOURNAL.md) — the archive: harness pivot (2026-08-31), ollama decommission (2026-09-02), AUR prebuilt migration (2026-09-03), SearXNG fix, postmortem, log-anchored timeline, ollama-era config record
- [BENCHMARKING.md](BENCHMARKING.md) — every measured table + operator lessons + method
- [MIGRATION.md](MIGRATION.md) — the ollama → llama.cpp / llama-swap decision record
- [OPENCLAW_SDLC.md](OPENCLAW_SDLC.md) — the portable SDLC playbook (retired-gateway pattern doc) · [principles.md](principles.md) · [hybrid_sdlc_system_prompt.md](hybrid_sdlc_system_prompt.md)
- [is-4b-for-me.md](is-4b-for-me.md) — the small-model analysis · [rocm-experiment/](rocm-experiment/README.md) · [gemma4-swa/](gemma4-swa/README.md)
- [`modelfiles/qwen3.8.Modelfile`](modelfiles/qwen3.8.Modelfile) — the (historical) `num_batch=128` crash pin · [`dropped-modelfiles/`](dropped-modelfiles/) — retired model recipes

**External:**
- [Strix Halo homelab wiki](https://strixhalo.wiki) · [llm-tracker.info — Strix Halo](https://llm-tracker.info/_TOORG/Strix-Halo) · [kyuz0/amd-strix-halo-toolboxes](https://github.com/kyuz0/amd-strix-halo-toolboxes)
- [Jeff Geerling — VRAM allocation on AMD AI APUs under Linux](https://www.jeffgeerling.com/blog)
- [ollama GPU docs](https://github.com/ollama/ollama/blob/main/docs/gpu.md) · [llama.cpp Vulkan flash-attention PR #19625](https://github.com/ggml-org/llama.cpp/pull/19625) · ROCm gfx1151 gpt-oss deadlock reports ([ollama #16480](https://github.com/ollama/ollama/issues/16480), [ROCm #6027](https://github.com/ROCm/ROCm/issues/6027))
- [stable-diffusion.cpp (leejet)](https://github.com/leejet/stable-diffusion.cpp) · [FastFlowLM](https://github.com/FastFlowLM/FastFlowLM) · [Artificial Analysis](https://artificialanalysis.ai) · [Scale SWE-Bench Pro leaderboard](https://scale.com/leaderboard)

---

*Verified on this box, 2026-09-04: llama.cpp AUR prebuilt (`llama.cpp-vulkan-bin` b10453, Vulkan/RADV) serving qwen3.8 (`:8090`) + qwen3.6 (`:8081`) to pi/pi-web · FastFlowLM (XDNA NPU) · stable-diffusion.cpp Vulkan (FLUX) · whisper.cpp Vulkan (STT) · OpenWebUI 100% local (SearXNG · whisper · FLUX · browser TTS · NPU chat) · **no ollama, no OpenClaw**. See [JOURNAL.md](JOURNAL.md) for the full build history + postmortem and [BENCHMARKING.md](BENCHMARKING.md) for measured agentic results.*
