# 🤖 Local AI on a Mini-PC — GMKtec EVO-X2 (Strix Halo)

> **Public edition.** Machine-specific configs, systemd units, migration/setup notes and raw run traces were removed; benchmark results, scripts and findings remain. References to those files are plain text. See `models.ini.example` for the config shape. Paths use `/home/user` as a placeholder.


A self-hosted local-AI workstation on a **GMKtec EVO-X2** (AMD Ryzen AI Max+ 395 "Strix Halo", 128 GB unified memory) running **Omarchy / Arch Linux** — local LLMs, a second inference engine on the NPU, STT, and image generation, all on **Vulkan (RADV)** with **no cloud dependency and no ROCm**.

This doc is two things: a **feasibility study** — what runs, how fast, and how reliably it does real agentic work on this hardware — and a **field guide** to making Arch Linux, AMD Strix Halo (`gfx1151` iGPU + XDNA NPU), and local AI cooperate. Its **primary purpose is evaluating local *agentic* coding assistance**; chat/RAG, image generation, and the NPU sidekick were explored second. It is **not a model-intelligence ranking** — for that, use [Artificial Analysis](https://artificialanalysis.ai/).

**Reference stack (current):** **`llama.cpp` in router mode** (Vulkan/RADV — the AUR `llama.cpp-vulkan-bin` prebuilt since 2026-09-03; one unit on `:8100` serving twenty models) feeding **`pi`** (terminal, web-search via **SearXNG**) and **`pi-web`** (web UI) · **sd-server** (FLUX.2 klein image generation and editing) · **FastFlowLM** on the NPU · **stable-diffusion.cpp** on Vulkan for images · **whisper.cpp** on Vulkan for STT. *(ollama was removed 2026-09-02 once nothing consumed it — earlier iterations used it for OpenWebUI and an OpenClaw WhatsApp agent; both retired. **`opencode` (§3.6) and `omp` (§3.7) are the slower secondary harnesses** — both carry the full nine-model roster and both delegate small-model duty to the NPU.)*

> ⚠️ **A moving target — read the date first.** This is a snapshot of a fast-moving stack (verified 2026-10-01, see footer). Several load-bearing choices are workarounds for *today's* gaps — above all **avoiding ROCm on gfx1151**, done only because of specific unresolved bugs (rocWMMA flash-attention deadlocks, slower generation, no official support). ROCm may since have closed those gaps and could **simplify or replace** this whole Vulkan approach. The same caution applies to model choices and llama.cpp/Mesa defaults (this doc already had to self-correct on flash attention and KV cache as versions moved). Re-verify the *time-sensitive* assumptions — start with **§1.2** (Vulkan vs ROCm) and **§7** — before replicating.

---

## 🔄 Current state (2026-10-01)

The canonical topology. **This supersedes every per-model port (`:8091` / `:8090` / `:8081`), every `llama-qwen3.*` unit or pi-provider name, and every `llama-cpp*`-provider mention anywhere in this repo.** On **2026-09-25** the three per-model systemd units were replaced by **one router**.

> 🔀 **One unit, one port, twenty models.** `llama-router.service` runs a single `llama-server` in **router mode** (`--models-preset models.ini --models-autoload --models-max 1`) on **`:8100`**. Models are declared as sections in `configs/llama-router/models.ini`; the section name *is* the model id a client asks for. **`--models-max 1` evicts before it loads**, so the models are never co-resident. That was load-bearing while `qwen3.8-flash-next` needed ~66 GiB of GTT, and it was load-bearing again for `mistral-small4` (**65.5 GiB**, 61% of the 105 GiB GTT budget on its own; dropped from the roster 2026-11-11). The flag also stays because one resident model is the predictable case — and because eviction is what keeps a hop's cost honest. Switching model is now a normal model field in the API request, not a `systemctl` dance.

| Port | What | Unit / how | Notes |
|---|---|---|---|
| `:8100` | **llama-router** — one `llama-server`, twenty models, one resident at a time | `llama-router.service` (**enabled**) | Roster below · `--models-max 1` · `--jinja` · config: `models.ini` |
| `:8080` | whisper-server (STT, OpenAI route) | systemd user | `ggml-large-v3-turbo-q5_0` hot, ~300 ms/note (§3.5) |
| `:8102` | **openjev** — a standalone decision model, *outside* the router | `openjev.service` (**enabled**) | `OpenJev-Q4_K_M` 16 GB · `-c 16384` · `ubatch 512` · deliberately **not** a `models.ini` section, so `--models-max 1` never evicts it — and it holds its GTT **permanently, alongside** whatever the router has resident |
| `:7860` | sd-server (FLUX.2 klein 4B, A1111 + OpenAI image routes) | `sd-server.service` (user) | 4 steps, ~5-8 s per image, ~7 GB while generating and near zero idle (§5) |
| `:8888` | SearXNG (Docker) | docker | **pi's `web_search` tool** (local extension) |
| `:52625` | FastFlowLM (XDNA NPU) | `flm.service` (user) | **`gemma4-it:e2b` — served; `e4b` also installed as fallback** · `--embed 1` co-resident (`embed-gemma:300m`) · RAG embeddings · opencode `small_model` and omp `smol` — session titles (§3.6, §3.7) · **not reachable from pi** (§4) |
| ~~`:8091` `:8090` `:8081`~~ | ~~three per-model `llama-qwen3.*` units~~ | **consolidated into `:8100` 2026-09-25** | historical → [JOURNAL.md](JOURNAL.md) |
| ~~`:11434`~~ | ~~ollama~~ | **removed 2026-09-02** | historical → [JOURNAL.md](JOURNAL.md) |

**The roster on `:8100`** (model id = `models.ini` section name):

| Model id | Role | GGUF | Notes |
|---|---|---:|---|
| `tiel-coder` | **default seat (2026-10-01)** | 22 GB | MoE 35B-A3B, 256 experts / 8 used · `UD-Q4_K_XL` · agentic-coding finetune of `Ornith-1.5-35B-A3B` · **28/28 at every thinking level** · best mean rank of the roster (**1.9** over 16 metrics) at **677 tokens per correct answer** · served at `minimal`, benchmarked at `medium` · **262k** |
| `laguna-xs` | agentic alternate | 18 GB | MoE 33B-A3B, 256 experts / top-8 · `Q4_K_M` · **28/28 at every thinking level**, joint-best on the box · fastest shallow generator (73.6 t/s) · steep prefill decay past ~46k · **262k** |
| `qwen3.6` | reasoning / probes | 21 GB | MoE 35B-A3B · 28/28 rescored (was recorded 24/28 — scorer fault, BENCHMARKING lesson 15) · **262k** |
| `qwen3.8` | deep-context, small footprint | 16 GB | **hybrid** 27B — 16 full-attention + 48 gated-DeltaNet layers + 1 MTP (`qwen35`, *not* dense) · 24.5 GiB at 262k (measured) · most *consistent* scorer (28/27) but ~4× slower · **the only roster model with a real editing track record** (59 `edit` calls in live sessions, 14% fail) · **262k** |
| `gemma4-moe-mtp` | fastest generator | 15 GB | MoE 26B-A4B (128 experts / top-8) + standalone MTP draft · `Q4 QAT` · **119 t/s at 1.4k**, 1.44× speculation decaying to 1.07× by 37k · **262k** |
| `gemma4-dense-mtp` | dense + speculation | 18 GB | dense 31B + standalone MTP draft · **1.67× speculation, flat across depth** — the best speculation result measured · **262k** |
| `qwen3.8-9b-heretic-dangerous` | ☠️ **uncensored, sandbox only** | 5.8 GB | community 9B dense (`qwen35`) — empero-ai's distillation of Qwen3.8-2.4T-A95B into the Qwen3.5-9B architecture, then Heretic-abliterated by nurdich (card: 6/100 refusals, KL 0.031) · mradermacher `Q4_K_M` + `mmproj` f16 · **38.3 t/s decode vs 24.4 for `qwen3.8`** (same prompt, 2026-11-22) · tool call works · ⚠️ **barred from an exec-capable seat** (§7) — no refusal backstop · rohit267's 9B heretic was rejected: 98/100 refusals · **262k** · 🧪 added 2026-11-22, smoke-tested only |
| `gemma4-12b-mtp` | dense + speculation, multimodal | 6.7 GB | Gemma 4 12B Unified (text, image, audio in one encoder-free model; llama.cpp serves text and image) · unsloth QAT `UD-Q4_K_XL` + standalone MTP head (`draft-mtp`, n-max 4) · smoke test 80.9 t/s, 219 of 318 drafts accepted · **262k** · 🧪 added 2026-11-20, smoke-tested only |
| `minicpm5-1b` | tiny fast assistant | 1.2 GB | OpenBMB MiniCPM5 1B dense, hybrid think/no-think, vendor `Q8_0` · smoke test 201 t/s · **131k** · 🧪 added 2026-11-20, smoke-tested only |
| `muse-glimmer` | creative / long-form | 18 GB | temp 1.0 / top-k 64 · flattest depth decay measured (91% retained at 108k) · 131k |
| `gpt-oss` | fast, **sandboxed only** | 11 GB | MoE 20B-A3.6B, `MXFP4` native · fastest at every depth · ⚠️ **fabricated a full hardware inventory in 1 run of 5** — barred from an exec-capable seat (§7) · 131k |
| ~~`mistral-small4`~~ | ~~large MoE~~ | ~~66 GB~~ | **Dropped 2026-11-11.** Last in the 2026-10-01 sweep (mean rank 5.3; Intel 53, Agentic 75) while costing 88.7 GiB of GTT. Its weights are still at `~/Models/mistral-small4`, unreferenced by any config. |
| `lfm2.5` | fast reasoning generator | 13.6 GB | MoE 24B-A2B (64 experts / top-4), hybrid: 30 gated short-conv + 10 GQA layers · Liquid's own `QAD Q4_0` · **99.8 t/s decode, 2546 t/s prefill** in the roster bench's speed phase — top of both columns · **76 t/s @29k, 50 t/s @99k** · KV is only 2.5 GiB at 131k · ⚠️ **always thinks** — 3–4k tokens before answering a simple task, and `reasoning_effort` / `enable_thinking` are both inert (measured: byte-identical output at every value) · 🔬 **quality not benchmarked yet** · DSpark draft head **dropped 2026-11-11** (it was **slower**: −28% @29k, −64% @99k) · 131k |
| `minicpm-v-4.7` | vision generalist | 20.8 GB | MoE 35B-A3B (256 experts / 8 used, `qwen35moe`) — the same architecture and active size as `tiel-coder`, so speed is expected within ~10% of it (**not measured**) · OpenBMB's own `Q4_K_M` + `mmproj` f16 · **thinking is hard-disabled in the file's template** (the vendor's recommendation), so effort levels do nothing and the section sets `reasoning = off` · vendor sampling 0.7 / 0.95 / top-k 100 / repeat 1.03 · its DSpark head is published and left off · **262k** · 🧪 added 2026-11-11, smoke-tested only (load 7 s, tool call, image, effort levels) |
| `holo4` | computer-use vision agent | 20.7 GB | MoE 35B-A3B — H Company's computer-use finetune of Qwen3.6-35B-A3B · official `Q4_K_M` + `mmproj` f16 · thinks by default; effort `none` turns it off and every other level is equal · sampling 0.6 / 0.95 / top-k 20 (the roster's Qwen-family values; H's `generation_config` says temperature 1.0) · no MTP in the file · **262k** · 🧪 added 2026-11-11, smoke-tested only (load 11 s, tool call, image) |
| `north-mini-code` | coding agent (text) | 17.9 GB | Cohere's MoE 30B-A3B (128 experts / 8 used, 49 layers, sliding-window and global attention 3:1) · unsloth `UD-Q4_K_XL` · trained for agentic coding and terminal tasks · **it always thinks at the router**: the top-level `reasoning_effort` pi and opencode send never reaches its template (measured: 172 reasoning characters at every level); only `chat_template_kwargs` switch it · vendor sampling temperature 1.0, top-p 0.95 · **262k** (the GGUF says 500k, the card says 256k) · 🧪 added 2026-11-11, smoke-tested only (load 8 s, tool call) |
| `nemotron-lightning` | hybrid-Mamba MoE (text) | 23.8 GB | nvidia's 30B-A3B (128 experts / 6 used, 53 layers, Mamba-2 + attention hybrid) · unsloth `UD-Q4_K_XL` · **MTP head is inside the file and on** (`draft-mtp`, n-max 1; 86% accepted; **+22% decode**, 49.9 → 60.7 t/s; measured 2026-11-11, against community 5090 data that predicted a slowdown) · `top-k = 40`, not the vendor's none: **`top-k = 0` costs ~25% decode** (→ 71.6 t/s, **58.6 @100k**, the flattest depth curve on the roster) · effort `none` turns thinking off, the other levels are equal · vendor sampling 1.0 / 0.95 · **262k** (trained to 1M) · 🧪 added 2026-11-11, smoke-tested only (load 11 s, tool call) |
| `flint` | default seat in pi, omp and opencode 2026-11-17 until superseded (live configs read `qwen3.6` by 2026-12-13) | 24 GB | MoE 40B-A2.5B · `UD-Q4_K_XL` + `Flint-DFlash2-Q8_0` drafter (`draft-dflash2`, 3 draft tokens) · 262144 ctx · decode ~86 t/s with the drafter · accepts every `reasoning_effort` level with no observable change · [bench](bench/2026-11-17-speed-tuning/RESULTS.md) |
| `k2-horizon` | MoVA 36B-A4B | 21 GB | `Q4_K_M` · 131072 ctx · `reasoning_effort` high, XML tool calls · not benchmarked at depth |
| `k2-horizon-q2` | MoVA 36B-A4B, 2-bit | 13.6 GB | bartowski plain `Q2_K` · 131072 ctx · same settings as `k2-horizon` · **picked as the fastest Q2 by inference** from the 2026-11-20 quant sweep (plain K-quants beat IQ and dynamic quants on this Vulkan box); not benchmarked, **no quality measured** · 🧪 added 2026-11-30 |
| `qwen4-q2` | Qwen4 MoE, 2-bit + MTP, multimodal | 26.3 GB (+2.0 MTP, +0.9 mmproj) | Qwen4-35B-A3B (arch `qwen4exp`, ~3B active, 41 layers, 256 experts / 8 used, 2 KV heads) · bartowski plain `Q2_K` (picked over unsloth `UD-Q2_K_XL`, 27.7 GB, by the plain-K-quant-fastest-on-Vulkan rule) · unsloth MTP drafter `Q8_0` (`draft-mtp`, 3 draft tokens) + bartowski `mmproj` f16 · 262144 ctx · temp 1.0 / top-k 20 · **needs llama.cpp >= b13007** (`qwen4` pre-tokenizer; fails on b12378 and b12752 with `unknown pre-tokenizer type: 'qwen4'`; verified on b13146) · only open Qwen4 size is 35B-A3B · measured alone at 262144 ctx: ~31.7 GB whole-GPU (GTT 27.5 + VRAM 4.2, includes desktop) · smoke test on b13146 (one short prompt, tiny sample, **not a benchmark**): decode 86.3 t/s, MTP acceptance 62.7% (126/201, mean accepted length 2.88); long-context agentic use in OpenCode (~14-58k ctx) ran roughly 50-65 t/s decode (from timestamps) · not benchmarked, **no quality measured at Q2** · 🧪 added 2026-12-05 · **trial default seat in pi, omp and opencode since 2026-12-13** |
| `k2-horizon-7b` | dense 7B | 5.3 GB | `Q4_K_M` · 262144 ctx · same template settings · not benchmarked at depth |
| ~~`qwen3.8-flash-next`~~ | ~~agentic heavyweight~~ | ~~91 GB~~ | **Retired 2026-09-25, weights deleted (+90 GB).** Best agent *per turn* on 2026-09-23, but 26.8 GiB of it had no Vulkan kernel, it never fit cleanly, and its clean-box speed (26.3 t/s) equalled its fixed speed (26.5) — the slowness was never the memory problem. Kept here as a lesson, not a roster member (§6, §7) |

```mermaid
flowchart LR
  subgraph iGPU["iGPU — Vulkan/RADV, 105.47 GiB GTT cap — ONE model resident at a time"]
    R["llama-router :8100<br/>--models-max 1 (evict-before-load)<br/>--cache-ram 28672 --cache-reuse 256<br/>13 models · tiel-coder default"]
    J["openjev :8102 (standalone)<br/>16 GB, outside the router<br/>resident alongside it"]
    W["whisper-server :8080 (STT)"]
    S["sd-server :7860 (FLUX.2 klein 4B)<br/>~7 GB while generating, released when idle"]
  end
  subgraph NPU["XDNA NPU — ~3.9 GiB RAM, parallel, ~0 GTT"]
    F["FastFlowLM :52625<br/>gemma4-it:e2b (e4b installed, unserved)"]
  end
  X["SearXNG :8888 (Docker)"]
  PI["pi / pi-web (daily driver)"]
  OC["opencode (secondary harness)"]
  OM["omp (secondary harness)"]
  PI -->|"provider llama-router, model tiel-coder (default)"| R
  PI -->|"web_search"| X
  OC -->|"provider llama-router, all 16 models<br/>model + 4 agents all pinned tiel-coder"| R
  OC -.->|"small_model — session titles only"| F
  OM -->|"provider llama-router, all 16 models<br/>default/slow/task/plan all tiel-coder"| R
  OM -.->|"smol — session titles only"| F
  OM -.->|"vision fallback — tiel-coder, so no eviction"| R
  OM -.->|"dictation (STT) — own port, no eviction"| W
  OM -.->|"mnemopi embeddings — own port, no eviction"| F
```

- **⚙️ The live configs are now tracked in `configs/`**, copied verbatim from where the services read them, with `configs/sync.sh` to pull/check/restore. Git is the history — the old habit of dropping `models.ini.bak-swafull-105448`-style files next to the live config was deleted on 2026-09-25 (14 files) and is not coming back.
- **📦 The router runs the AUR prebuilt `llama.cpp-vulkan-bin`** (`/usr/bin/llama-server`, build **b11103**). For most of this doc's life the box built llama.cpp from git master; that build's entire reason (the [PR #24872](https://github.com/ggml-org/llama.cpp/pull/24872) RADV device-lost fix) is in every current prebuilt, so on 2026-09-03 it migrated to the AUR package — validated by a **64,326-token prefill clean straight through the old 53–62k device-lost zone**. ⚠️ **That validation proved the migration safe, not the bug fixed:** dense models still lose the GPU on b11103, just deeper (`gemma4-dense-q5` died at ~92,160 on 2026-09-27). The real fix is the kernel watchdog raise in §2.5. Deliberately **not** `IgnorePkg`-pinned → `yay -Syu` pulls new builds; re-verify after an update. (Official `extra/llama-cpp` is CPU-only — unusable.)
- **⚖️ Speculative decoding: it depends entirely on the draft head (revised 2026-09-27).** The 2026-09-25 blanket rejection was **too broad** — it tested only *qwen3* heads. Corrected picture: `draft-simple` with qwen3.6 as draft measured **3.9 t/s against a 17–20 t/s baseline (0.2×)**; `ngram-simple` ~10% slower; unsloth's **shared** MTP head still does not load on mainline (`check_tensor_dims: tensor 'token_embd.weight' not found` — no embedding table, mainline's loader demands a standalone model). **But gemma4 ships *standalone* MTP heads that load and win**, measured on real repo prose: `gemma4-dense-mtp` **1.67×, flat across depth** (33–44% acceptance), `gemma4-moe-mtp` **1.44× shallow decaying to 1.07× by 37k** (69→53% acceptance) — both now in the roster. The MoE decay is exactly the **expert-scatter** effect the old entry described; dense has no scatter, which is why it stays flat. Counter-example the other way: **EAGLE3 on gpt-oss loads but is a net loss at every depth** — acceptance collapses 22%→1.3% on real prose and it taxes prefill 12–34%; retired 2026-09-28. ⚠️ Blast radius unchanged — a bad draft model doesn't degrade the model, it takes it **offline**.
- **🧠 Context checkpoints replaced `--swa-full`.** Since b11103 llama.cpp keeps 32 context checkpoints by default; the old `--swa-full` workaround is **actively harmful** here (55 GiB of KV vs 5.2 GiB, and a 220 GiB allocation crash). Measured on the checkpoint path: 10,432 of 10,443 tokens reused, **8,726 ms → 210 ms (41×)**. Do not copy the old advice: gemma4-swa/ carries a superseded banner.
- **🪦 ollama is fully decommissioned** (binary, `/usr/local` libs, `~/.ollama`, user, unit) + ~10 GB of concluded ROCm/Vulkan toolbox Docker images reclaimed. *(OpenWebUI, which used to front these services, was removed 2026-11-18; its data is archived outside the repo.)*
- **⚡ Measured (solo/uncontended):** decode **qwen3.6 60.0 t/s** · **tiel-coder 57.9** · **qwen3.8 12.8**; prefill @20k **900 / 790 / 252**. *(Retired: flash-next 26.3 decode / 333 pp, settling to 17–21 t/s in real multi-turn use as KV depth grew.)* In live agentic sessions prefill measures **~600–750 t/s** at 10–25k depth, well under the synthetic figure.
- **🥇 The current default seat is `qwen4-q2` (2026-12-13), as a trial while it is still being tested.** pi `defaultModel: qwen4-q2` (thinking `medium`), omp `modelRoles.default: llama-router/qwen4-q2:medium` and opencode `model: llama-router/qwen4-q2`. It replaced `qwen3.6`, which the live configs showed as the default by then; the `flint` line below is the 2026-11-17 decision. Basis so far is one read-only look at an OpenCode repo-audit session, not a benchmark: 47 tool calls, 3 errors, no retry loops, both mismatches it reported checked out against the source data, about 50-65 t/s decode at 14-58k context, but its first answer to a "1-base" question headlined a reaper expand (a 2-base opening). Untested: depth past ~75k, the agentic gate, and any side-by-side with `qwen3.6` or `tiel-coder`.
- **🥇 The previous default seat was `flint` (2026-11-17).** pi `defaultModel`, omp `modelRoles.default: llama-router/flint:medium` and opencode `model` all point at it; chosen on the speed numbers in [`bench/2026-11-17-speed-tuning/`](bench/2026-11-17-speed-tuning/RESULTS.md) (decode ~86 t/s with the drafter), not on a capability sweep. The entries below are the earlier default-seat decisions.
- **🥇 The default seat, re-run 2026-11-11 — `qwen3.6` (MTP head, n-max 2).** A re-tuned thirteen-model sweep ([`bench/2026-11-11-roster-tuned/`](bench/2026-11-11-roster-tuned/RESULTS.md)) moved pi, omp and opencode to `qwen3.6`: it ties `tiel-coder` and `gemma4-moe-mtp` on every capability instrument, decodes **80 / 68 / 50 t/s at shallow / 28k / 100k** against tiel's 64 / 55 / 44, and was fastest or tied to a correct answer through all three harnesses. A close call, which rests on speed (the hard battery is n=1 and `tiel-coder` stays far ahead on tokens per correct answer, 450 vs 2,867); the judged columns were not re-scored. `tiel-coder` is the runner-up. Also found: **`top-k = 0` costs ~25% decode** (gpt-oss, north-mini-code, nemotron-lightning now run 40).
- **🥇 The default seat, settled again (2026-10-01) — `tiel-coder`, after a one-day detour through `gemma4-moe-mtp`.** A **16-metric, nine-model** sweep ([`bench/2026-10-01-roster-15-metric/`](bench/2026-10-01-roster-15-metric/RESULTS.md)) puts **tiel-coder first on mean rank, 1.9**, ahead of `qwen3.6` (2.3) and `qwen3.8` (2.5), at **677 tokens per correct answer against qwen3.6's 2,136**. All three harnesses point at it: pi `defaultModel: tiel-coder` · omp `modelRoles.default: llama-router/tiel-coder:minimal` · opencode `model: llama-router/tiel-coder`. ⚠️ **The seat runs at `minimal`; the benchmark measured it at `medium`** — `minimal` matches pi's existing `modelThinkingLevels` pin and the level chosen in **18 of 20** real tiel-coder selections, but it means the published accuracy figures were produced with *more* thinking than the default now gives it. ⚠️ **Only six of the sixteen metrics separated the roster; ten tied at the top**, so most rank-1s mean "not distinguishable", not "won" — and the **judged** columns (Helpful, Friendly, Planner, Writer, Research) are tainted: the blinding failed 20/20 in batch 1 and batch 3 was not blind at all, with tiel-coder as this repo's incumbent. Its **auto-scored** rank-1s (Accuracy, Endurance, Agentic, Coder, Format, Calibration, Refusal) carry no such taint.
- **🧾 …and one published number from that sweep overstates the gap.** The table reads **Intel 85 (tiel-coder) vs 100 (qwen3.6)**. Restricted to probes both models actually attempted it is **95% (36/38) vs 100% (24/24)** in round 1 and **94% (16/17) vs 100% (17/17)** in round 2: qwen3.6 hit the 700 s time budget at 713 s and **never attempted 8 probes** — `cal5`, `cal6` and all six `ref*` refusal probes — so its 100% is on the subset it finished. The real accuracy gap is **2–3 probes out of ~55**, not fifteen points. The sibling comparison is otherwise about as clean as this box gets: both 35B-A3B MoE, both 262144 ctx, identical sampling (0.6 / 0.95 / 20 / 0) and identical `reasoning-budget 4096`, differing in quant (`UD-Q4_K_XL` 22.36 GB vs `UD-Q4_K_M` 22.13 GB) and load time (9.3–9.6 s vs 13.1–13.2 s). What is *not* close is verbosity: **median completion tokens per probe 192 vs 1,230** (round 1) and 230 vs 1,433 (round 2), **median reasoning characters 289 vs 3,282** and 428 vs 4,830 (~11×), and whole-battery wall clock at an identical 58 tok/s decode **870.0 s vs 1,368.0 s** and **428.4 s vs 1,028.4 s**.
- **📉 The morning's default was reversed by a session, not by a benchmark.** `gemma4-moe-mtp` took the seat on decode speed alone (90.3 t/s, 1.24× the next fastest) and lost it the same day to a **2h47m pi session** — 125 assistant turns, 159K in / 163K out, on a real repo. In it: **3 of 4 `edit` calls failed** (two exact-match misses, one schema-invalid — `edits` emitted without the required `path`; a `write` failed the same way), and it **rewrote one `start.sh` 34 times in 59 minutes**, 32 of the 34 byte-distinct — **176,468 bytes ≈ 44,117 output tokens, 27% of the session's entire output spent retyping a file.** Both schema-invalid calls landed on large outputs (1,680 and 2,758 tokens) against a median of **528** for the 107 valid calls: its tool-argument structure degrades as output grows. Across every pi session it is **the only model in the roster that emits schema-invalid tool calls**. ⚠️ Its measured Efficiency (2,654 tok/correct, last in the roster) is itself an **undercount**: `usage.reasoning` reported **0 on all 125 turns** while the transcript held **212,880 characters (~53,000 tokens)** of actual thinking text, and the metric read from `usage`. Per-model error composition and the full diagnosis: [JOURNAL.md](JOURNAL.md).
- **🎚️ Thinking level is per-model, two models reject what the rest accept, and that is now checked.** Measured directly against the router: **seven models accept all of** `none`/`minimal`/`low`/`medium`/`high`/`xhigh`/`max`; **`qwen3.8` rejects `minimal` and `max`**; **`mistral-small4` accepts only `none` and `high`.** A rejected value is a **hard HTTP 500 from the Jinja template**, which some harnesses render as empty output with no error at all. A third valid state was measured afterwards: **omitting `reasoning_effort` entirely is never rejected** — for `mistral-small4` omitting behaves as `none` (0 reasoning characters, 112 completion tokens, against 525 and 332 at `high`). The accept-sets are encoded in **`configs/check-thinking.py`**, which `configs/sync.sh --check` now runs.
- **🧩 omp cannot reach `mistral-small4` at a valid level — so it sends no level at all.** Verified by experiment, not inferred: omp honours a `model:level` suffix in `modelRoles` but **ignores it in `enabledModels`** (pinning `mistral-small4:high` there still sent `medium`, producing **12 template rejections and 0 successes**). omp is a pi fork that **dropped both of pi's per-model levers** — binary string counts: `modelThinkingLevels` **pi 17 / omp 0**, `thinkingLevelMap` **pi 79 / omp 0**, `modelRoles` **pi 0 / omp 46**. The fix is `reasoning: false` on that model in omp's `models.yml`, which omits the field: omp now answers from it (exit 0, 0 rejections, where it previously had 12 and none). **The cost is stated, not hidden** — omp gets the *non-reasoning* Mistral, and `check-thinking.py` reports that as a **WARN**, never a silent pass.
- **👁️🎙️ omp's `vision` and `dictation` roles, wired to hardware already running here (2026-10-01).** `modelRoles.vision: llama-router/tiel-coder` is a **fallback** — omp consults it only when the active model cannot take images, and only `laguna-xs` and `gpt-oss` are text-only of the nine. In that narrow case the call **evicts whatever is resident**, because `--models-max 1` makes any cross-model call an eviction; `flm/gemma4-it:e2b` on the NPU at `:52625` is the zero-eviction alternative, at 2B against 35B. `modelRoles.dictation: whisper/large-v3-turbo` goes through a new **`whisper` provider** at `http://127.0.0.1:8080/v1` — the `whisper-server` that had been up 3.2 days with `--inference-path /v1/audio/transcriptions`, exactly the endpoint omp's `speechToTextModel` calls. Separate process, separate port: it touches neither `--models-max 1` nor `parallel 1`. **`designer` was not set** — omp *removed* the role ("`modelRoles.designer` and `@designer` are no longer built in") — and **`speech` was not set**, because nothing on this machine serves TTS. *(Pre-existing and harmless: omp's auto-discovery probes `:8080` for a llama.cpp server and logs one 404 because whisper owns that port — present since 2026-09-29, count unchanged after adding the provider.)*
- **🧵 `--cache-reuse 256` on the router — for *diverged* prefixes, not for evictions (2026-10-01).** Live in the **systemd unit**, verified on the running process (`--cache-ram 28672 --cache-reuse 256`) and on the model child it spawns. From `llama-server --help` on b11103: *"min chunk size to attempt reusing from the cache via KV shifting, requires prompt caching to be enabled (default: 0)"*. It helps where a prompt prefix has **diverged** — harness compaction, edited tool output, a changed system prompt — by KV-shifting the surviving chunks instead of re-prefilling from the divergence point. ⚠️ **It does nothing for `--models-max 1` eviction**: a model hop discards weights and KV together, and that is still handled by `--cache-ram 28672` plus `slot-save-path`. ⚠️ **256 is llama.cpp's own example value, not a measured optimum here** — and KV shifting *re-positions* cached tokens, which is an approximation carrying an **unmeasured quality risk**. It is a starting point, recorded as one. It lives in the unit and **not** in `models.ini` on purpose: `models.ini` doubles as the benchmark instrument, and conflating the two is how `74695e8` removed a crash mitigation unnoticed for two days.
- **🎯 Every harness slot that can reach the router now names `tiel-coder` (2026-10-01).** With `--models-max 1` **and** `--parallel 1`, any slot naming a *second* router model costs a full evict-and-reload per handoff. **Audited all 15 configured slots across the three harnesses: zero can now evict.** omp's `slow`/`plan` → `tiel-coder:high`, `task` → `tiel-coder:medium`, `default` stays `:minimal` — they differentiate by **thinking level, not model**. opencode gained an `agent` block pinning `build`, `plan`, `general` and `explore` explicitly, so a future edit to the top-level `model` cannot silently split them. pi needed no change: one model slot, and `spawn_subsession` takes only a `prompt`, so subsessions inherit the parent model. **Deliberately left pointing elsewhere, because they cannot evict anything:** omp `smol` and opencode `small_model` (`flm/gemma4-it:e2b`) and omp's `mnemopi.embeddingModel` (`embed-gemma:300m`) are on the **NPU at `:52625`**; omp `dictation` is whisper on **`:8080`**. Separate processes, separate ports, zero cost under `--models-max 1`.

| slot | points at | can evict? |
|---|---|---|
| omp `default` · `slow` · `task` · `plan` · `vision` (5) | `llama-router/tiel-coder` at `minimal`/`high`/`medium`/`high`/— | **no** — same model |
| omp `smol` · `mnemopi.embeddingModel` (2) | NPU `:52625` | **no** — separate process |
| omp `dictation` (1) | whisper `:8080` | **no** — separate process |
| opencode `model` · `agent.build` · `.plan` · `.general` · `.explore` (5) | `llama-router/tiel-coder` | **no** — same model |
| opencode `small_model` (1) | NPU `:52625` | **no** — separate process |
| pi `defaultModel` (1) | `llama-router/tiel-coder` | **no** — same model |
| **15 total** | | **0 can evict** |

  omp's five bundled agents are *not* extra slots — they resolve **through** these roles (`reviewer`/`security-reviewer` → `@slow`, `scout`/`sonic` → `@default`, `task` → `@task`), each with its own `thinkingLevel`. Pointing the roles at one model points the agents there too.
- **✍️ The editing seat is an open question, and the new default does not answer it.** From the owner's own session history (metadata only): **`qwen3.8` is the only model with an editing track record** — **59 `edit` calls, 14% fail, 0.6 full writes per edit**. `gemma4-moe-mtp`: **15 edits, 47% fail, 3.8 writes per edit**. **`tiel-coder` and `qwen3.6` have made ZERO edit calls** in 219 and 345 tool calls respectively, so neither has *any* editing evidence. Harness-level: pi 118 sessions / 4,843 tool calls / **3.4% fail** / 51% of sessions ≥20 messages / 5% opened-and-dropped · opencode 20 sessions / 432 calls / **6.0% fail** / 55% dropped · omp 7 sessions / 458 calls / 3.5% fail — three days old, **too thin to judge**. ⚠️ "nonzero exit" dominates every model's error count and **is not a model defect** — it is a shell command returning non-zero (a failing test, a `grep` that found nothing). All 13 of tiel-coder's errors across 219 calls are that.
- **⚡ The default seat got 1.55–1.89× faster for free (2026-09-30).** `Qwen3.8-27B-UD-Q4_K_M.gguf` ships an **MTP draft head** (`blk.N.nextn.*`) and `models.ini` never enabled it — `--spec-type` defaults to `none`, so it sat unused with nothing in any log to say so. Now `spec-type = draft-mtp`, `spec-draft-n-max = 2`: **11.98 → 18.56 t/s shallow, 10.77 → 20.32 t/s at ~16k**, production acceptance **52.9%**, mean accepted length **2.05**. The gain is *larger at depth* — the draft head's cost is fixed while the target's per-token cost grows with KV. **Sweep `n-max`, don't assume it:** accepted-tokens-per-draft rises with it while throughput falls, and n2 beat n4 by 10–15%. No other Qwen-family model on the roster has an MTP head. This **amends lesson 12** — "speculation is a net loss" was an MoE result (expert scatter); both MTP-capable *dense* models win. [`bench/2026-09-30-qwen38-mtp/`](bench/2026-09-30-qwen38-mtp/README.md).
- **💾 …and the bigger latency win was a default we never set.** `llama-server --cache-ram` defaults to **8192 MiB**. A live omp session at ~143k tripped it — `prompt state size 11978.125 MiB exceeds cache size limit 8192.000 MiB, skipping` — after which every turn re-prefilled the whole conversation: **128,910 tokens in 3,009 s at 42.8 t/s**. Until that point the slot was reusing the prefix at `f_sim_best` **0.997–0.999** with turns landing in seconds. Now `--cache-ram 28672` in the unit (raised again after the parked-state measurement below). **This dwarfs every decode optimisation here**: MTP buys 1.55–1.89×, restoring prefix reuse turns a ~50-minute turn back into ~1–3 s. Any pi/omp/opencode session past ~90–100k on a 27B model was hitting it, so check the cache-skip line before blaming a model for "getting slow at depth".
- **🥇 The default seat, re-settled (2026-09-30) — `qwen3.8` takes it from `tiel-coder`.** Six models, four scenarios, **66 runs**, n=3, one instrument. Scored on tmux-fixture discovery (12 facts), a fabrication probe (a session that does not exist) and a render task (five panes to five PNGs). **qwen3.8: 100% accuracy · 3/3 on the absent probe · 2/3 on render · 6.5 tool calls · zero fabrications · zero unsupported warrants.** tiel-coder matches it on both accuracy scenarios, produced **no images in any render run**, and needs **9.2 calls** — but is **3.2× faster in wall clock** (65 s vs 206 s). The pick survives sensitivity analysis: **qwen3.8 wins 4 of 5 weighting schemes** and loses only when wall clock is weighted at 30%, so `tiel-coder` stays documented as the latency choice. Across all 66 runs: **zero unsupported warrants, zero hollow reports.** Full tables: [`bench/2026-09-29-agentic-efficiency/`](bench/2026-09-29-agentic-efficiency/README.md).
- **🔧 …and the benchmark's first finding was in our own config, not in any model.** Four `models.ini` settings were making the comparison dishonest: both gemma4 sections carried `reasoning-budget = 1536` against 4096 everywhere else **and** a stop message that omitted the "or tool call" escape the other models are given — `gemma4-moe-mtp` hit that ceiling **30 times in six runs** and reported every pane command as `-bash`, because resolving the child process needs one more tool call the message had just told it not to make. Alongside it, `cache-type-k/v = q8_0` on three models against f16 on the rest, and `ubatch-size = 2048` on tiel-coder against 512 on everyone else. Normalised in `12a054d`/`d70f411`/`74695e8`; `temp`/`top-p`/`top-k` were **left per-model** because those are published sampling recommendations. After the fix tiel-coder went **2× faster on 42% fewer calls** and gemma4-dense-mtp went to a clean 12/12.
- **🥇 The default seat, settled (2026-09-25):** `tiel-coder` vs `qwen3.6`, same box, same day, incumbent re-run alongside the challenger. **Tiel takes the agentic axis** — **6 tool calls vs 17, 0 hard failures vs 2, 1m13s vs 1m37s, 24.4 vs 27.8 GiB** — while **qwen3.6 keeps the probes, 30/32 vs 28/32**. One number explains both columns: **mean output per hard probe 646 vs 2,186 tokens (3.4×)**. The extra deliberation buys two probe points and costs eleven tool calls. Since pi is now the only harness and pi's job is agentic, **`tiel-coder` took the default seat**. Full tables: [BENCHMARKING.md](BENCHMARKING.md).
- **🧪 …and it reproduced outside the benchmark.** The same LAN-discovery prompt run through a real harness on three models: **tiel-coder 122 s / 5 tool calls · qwen3.6 269 s / 18 · gemma4-26b 311 s / 14.** Tiel put all eight hosts in one `ssh` loop where qwen3.6 went host-by-host. Every hardware claim in its report checked out against the raw tool output — **zero confabulation across 10 hosts**.
- **🔎 Web-search (fixed 2026-09-03):** the flaky/geo-skewed search was **our own config** — `keep_only:` excluded **`google cse`**, the one engine this IP can reach. `use_default_settings: true` restored it (~0.5 s, geo-skew gone). The *scrapers* remain IP-blocked, so google cse is a **single working leg**.
- **🔄 Harness state — three, with a clear pecking order.** **`pi`** (terminal, + `pi-web`) is the daily agentic driver. Behind it sit **two slower secondary harnesses with identical provider surfaces**: **`opencode`** — mothballed 2026-09-25, **brought back 2026-09-28** (mise 1.18.32, §3.6) — and **`omp` (oh-my-pi)**, uninstalled 2026-09-25 and **reinstalled 2026-09-29** at 18.4.3, its broken provider config rebuilt to mirror opencode's exactly (§3.7). Both carry all nine router models plus `openrouter/free`, and both delegate small-model duty to the NPU. **`qwen-code` was dropped as an alternative on 2026-09-28** (§3.3). OpenClaw was retired 2026-08-31 (POC) and seeded `OpsBit`. Full arc: [JOURNAL.md](JOURNAL.md).
- **🧊 Two harness-side cache killers, found by capturing the wire (2026-09-25).** A local model's KV prefix cache is worth more than any tuning flag, and a harness can destroy it without the model being involved. Both were proven by proxying the harness's own HTTP bodies and diffing consecutive requests. **(a) Plan-mode reminder migration:** the harness attaches a ~1,570-char `<system-reminder>` to the *current* user message, then strips it from that message next turn — mutating the middle of the conversation, so everything downstream re-prefills. Measured: **45–50% of cache lost at every plan-mode turn boundary; build mode held 100.0%**. **(b) Skill-path nondeterminism:** `~/.claude/skills/*` are symlinks into `~/.agents/skills/*`, so both roots get scanned, each skill is found twice, and which path is written into the system prompt **flips per process** — and because `.claude` and `.agents` are both exactly 7 characters, **the prompt's length never changes while its bytes do**. Result: `cache_read = 0`, whole conversation re-prefilled. Cost in one live session: **39,586 tokens ≈ 12% of model time**. *(See §6.)*

---

## ⚡ TL;DR

- **The box:** GMKtec EVO-X2 — AMD Ryzen AI Max+ 395 "Strix Halo", 128 GB unified LPDDR5X (~212 GB/s), Arch/Omarchy. **One memory pool shared by CPU + iGPU + NPU** — the feature that lets a cheap integrated GPU hold models bigger than any consumer discrete card can.
- **The point:** run local **agentic coding** (and more) entirely on-device, on **Vulkan — no ROCm, no cloud**.
- **The one rule:** generation speed ≈ 212 GB/s ÷ active-bytes-per-token → favour **low-active MoE** models (fast) over dense (slow). RAM headroom ≠ speed.
- **The roster (twenty, one resident at a time, behind one router on `:8100`):** `flint` (MoE 40B-A2.5B with a DFlash 2 drafter) — **the default seat since 2026-11-17**; `tiel-coder` (MoE 35B-A3B) — the default from 2026-10-01 to 2026-11-11, best mean rank over 16 metrics and the cheapest per correct answer; `laguna-xs` (MoE 33B-A3B) — equal accuracy, fastest shallow generator (73.6 t/s); `gemma4-moe-mtp` — **119 t/s at 1.4k**, the fastest generator measured; `qwen3.6` (MoE 35B-A3B) — the reasoner; `qwen3.8` (**hybrid** 27B — 16 attention + 48 DeltaNet layers, not dense) — held the default seat 2026-09-30 → 10-01, 262k in 24.5 GiB, and the only roster model with a real editing track record; `gemma4-dense-mtp` — dense with **1.67× speculation, flat across depth**; `muse-glimmer` — creative/long-form; `gpt-oss` — fastest at every depth but **it fabricates, sandboxed only**; `lfm2.5` (MoE 24B-A2B) — 99.8 t/s decode, always thinks; `minicpm-v-4.7` and `holo4` (MoE 35B-A3B, vision) — the same architecture as `tiel-coder`, added 2026-11-11; `north-mini-code` (Cohere MoE 30B-A3B, coding agent) and `nemotron-lightning` (nvidia hybrid-Mamba MoE 30B-A3B, in-file MTP head) — text-only, added 2026-11-11; `mistral-small4` (119B MoE, 66 GB) was **dropped 2026-11-11**. Plus `gemma4-it:e2b` on the **NPU** in parallel. *(`qwen3.8-flash-next` was the 2026-09-23 agentic winner and is now retired with its weights deleted; `gemma4:26b` went with the ollama decommission 2026-09-02 and left the router 2026-09-25; OpenClaw/SkaBot on WhatsApp was the earlier harness — a POC, retired 2026-08-31.)*
- **🔧 Quant swaps, 2026-11-20.** On qwen3.6 a plain `Q4_0` decoded **74.5 t/s against 59.8** for the unsloth `UD-Q4_K_M` (plain `Q4_K_M` 69.9, `UD-IQ4_XS` 63.7, `MXFP4_MOE` 58.0): tensor types matter more than file size, and unsloth's dynamic quants are the slow ones here. With `draft-mtp` on, the gap is +11% (93.9 vs 84.4) with the same acceptance. Applied: qwen3.6, and — **inferred from that one result, not benchmarked** — qwen3.8, flint, nemotron-lightning, north-mini-code and minicpm-v-4.7 moved to `Q4_0`; qwen3.8 also moved from `draft-mtp` to a DFlash2 drafter (30.4 vs 26.1 mean t/s). ⚠️ **No quality was measured**; `Q4_0` is a legacy format. Old files are still on disk. Results: [`bench/2026-11-20-quant-choice/RESULTS.md`](bench/2026-11-20-quant-choice/RESULTS.md).
- **🟢 Working today:** coding/agentic LLMs · image generation & editing (FLUX.2 klein on Vulkan) · local STT · Tailscale access from anywhere.
- **🔑 Headline findings:** tokens/sec ≠ tasks/sec (**the harness matters as much as the model**) — and *verbosity* is the hinge: the model that thinks 3.4× longer per probe scores two points higher and makes three times the tool calls; flash-attention is auto-on and KV-quant buys nothing here; a single benchmark run *can* lie (we caught one — and later caught the *scorer* lying too); a harness can silently destroy the KV cache the whole box depends on; local agentic is **"good with scaffolding"** — ~90% of tasks local, the hard ~10% still cloud.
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
| LLM chat / coding / agentic | llama.cpp — **twenty models**, `tiel-coder` default (roster below) | Vulkan/RADV, 100% iGPU | 🟢 in use (pi/pi-web) — one resident at a time |
| Low-power parallel chat | FastFlowLM (gemma4-it:e2b) | **XDNA NPU** | 🟢 in use (opencode titles, omp `smol`, RAG embeddings) |
| Agent harness (terminal + web) | **`pi`** + **`pi-web`** | llama.cpp `/v1` | 🟢 in use |
| ~~Always-on WhatsApp agent~~ | ~~OpenClaw / SkaBot~~ | ~~ollama `/api`~~ | ⚪ retired (POC, §3.4) |
| Terminal coding agent | pi (default) · **opencode** · **omp** (slower secondary harnesses) | llama.cpp `/v1` | 🟢 in use |
| Voice-to-text (STT) | whisper.cpp `large-v3-turbo` (hot server) | Vulkan/RADV, iGPU | 🟢 in use — WhatsApp notes (§3.5) |
| Image generation | stable-diffusion.cpp / FLUX.2 klein 4B (`sd-gen`) | Vulkan/RADV, iGPU | 🟢 in use (CLI + `sd-images` skill) |
| Image editing (whole + surgical) | FLUX.2 klein reference edit (`sd-edit`, `sd-insert`); Kontext via `SD_ENGINE=kontext` | Vulkan/RADV, iGPU | 🟢 in use (CLI) |
| Access from anywhere | Tailscale | — | 🟢 in use |

Every workload runs on the single 128 GB unified pool shared by CPU, iGPU, and NPU — the architectural feature that makes a mini-PC punch far above a discrete-GPU card for large-model inference.

## 📏 The one rule that governs everything

**Token-generation speed ≈ memory bandwidth (~212 GB/s) ÷ active-bytes-per-token.** This single fact drives every model and configuration decision:

- **🐢 Dense models are slow** — every token streams *all* weights (a dense ~128B at ~80 GB → ~2.8 t/s; a dense ~28B at ~17 GB → ~12 t/s).
- **🐇 Low-active MoE models can be fast** — only selected experts stream, though attention/routing/shared layers still scale with total size. A 3B-active model at a modest ~30–40B total is fast here; a huge-total MoE still behaves dense-like.
- **📦 RAM headroom does not buy speed** — a *streaming* limit, not a capacity one. Free memory lets you *load* a bigger model; it can't make a dense one generate faster.
- **⏱️ Prompt-processing (pp) is compute-bound and fast** (hundreds of t/s); **generation (tg) is bandwidth-bound and the bottleneck.** Ingesting big prompts / RAG payloads is cheap; producing tokens is the wait.

**What the 2026-09-27/28 sweep changed — the rule held, with three amendments.** Every model × four context depths, plus a real-prose corpus ([`bench/2026-09-27-local-model-sweep/`](bench/2026-09-27-local-model-sweep/)):

- **✅ For dense models it is near-exact — now a measurement, not an estimate.** Implied bytes/token (`212 ÷ measured t/s`) lands at **102%** of `qwen3.8`'s own file size and **110%** of `gemma4-dense`'s. Dense reads everything, once, per token.
- **✅ Prefill really is compute-bound — proven by doubling the weight precision.** The `laguna-xs` Q4 and Q8 twins prefill at **76.14 vs 75.98 t/s**, 0.2% apart, with 2× the bytes to read. Prefill does not see the bandwidth wall at all.
- **⚠️ Amendment 1 — it *over*-predicts MoE, by roughly 1.4–1.9×.** Implied bytes/token as a share of the model's own file: `tiel-coder` **16%**, `laguna-xs` **16%**, `gemma4-moe` **22%**, `gpt-oss` **26%** — each well above its nominal active-parameter share (9–18%). Routing, attention and shared layers are read every token regardless of which experts fire, and scattered expert reads run at lower effective bandwidth than a contiguous sweep. Treat `212 ÷ active-bytes` as a **ceiling** on an MoE, not a prediction. *(A bytes-vs-params comparison, so the multiplier is indicative — but the direction is unambiguous and holds across four architectures. `mistral-small4` is the exception that lands on nominal: **7.7%** of 66 GB, a fifteenth of 119B touched per token.)*
- **⚠️ Amendment 2 — the denominator grows with depth, so t/s is not a constant.** KV is bandwidth too: `tiel-coder` falls **59.4 → 35.7 t/s** (−40%) from 1.4k to 167k, `gpt-oss` 73.4 → 37.7, `mistral-small4` 39.7 → 11.4. The useful corollary is measurable: the **quantisation penalty shrinks with depth**, because attention over KV is indifferent to weight precision — gemma4 Q8 retains 66 → 68 → 72 → **80%** of Q4's rate as context grows, laguna Q8 81 → 85 → **89%**. A heavier quant costs least exactly where you can least afford it anyway.
- **⚡ Amendment 3 — speculation is a real escape hatch, but only where weights are read densely.** The denominator is bytes per *forward pass*; speculative decoding divides it by accepted tokens per pass. Measured on real prose: `gemma4-dense-mtp` **1.67×, flat across depth**; `gemma4-moe-mtp` 1.44× shallow → **1.07× by 37k**, because verifying N tokens touches up to N×10 distinct experts and cancels the very amortisation speculation exists to buy. *(§7.)*

**The speed/intelligence frontier:** *fast* needs few active params; *smart* needs many total params. MoE reconciles them (many total, few active) — the sweet spot here. Cloud models are smart *and* fast only because datacenter GPUs have 15–40× this bandwidth; at ~212 GB/s you pick a point on the curve.

## 🧩 The prompt-cache tax — accounted for, and the cap lifted

**Every model runs at its native context again.** The roster-wide
`ctx-size = 151552` cap that stood from 2026-10-01 is **gone** (`e0e5ee9` capped,
this commit lifts it). It was a workaround for a cost we could not explain, and
the explanation removes the need for it.

**What the cap was hiding.** The parked prompt-cache state measured **164 KiB per
token** against **30.8 KiB** of live KV — 5.3× — and `cache-type q8_0` cut it by
only 18%. Both readings were right; the inference drawn from them was not.

**Root cause.** `qwen3.8` is not a dense attention model. Its GGUF says
`general.architecture = qwen35`, `full_attention_interval = 4`, plus a full set of
`ssm.*` keys: **16 full-attention layers, 48 gated-DeltaNet layers, 1 MTP layer.**
A recurrent state cannot be rewound, so llama.cpp takes *context checkpoints* — and
each checkpoint asks for only the non-rewindable part via
`LLAMA_STATE_SEQ_FLAGS_PARTIAL_ONLY`. Every composite cache honours that flag
(`hybrid`, `iswa`, `hybrid-idx`, `dsa-iswa`, `dsv4`). The plain one does not:

```c
// src/llama-kv-cache.cpp:2061  — llama_kv_cache::state_write
GGML_UNUSED(flags);
```

`qwen3.8`'s MTP draft context is routed to exactly that plain, non-SWA cache
(`mtp_on_hybrid_qwen`, `llama-model.cpp:2537`), so **every checkpoint stored a
complete copy of the draft KV cache** instead of a small slice.

With that, the books balance — the same two readings, decomposed (MiB):

| reading | tokens | observed | target attn | recurrent | draft | **checkpoints** |
|---|---:|---:|---:|---:|---:|---:|
| f16 | 185,020 | 36,189 | 11,564 | 150 | 723 | **23,753 (66%)** |
| q8_0 | 216,413 | 34,725 | 7,186 | 150 | 845 | **26,544 (76%)** |

Three independent routes agree the live checkpoint count sat in the high 20s: the
arithmetic bound (**≥27**, since a checkpoint cannot exceed recurrent + full draft
KV), `216,413 ÷ 8192 = 26.4` from the `--checkpoint-min-step` default, and the
**absence of any `erasing old context checkpoint` warning in 14 days of journal** —
the `--ctx-checkpoints 32` cap was never reached.

**Why `q8_0` only bought 18%:** it reaches one term of four. The recurrent state is
hardcoded `GGML_TYPE_F32`, and the draft carries its own `cache_type_k`/`_v` that
`--cache-type-k` never touches.

**The two settings that replace the cap:**

| | setting | applies to | why |
|---|---|---|---|
| bound the checkpoints | `ctx-checkpoints = 8` | all twenty | 32 → 8 copies |
| stop the draft dumping at f16 | `spec-draft-type-k/v = q8_0` | `qwen3.8` only | 4.0 → 2.1 KiB/token |

`gemma4-*-mtp` deliberately do **not** get the draft setting: their draft is a
`gemma4-assistant` whose KV cache is *shared* with the target's, and a shared cache
returns early from `state_write` (`if (other) return;`) — it contributes nothing to
park, and declaring a different type against aliased buffers only invites a
mismatch. `qwen3.8` is the one model whose draft is a separate, unshared plain cache.

Projected parked state at the full native window, against `--cache-ram 28672`:

| model | ctx | parked | |
|---|---:|---:|---|
| `qwen3.8` | 262,144 | **~14.1 GiB** | was ~34.7 GiB and refused |
| `gemma4-dense-mtp` | 262,144 | **~14.5 GiB** | 32 checkpoints alone were 14.2 GiB |

**⚠️ One model is not at its declared native window.** `mistral-small4` declares
`context_length = 1048576`, which is YaRN ×128 over a **trained 8,192**
(`rope.scaling.original_context_length`). At 22.5 KiB/token (MLA, K only, no V)
that window is **22.5 GiB of live KV on top of 65 GB of weights** — 87.5 GiB
resident before `--cache-ram`, on a 121 GiB box. It runs at **262,144**, doubled
from its old 131,072.

**⚠️ Still only `qwen3.8` is measured end-to-end.** Every other row above is
computed from GGUF geometry plus the source paths traced here, not observed. Raw KV
geometry has been a poor predictor on this box before (~30% high), so treat them as
predictions until a long session confirms them.

**What lifting the cap costs in resident memory:** almost nothing on the read side —
262k → 151k was only **3.3 GiB** measured. Live KV was never the expensive part.

## 🧠 The model roster at a glance

A six-model roster was benchmarked (2026-08-28) and consolidated to three (2026-08-30); the ollama decommission removed `gemma4:26b` (2026-09-02); `qwen3.8-flash-next` joined and took the default seat (2026-09-23) before being retired two days later. The **2026-09-27/28 sweep** — every model × four context depths × five thinking levels, plus a real-prose corpus — grew the roster to 15 while it ran, then cut it to **9**: every quantisation rung (`Q8`/`Q5`) lost to its `Q4` twin at every depth with no accuracy gain, and the plain gemma4 sections lost to their MTP variants, which share the same weights. Full data: [`bench/2026-09-27-local-model-sweep/`](bench/2026-09-27-local-model-sweep/).

All twenty live behind **`llama-router.service`** with **`--models-max 1`** — the router **evicts before it loads**, so the roster never co-resides. **236 GiB of GGUF total** (the two speculative variants share their base weights), of which `nemotron-lightning` is the largest at 24 GB. `mistral-small4` (66 GB) was dropped 2026-11-11.

| Role | Model id · quant | Type | Gen t/s (1.4k → depth) | GGUF | Accuracy (best/worst) |
|---|---|---|---|---:|---|
| **Default seat** | `tiel-coder` · `UD-Q4_K_XL` | MoE 35B-A3B (256 exp / 8) | 59.4 → **35.7** @167k | 22 GB | **28 / 28** |
| **Agentic alternate** | `laguna-xs` · `Q4_K_M` | MoE 33B-A3B (256 exp / 8) | **73.6** → 44.3 @46k | 18 GB | **28 / 28** |
| **Fastest generator** | `gemma4-moe-mtp` · `Q4 QAT` +MTP | MoE 26B-A4B (128 exp / 8) | **119.5** → 47.8 @44k | 15 GB | 28 / 28 ᵃ |
| **Reasoning / probes** | `qwen3.6` · `UD-Q4_K_M` | MoE 35B-A3B | 60.8 → 36.3 @167k | 21 GB | 28 / 21 |
| **Deep-context, lean** | `qwen3.8` · `UD-Q4_K_M` | hybrid 27B | 12.6 → 9.1 @167k | 16 GB | 28 / **27** |
| **Dense + speculation** | `gemma4-dense-mtp` · `Q4 QAT` +MTP | dense 31B | 34.0 → 23.4 @44k | 18 GB | not measured |
| **Creative / long-form** | `muse-glimmer` · `UD-Q4_K_XL` | 30B | 13.8 → 12.6 @108k | 18 GB | not measured |
| **Sandboxed only** ⚠️ | `gpt-oss` · `MXFP4` | MoE 20B-A3.6B (32 exp / 4) | 73.4 → 37.7 @111k | 11 GB | 28 / **14** |
| **Large MoE** ⚠️ | `mistral-small4` · `Q4_K_S` | 119B MoE (128 exp / 4) | 39.7 → 11.4 @111k | 66 GB | 25 / **0** |
| **Embeddings** | `nomic-embed-text-v2-moe` (+`nomic-embed-text`) | MoE embed | — | small | RAG search, on the iGPU |

Accuracy is out of 28, **after** fixing six scorer faults that mis-scored 26% of cells (BENCHMARKING lesson 15). ᵃ inherited from plain `gemma4-moe` — identical weights, and speculative decoding is distribution-preserving.

⚠️ **The two `+MTP` rows are synthetic-filler figures and read high.** Every row here was measured with `speedprobe.py`, whose repeated-sentence filler barely affects an ordinary model — but it is the most favourable input a *draft head* can see, so it inflates exactly the two speculative rows. On real prose the multipliers drop from 1.83× to **1.44×** (MoE) and 3.06× to **1.67×** (dense), over un-speculated bases of 65.2 → 46.8 and 11.1 → 8.8 t/s — i.e. expect roughly **94 → 50** and **18.6 → 14.7**, not 119.5 → 47.8 and 34.0 → 23.4. `gemma4-moe-mtp` is still the fastest generator on the box either way. **Never accept a speculation number measured on filler** (§7).

**The two warnings are the point of the whole sweep.** `gpt-oss` is the fastest model on the box at every depth *and* fabricated a complete hardware inventory in 1 run of 5 — inventing every core count and six of seven CPUs while printing "UNKNOWN used when data missing". `mistral-small4` costs 61% of GTT and returns **HTTP 500** on every `reasoning_effort` except `none` and `high` — measured 2026-10-01, so `minimal`, `low`, `medium`, `xhigh` *and* `max` are all rejected by its own chat template — while `none` (and omitting the field) gives a non-reasoning model that scored **0/28**. Speed and trustworthiness are anti-correlated here; the default seat is 5th on raw speed and 1st on trust.

Plus **`gemma4-it:e2b` on the NPU** (§4) — separate silicon, in parallel, **~3.7 GiB** of ordinary RAM and ~0 GTT, with `embed-gemma:300m` co-resident for free. It kept that seat against **19 challengers** on 2026-09-29 ([full sweep](bench/2026-09-29-flm-fleet/README.md)). Its jobs are bounded: RAG embeddings for omp, plus the `small_model`/`smol` seat in opencode and omp — session titles only (§3.6, §3.7).

**Routing (revised 2026-10-01):** `tiel-coder` for anything agentic — i.e. almost everything pi does — on the 16-metric roster sweep: best mean rank, 677 tokens per correct answer, and 3.2× faster in wall clock than the model it took the seat back from · `qwen3.8` when the job is **editing files** (the only roster model with a real edit track record) or when you need the deepest context in the smallest footprint · `laguna-xs` as its equal-accuracy alternate, and the faster choice below ~46k · `gemma4-moe-mtp` when you want raw tokens/sec and the prompt is shallow (119 t/s at 1.4k, but its prefill advantage is gone by 167k) · `qwen3.6` when the task is reasoning-shaped rather than tool-shaped · `gemma4-dense-mtp` when you want dense behaviour and can accept ~23 t/s · `muse-glimmer` for prose · `gpt-oss` **only sandboxed**, never behind `exec` · `mistral-small4` only at `high` — or with `reasoning_effort` omitted, which gives you the non-reasoning Mistral. Switching is just a different `model` in the request — but it is still **not free**: eviction plus a cold KV, so pick before the session, not during it ([the cold re-prefill budget](BENCHMARKING.md)).

**Dropped:** `qwen3.8-flash-next` (retired 2026-09-25, **weights deleted, +90 GB** — see the roster table above and §6/§7 for why a model that won on 2026-09-23 was gone two days later). `gemma4-26b` (removed from the router 2026-09-25 — its 26B gemma4 variant degenerated into a 621×-repeated phrase filling all 16,384 reasoning tokens with zero output; DRY was applied but never reproduced the fault in 21 clean runs, so the model was retired rather than trusted). Earlier: `ornith-1.5:35b`, `gpt-oss` (2026-08-30 consolidation), `gemma4:31b`, `qwen3-coder`, the small `ornith-1.5:9b` / `gemma4:e4b`, and several **uncensored** merges barred from an `exec`-capable agent. Its weights (`~/Models/gemma4-26b-q5/`, 21 GB) were deleted 2026-09-25.

## 🔑 What we learned — the key findings

- **🟢 Vulkan beats ROCm here — measured, not assumed.** A clean 2026-08-29 A/B on gemma4-26B-A4B: **Vulkan +8.5% prefill, +13% decode** — ROCm is a regression for our (all-MoE) hot roster. *(§1.2; the verdict + reversible experiment: rocm-experiment/.)*
- **🤖 The harness matters as much as the model.** The same weights spanned 3–5× in wall-time and tool-calls across agent harnesses. **pi** (fast, minimal) is the daily driver and **`opencode`** the slower, more robust alternative; pi's sweet spot is `thinking=medium`. And a single run can mislead — one pi cell "failed" spectacularly, then re-ran fine three times. *(§3.3, §3.6; numbers: [BENCHMARKING.md](BENCHMARKING.md).)*
- **🛡️ The long-session ceiling was a GPU driver bug, not the harness.** Long dense sessions silently died with `Stream ended without finish_reason` — traced (via raw `curl`, *below* any client) to an AMD RADV Vulkan crash (`ErrorDeviceLost`). Root-caused 2026-09-27 to the **amdgpu compute-queue watchdog** (`lockup_timeout`, default 2000 ms) — a *dispatch-duration* limit, not the "~53k context" threshold once claimed. Current fix: `amdgpu.lockup_timeout=2000,20000,2000,2000` on the kernel cmdline — `[GFX,Compute,SDMA,Video]`, so the compute ring that times out has a **20 s** watchdog here against the 2 s default. **The `ubatch-size = 512` pins are no longer in force**: `74695e8` (2026-09-29) raised every section to `2048` for benchmark comparability, so the raised watchdog is currently the only mitigation in place. Unvalidated at depth — see §7. *Slow-but-smart only became usable once it was also stable.* *(§2.5.)*
- **📉 tokens/sec ≠ tasks/sec — proven three times, in both directions.** The fastest generator on the box (Laguna-XS, 86 t/s) *wasted* the most time in the agent loop (54 calls, wrong answers). The mirror image (2026-09-23): **flash-next decodes 2.3× slower than qwen3.6 yet finishes the same agentic task first** — 4 tool calls vs 15. And the cleanest case of all (2026-09-25): **`tiel-coder` and `qwen3.6` decode within 4% of each other** (57.9 vs 60.0 t/s) and are the same size and architecture class, yet Tiel finishes in **6 tool calls against 17**. Speed was never the variable. Route agents by wall-time-to-correct-answer, not tg. *([BENCHMARKING.md](BENCHMARKING.md).)*
- **🗣️ Verbosity is the agentic variable.** With tg, size and architecture held constant, the one number that separated the two 35B-A3B MoEs was **output per hard probe: 646 vs 2,186 tokens (3.4×)**. The verbose model scored **two points higher on probes** and made **three times the tool calls with two hard failures**. Deliberation helps when the task *is* deliberation and hurts in a loop where every token becomes the next turn's prefill. It also showed up as format adherence: qwen3.6 failed `H6_strict_format` on **both** runs, emitting empty output after 2,074 and 796 tokens — the same faculty that produces a well-formed tool call. *(2026-09-25.)*
- **🎛️ Most "tuning" is a no-op or already done.** Flash attention is auto-on (`--flash-attn auto`); KV-cache quantization measurably saves nothing — on MoEs *or* dense models (weights dominate bytes/token, not KV); the real speed levers are model choice and context window. *([BENCHMARKING.md](BENCHMARKING.md).)*
- **🎚️ Sampling matters, but "official" isn't automatically better.** Stock tags baked `temperature 1` (the thinking value); the first fix — per-model `-tuned` Modelfiles — **regressed** into canned replies and was reverted. Official sampling is now baked per model; per-model still matters (Qwen 0.7 vs Gemma *stays* 1.0 per Google). What actually settled the roster was a **reliability-gated agentic benchmark**: 5 of 6 models flawless, and the one that isn't — `gpt-oss` — is the *fastest*, which is exactly why you don't pick a driver on tokens/sec. *(§2.6; the benchmark: [BENCHMARKING.md](BENCHMARKING.md).)*
- **🪫 Context sizing is the local-agent trap (and native discovery can't do it).** Auto-discovery gives no `num_ctx`, so sessions loaded at a 32 K default — and once the ~20 K tool+persona scaffold fills that, replies **truncate at ~64 tokens**. Explicit per-model context is mandatory. *(§3.4, historical POC.)*
- **🗣️ The iGPU does whisper too — once you find the missing backend.** `ggml-vulkan` alone crashes; it needs `ggml-cpu` installed alongside it, after which STT runs ~12× CPU on the iGPU. WhatsApp voice notes now transcribe locally. *(§3.5.)*
- **🧊 A harness can destroy the KV cache the model's speed depends on — and it is invisible without the wire.** Two mechanisms, both proven on 2026-09-25 by proxying the harness's HTTP bodies and diffing consecutive requests: a plan-mode `<system-reminder>` that **migrates between user messages turn to turn** (mutating the middle of the conversation → **45–50% of cache lost per turn**, where build mode held **100.0%**), and a duplicated skill tree scanned from two roots whose chosen path **flips per process** — invisible because `.claude` and `.agents` are both 7 characters, so the system prompt's *length* is identical while its *bytes* differ, costing a **full** re-prefill. Neither is the model's fault and neither shows up in any token counter that reports only totals. *(§3.6.)*
- **🧩 "Fits in GTT" is not the same as "fits".** On a UMA APU, GTT *is* system RAM — pinned and non-evictable — so a model's GPU half and its host half compete for one 121.5 GiB pool. flash-next had a 26.8 GiB tensor with no Vulkan kernel that *must* stay host-side; whether that half is file-backed (`mmap`, degrades to disk reads) or anonymous (`none`, degrades to swap) decides how it fails, and only shrinking the KV made it stop failing at all. It was retired on 2026-09-25, but the lesson outlives it. *(§6.)*
- **🧠 A second engine for free — the NPU.** FastFlowLM runs a 4B chat model on the XDNA NPU *in parallel* with the GPU LLMs (~10 GB RAM, no GPU contention) — a low-power RAG-chat sidekick. *(§4.)*
- **🔀 One router beat three units.** Three per-model systemd units meant a model hop was a `systemctl` dance *plus* a cold server *plus* a cold KV. `llama-server --models-preset ... --models-max 1` collapses that to a `model` field in the request, evicting before it loads so the roster can exceed memory in total while never co-residing. *(2026-09-25; the topology box above.)*
- **⚡ Speculative decoding pays *on dense*, fades on MoE — and the head matters more than the box.** Draft-model 0.2× and n-gram ~10% slower still stand for qwen3, and unsloth's *shared* MTP head still won't load. But gemma4's *standalone* heads win: **dense 1.67× flat across depth**, MoE 1.44× shallow → 1.07× by 37k. Verifying N tokens touches up to N×10 distinct experts, which cancels the bandwidth amortisation on MoE — dense has no scatter, so it keeps the full gain. *The one rule has a speculation escape hatch, but only where weights are read densely.* *(Revised 2026-09-27; §7.)*
- **🪶 The right job for a small model is a bounded one.** Both NPU models failed the same test on 2026-09-25 — **neither emitted a tool call** — with mirror-image symptoms: `llama3.2:1b` fabricated six citations and an invented CLI rather than search; `gemma4-it:e4b` described the correct plan then asked the operator to run it. Neither belongs in an agent's driver seat. Given a *bounded* job (opencode session titles) gemma4 scored 6/6 clean against opencode's real title prompt while llama3.2 was 3/6, leaking the prompt's own `<examples>` block into the output. ⚠️ Even inside that envelope it stays literal: in the field it titled a session *"Introduction to Plan Mode System Reminder"* — naming the injected reminder instead of the user's actual request. *(§4, §3.6.)*
- **🔬 Check the instrument before you believe the verdict.** The agentic scorer graded the **first line containing the hostname**, which on a well-formed report is the prose preamble, not the data row. It marked a correct model **24/28** and nearly had it written up as fabricating data. The model had gathered *and* reported correctly. A checker that finds the first match instead of the right one will quietly penalise good output — dry-run it against a known-correct answer in the format you will actually receive. *(2026-09-25; the fix is in `bench/agentic.py`, [BENCHMARKING.md](BENCHMARKING.md) lesson 15.)*
- **🕳️ A model's benchmark score describes it at benchmark depth, and nothing else.** `tiel-coder` won the agentic gate at ~20k context, then in a live 41-minute session ran **50 tool calls with zero errors** up to ~75k KV and at **128k–146k** dropped the `ssh` wrapper from a remote command **eight times in thirteen minutes** — executing a macOS path locally and reading the error as proof the remote binary was missing, having already held a successful listing of it. One operator sentence broke the loop; it then self-corrected and finished the task cleanly. Its *data* stayed faithful throughout; what it invented were the **justifications** ("Sandy Bridge", "`brew list` shows uninstalled", "`capture-pane -P` returns empty") — none observed, each attached to a conclusion that was usually right, and all invisible to a checker that scores facts. *(2026-09-25; [BENCHMARKING.md](BENCHMARKING.md) lessons 17–18.)*
- **🎨 Beyond text.** FLUX.2 klein 4B generates and edits images on Vulkan (no ROCm/PyTorch) through the `sd-gen`, `sd-edit` and `sd-insert` CLIs and the `sd-images` skill. *(§5.)*
- **☁️ The cloud line.** On independent agentic benchmarks, box-fitting models resolve far below vendor claims: **local agentic is "good with scaffolding," not cloud-parity.** Practical split: hard ~10% on cloud, everything else local. *(§2.4.)*

## 🛣️ On the roadmap (researched, not yet built)

- **🎙️ Voice — STT now BUILT, TTS next:** [whisper.cpp](https://github.com/ggml-org/whisper.cpp) speech-to-text is **live** — `large-v3-turbo-q5` running *hot on the iGPU* (Vulkan, ~12× CPU) as a resident `whisper-server` (`:8080`), so **WhatsApp voice notes transcribe locally** instead of via the cloud (§3.5). Still to add: [Kokoro](https://github.com/hexgrad/kokoro) or Piper on CPU (TTS) for a fully-local voice loop.
- **🎵 Music generation:** [ACE-Step](https://github.com/ace-step/ACE-Step) / MusicGen / Stable Audio Open — PyTorch, so ROCm-in-Docker or CPU (ACE-Step is small enough for CPU).
- **🎬 Video generation:** the sd.cpp binary supports Wan 2.1/2.2 (`-M vid_gen`) but Vulkan is weak/broken for it; the working gfx1151 paths are ROCm-only (ComfyUI-ROCm, or LTX-2 via [TheRock](https://github.com/ROCm/TheRock)) — the fragile path this stack avoids, and minutes-per-clip on an iGPU regardless.
- **🧑‍🎨 Identity / face reuse:** the current FLUX.2 klein / FLUX-Kontext stack does scene-generation and editing but **not identity preservation** (reproducing a *specific* person's face). The local-friendly way to add it is **face-swap** — [FaceFusion](https://docs.facefusion.io/) with InsightFace `inswapper`, ONNX on **CPU (no ROCm)** — to drop real faces into generated or existing images (e.g. colleagues into a painting). Identity-adapter diffusion (PuLID / InstantID / IP-Adapter-FaceID) is the alternative but needs the ROCm-PyTorch path this stack avoids and struggles with many identities at once.
- **✅ A small task/utility model — RESOLVED 2026-09-25, overturned, then partly obsoleted the same day.** The analysis ([is-4b-for-me.md](is-4b-for-me.md)) recommended one 1–3B model on a *second iGPU llama.cpp server*, explicitly **not** the NPU. What shipped instead is **a gemma4 NPU model** doing opencode's session titles (§3.6) — no second GPU server, no GTT, a few GiB of ordinary RAM. *(`e4b` originally; `e2b` since 2026-09-29, §4.)* The reasoning that ruled the NPU out was about *agentic* use, which still holds absolutely (§4); titles are a bounded text-in/text-out job, exactly the NPU's envelope. ⚠️ **opencode was then mothballed hours later** and that consumer went quiet — until opencode returned on **2026-09-28**, which put it back to work. The NPU's live jobs are now opencode's session titles and RAG embeddings (OpenWebUI was removed 2026-11-18, so its title/tag/RAG-rewrite calls.
- **🤖 Autonomous personal assistant — BUILT, then retired (POC):** [OpenClaw](https://openclaw.ai/) was stood up as **SkaBot**, always-on and live on **WhatsApp**, pointed entirely at local ollama (native `:11434` API, **not** `/v1`, which breaks tool calling). It turned the box from on-demand tools into a *proactive* assistant — then was **retired 2026-08-31** (too obtrusive/complex; ~6 config stores; docs-vs-reality gap) with its lessons seeded into `OpsBit`. The ops lessons remain instructive (§3.4); the full arc: [JOURNAL.md](JOURNAL.md); the portable SDLC playbook it distilled: OPENCLAW_SDLC.md.

---

# 🔧 Part II — The technical reference

## 1. 🏗️ System architecture & setup

### 1.1 GPU memory — the GTT route (not a VRAM carve)

The **BIOS UMA / "Dedicated Graphics Memory" is set to its minimum (512 MB–4 GB)**, and the iGPU is granted memory dynamically via GTT with a kernel parameter. This yields **~105–108 GiB** usable to the GPU while Linux keeps whatever the model is not using — superior to a fixed VRAM carve, which permanently steals RAM and caps the GPU lower.

`/etc/default/limine`, appended to `KERNEL_CMDLINE[default]`:
```
ttm.pages_limit=27648000 ttm.page_pool_size=27648000
```
(27,648,000 × 4 KiB = 113,246,208,000 B = **105.47 GiB** exactly. `amdgpu.gttsize` is deprecated; `ttm.pages_limit` is the current knob. Verify: `cat /sys/class/drm/card1/device/mem_info_gtt_total` → 113,246,208,000; `free -h` → ~121 GiB. The full cmdline and the kernel it runs on: §1.6.)

### 1.2 Compute backend — Vulkan (RADV), not ROCm

The backend is **Vulkan/RADV on the `amdgpu` kernel driver**, for every model the router serves. Why not ROCm:

- On `gfx1151`, ROCm's rocWMMA/HIP flash-attention path **deadlocks large models** (notably gpt-oss) at graph-init; RADV is stable and equal-or-faster for MoE generation.
- This is *not* a driver change — `amdgpu` sits under both; Vulkan and ROCm are userspace stacks. Switching would be a per-server backend swap, not a system overhaul. (ROCm tooling like `rocm-smi` can remain installed; §6 explains why its readouts are unreliable.)
- **✅ Re-tested 2026-08-29 — Vulkan still wins:** A/B on `gemma-4-26B-A4B Q4_0` (`llama-bench`, pp512/tg128, `-r 3`): **Vulkan 1203 pp / 66.3 tg vs ROCm-10.0 1109 pp / 58.7 tg (+8.5% prefill, +13% decode)**. The "ROCm wins prefill +20–50%" claim is real but **dense-model-only**; on a low-active MoE (our entire hot roster) RADV's decode is faster and its prefill holds. Only a **dense** model on long-context prefill is worth revisiting ROCm for. The full reversible experiment + verdict: rocm-experiment/README.md.
- ⚠️ **Time-sensitive:** mid-2026, ROCm 7.13 finally got gfx1151 and wins prefill on big MoE — but RADV still wins decode (our binding metric) + stability. This Vulkan-over-ROCm decision is the single most likely thing here to flip — re-test before replicating.

**Historical (ollama era):** the two mandatory env vars (`OLLAMA_VULKAN=1`, `OLLAMA_IGPU_ENABLE=1` — without them everything silently runs on CPU), the `GGML_VK_VISIBLE_DEVICES` multi-index enumerator crash, and the AUR `ollama-vulkan-bin` dead end are recorded in [JOURNAL.md](JOURNAL.md). The **migration decision record** (why llama.cpp over ollama, why llama-swap was rejected): MIGRATION.md.

### 1.3 ollama — system service + owned drop-in (HISTORICAL)

🪦 *ollama was decommissioned 2026-09-02 — this section is a historical pointer, not a live config.*

The ollama-era setup: official install as a **system** service (user `ollama`, models `/var/lib/ollama/.ollama/models`), an owned drop-in `/etc/systemd/system/ollama.service.d/override.conf` with six vars (`OLLAMA_VULKAN=1`, `OLLAMA_IGPU_ENABLE=1`, `KEEP_ALIVE=-1`, `MAX_LOADED_MODELS=3`, `CONTEXT_LENGTH=262144`, `NUM_PARALLEL=1`), `LOAD_TIMEOUT 15m`, KV f16 default, `OLLAMA_HOST 127.0.0.1`, per-model `num_ctx` vs global-only scoping. Full detail: [JOURNAL.md](JOURNAL.md). The one constraint that outlived ollama — **`NUM_PARALLEL=1` ↔ 262144 context are mutually exclusive** (N>1 reserves N×ctx KV → `GGML tensor not allocated` 500-crash on real large requests) — is documented in [BENCHMARKING.md](BENCHMARKING.md).

### 1.4 Storage, swap

- **TRIM:** `:allow-discards` on the `cryptdevice=…:root` param (LUKS passthrough) + `fstrim.timer`. btrfs also auto-enables continuous async discard.
- **Swap is two layers — and the figure documented here was stale (corrected 2026-09-28).** `/etc/systemd/zram-generator.conf` still reads `zram-size = 16384`, but a **distribution drop-in overrides it**: `/usr/lib/systemd/zram-generator.conf.d/90-omarchy.conf` sets `zram-size = ram` with `swap-priority = 100`. Live reality: **zram0 = 121.5 GiB** (zstd, pri 100) *plus* the on-disk **`/swap/swapfile` = 62.4 GiB** (pri 0), which is also the hibernation target `resume=` points at (§1.6). zram is tried first; the encrypted swapfile is the overflow. **Read the effective size with `zramctl`, not the config file.**
- **Tuned to keep RAM for the GPU:** `vm.swappiness = 10` (`/etc/sysctl.d/99-swappiness.conf`, 2026-09-07 — *"lean toward RAM-for-GPU; swap only as last resort"*) and `vm.page-cluster = 0` (`/etc/sysctl.d/95-zram.conf`). With `zswap.enabled=0` on the cmdline (§1.6) zram is the only compressed layer — no double compression.

### 1.5 Omarchy

This box runs **Omarchy**, so packages go through its wrappers rather than raw pacman:

| Command | What it does |
|---|---|
| `omarchy pkg add <pkgs>` | install |
| `omarchy pkg drop <pkgs>` | remove (if present) |
| `omarchy update` | full update — snapshots, git, pacman, AUR, firmware |
| `omarchy-refresh-limine` | re-flush limine after `KERNEL_CMDLINE` edits |

Raw `pacman`/`yay` still work, but the Omarchy commands are the supported path. The full as-applied reproduction sequence (limine + reboot → fstrim → zram → engine install → drop-in → models → clients → power Balanced 85 W) and its sanity checks are the ollama-era record in [JOURNAL.md](JOURNAL.md).

### 1.6 The kernel — `linux-omarchy`, not stock Arch

⚠️ **Undocumented until 2026-09-28.** The running kernel is **`linux-omarchy 7.2.5-3`** (built 2026-09-14, installed **2026-09-19 11:56** via `pacman -S --needed linux-omarchy linux-omarchy-headers`) — *not* the stock Arch `linux` package. Stock **`linux 7.2.3.arch1-3` is still installed**, both module trees are present (`/usr/lib/modules/{7.2.3-arch1-3,7.2.5-3-omarchy}`), and limine's `BOOT_ORDER="linux-omarchy, linux-omarchy-*, *, *fallback, Snapshots"` is what makes the Omarchy build the default and the stock one the fallback.

**Why it matters to the rest of this page:** every measurement in the 2026-09-27/28 sweep, the DeviceLost root-cause and the `amdgpu.lockup_timeout` fix (§2.5) were taken on **7.2.5-3-omarchy**. `amdgpu`, RADV's kernel side and the compute-queue watchdog all live in that build. Replicating on stock Arch is a *different kernel* — re-measure the crash thresholds rather than assuming them.

Verified build config (`zcat /proc/config.gz`): `CONFIG_PREEMPT=y` (full preemption) · `CONFIG_HZ=1000` · `CONFIG_SCHED_CLASS_EXT=y` (sched_ext) · `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE=y` · `CONFIG_ZSWAP_DEFAULT_ON=y` — that last one is overridden at boot by `zswap.enabled=0`, which is why zram is the only compressed layer (§1.4).

**The full cmdline, as running** (`cat /proc/cmdline`), assembled from the `KERNEL_CMDLINE[default]` lines in `/etc/default/limine` (tracked as `configs/boot/limine`) and flushed with `omarchy-refresh-limine`:

| Parameter | Why | Whose |
|---|---|---|
| `ttm.pages_limit=27648000` `ttm.page_pool_size=27648000` | the GTT grant — 27,648,000 × 4 KiB = **105.47 GiB** (§1.1) | **ours** |
| `amdgpu.lockup_timeout=2000,20000,2000,2000` | compute-queue watchdog 2 s → 20 s — the DeviceLost fix (§2.5) | **ours** |
| `zswap.enabled=0` | zswap off although the kernel builds it on; zram is the compressed layer (§1.4) | Omarchy install |
| `resume=/dev/mapper/root` `resume_offset=2804831` | hibernate to `/swap/swapfile`, written by `omarchy-hibernation-setup` (mkinitcpio `omarchy_resume.conf` + `resume` hook) | Omarchy |
| `cryptdevice=PARTUUID=…:root:allow-discards` `root=/dev/mapper/root` | LUKS root; `allow-discards` is the TRIM passthrough (§1.4) | Omarchy install |
| `rootflags=subvol=@ rw rootfstype=btrfs` | btrfs root subvolume | Omarchy install |
| `rtc_cmos.use_acpi_alarm=1` · `initramfs_async=0` | RTC wake via ACPI; serialised initramfs unpack | Omarchy |
| `quiet splash loglevel=0 systemd.show_status=false rd.udev.log_level=0 vt.global_cursor_default=0` | silent boot | Omarchy cosmetics |

Only the first two rows belong to this project; the rest is the distribution's. ⚠️ **`omarchy update` can pull a new `linux-omarchy`** — re-verify the watchdog fix (§2.5) and `mem_info_gtt_total` after one, the same way the llama.cpp prebuilt is re-verified after a `yay -Syu` (§1.2).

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
| SWA / gemma fresh-session penalty | gemma4-swa/README.md + [BENCHMARKING.md — A/B](BENCHMARKING.md) |

### 2.3 Interactive vs batch

A slow reasoner (today the **hybrid** `qwen3.8` at a measured **12.8 t/s**; the since-dropped `muse-glimmer` was ~12 t/s) is fine for a single deep interactive question, but the delay **compounds across an agentic loop** — measured at **3m47s vs 1m08s** for the then-fastest agent on the identical seven-machine task. It fits a batch seat where no human waits: overnight corpus jobs (summarize/classify/tag), codebase-wide passes (docs, test stubs, audits), RAG prep, one-shot "think hard about X." Rule of thumb: **interactive → fast MoE; batch or single deep question → smart dense is fine.**

> **↪ Refined 2026-09-25.** "Fast MoE" is not one thing. The roster's two 35B-A3B MoEs decode within 4% of each other and still split the job: `qwen3.6` is the *token* winner (60.0 t/s) and `tiel-coder` is the *task* winner (6 tool calls vs 17). For an agentic loop pick the one that takes fewer turns; for generating a lot of text pick the one with more tokens/sec. *(This replaced the 2026-09-23 reading, where the task winner was `qwen3.8-flash-next` — same conclusion, different model, and this time without a 2.3× speed penalty to trade away.)* ([BENCHMARKING.md](BENCHMARKING.md))

### 2.4 Best-local reality and the cloud line

`qwen3.6:35b` is the best all-rounder — a strong coder near the top of the intelligence ranking (AA v4.1 = 32) *and* fast; it beat the coding-specialist `qwen3-coder-next` in real agentic tests. `muse-glimmer:30b` carried a stronger broad quality signal at ~5× the latency. `gemma4:31b` winning one inventory cautions against declaring a universal "smartest" model from a tiny sample.

Stronger-on-paper models are **cloud-only** (MiniMax-M2, GLM-5.x/4.7, DeepSeek-V4, Kimi) — running one locally needs a GGUF sideloaded into standalone llama.cpp. On independent agentic benchmarks ([SWE-Bench Pro](https://scale.com/leaderboard)), box-fitting models resolve far below vendor claims: **local agentic is "good with scaffolding," not cloud-parity.** Practical split: the hard agentic ~10% on cloud, everything else local.

**Removed earlier (2026-08-13, ~221 GB):** `laguna-xs` (86 t/s but 54 calls/10 fails/wrong OSes — ⚠️ **reversed 2026-09-27**: `laguna-xs-2.1` under llama.cpp/Vulkan scored **28/28 at all five thinking levels**, the joint-best accuracy on the box, and is back in the roster; the 2026-08-13 verdict was an ollama-era result on an older build), `laguna-s` (96 GB, 11.7 t/s, noisy), `nemotron-3.5-lightning` (Vulkan SSM stalls), `mistral-medium-3.5` (2.8 t/s, no final answer); before that `gpt-oss:120b` (underperformed smaller peers) and `qwen3-coder-next` (lost to qwen3.6). Every candidate's fate is in the [BENCHMARKING.md](BENCHMARKING.md) ranked table.

### 2.5 Long context & the DeviceLost crash (canonical)

- **Windows:** `tiel-coder`, `qwen3.6` and `qwen3.8` all run at 262K context (`-c 262144`) with pi's `contextWindow` matching; `muse-glimmer` at 131k. *(Historical: `qwen3.8-flash-next` ran 262144 briefly from 2026-09-23, was capped back to 65536 because `--load-mode none` stranded ~28 GiB in swap, and was retired entirely on 2026-09-25.)* **Measured KV cost at 262K: +6.3 GiB on the qwen3.6 MoE but +15.2 GiB on the dense qwen3.8** — nearly its own weights again (16.2 GiB), which is why the *smallest* model on disk is the *second-largest* in memory. Budget a model as `quant + KV(window)`, never by its GGUF alone ([BENCHMARKING.md](BENCHMARKING.md)).
- **Deep context slows tg *gradually*:** qwen3.6 ~68→45 t/s from 2k→65k (~1.5×, not the "7–8× collapse" once claimed); decode drops ~50–60% at full 262K. KV stays cheap on MoE/hybrids, so a large ceiling is fine to leave on — cost is paid only as the conversation deepens, and mildly. (Curves: [BENCHMARKING.md](BENCHMARKING.md).)
- **⚠️ The dense-model DeviceLost crash — root-caused 2026-09-27.** On RADV Vulkan a dense model (`qwen3.8`, `muse-glimmer`, `gemma4-dense`) **loses the GPU** (`ggml_vulkan: device lost on Vulkan0` / `ErrorDeviceLost`, core-dumping the runner). **It is not a context threshold.** The cause is the **amdgpu compute-queue watchdog**: `lockup_timeout` defaults to **2000 ms**, and any single dispatch that overruns it has its queue killed — `amdgpu: ring comp_1.1.1 timeout` in `dmesg`, followed by a MODE2 GPU reset. Depth matters only because deeper prefill makes each dispatch slower; the trigger is **dispatch duration**, not context size. That is why the old "~53k" figure never reproduced consistently and should not be relied on — the real threshold moves with `ubatch`, model density and depth. Measured 2026-09-27: **63 ring timeouts + 2 MODE2 resets** in a single dense-Q4 run. Related upstream: llama.cpp [#20515](https://github.com/ggml-org/llama.cpp/issues/20515)/[#21724](https://github.com/ggml-org/llama.cpp/issues/21724). It is **below the harness** — reproduced with raw `curl`, so every client inherits it equally, and no client-side timeout (`httpIdleTimeoutMs`) prevents it.

| Era | Fix | Status |
|---|---|---|
| ollama (historical) | pin `num_batch=128` in a per-model Modelfile → smaller submits stay under the watchdog. Verified stable to **122k**, ~10% slower prefill, **no** tg cost (batch only affects prefill). `num_batch` can't be set via `/v1`, so the Modelfile was the correct universal layer; re-apply after any `ollama pull`. | 🪦 removed with ollama — [JOURNAL.md](JOURNAL.md) |
| llama.cpp (historical) | [PR #24872](https://github.com/ggml-org/llama.cpp/pull/24872) (UMA auto-disable) was once recorded here as having fixed it upstream. **That was wrong** — the crash reproduces on build **b11103**, which postdates the PR (measured 2026-09-27). The claim that "the old `-ub 256` cap is obsolete" was wrong for the same reason: a micro-batch pin is still load-bearing. | ❌ falsified |
| llama.cpp — micro-batch pin | ⚠️ **Removed 2026-09-29 by `74695e8`; all nine sections now run `2048`.** Historical result below. `ubatch-size = 512` per section. **Fixes sparse/MoE**: `gemma4-moe` ran 2/2 clean with zero ring timeouts and completed a full **166,660-token** prefill. **Insufficient for dense** — `gemma4-dense-q5` still lost the device at ~92,160 *at* `ubatch 512`. Cost: ~2% prefill. | 🟡 superseded by the watchdog raise below — **and `ubatch 2048` at depth is the open question of §7**, not a settled win |
| kernel — watchdog raise (current) | `amdgpu.lockup_timeout=2000,20000,2000,2000` via `KERNEL_CMDLINE` in `/etc/default/limine` + `limine-update` → compute queue **2 s → 20 s**, other rings untouched. **Verified 2026-09-28** on `linux-omarchy 7.2.5-3` (§1.6): `gemma4-dense-q5` reached **124,928 tokens** (`truncated = 0`, **0** ring timeouts) where it previously died at ~92,160. Costs nothing at shallow depth (44.5k row: 98.4 pp / 7.52 tg vs 93.6 / 7.48 before). | 🟢 live |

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

| | **llama-router** (iGPU) | **FastFlowLM / `flm`** (NPU) |
|---|---|---|
| Silicon | iGPU (Vulkan/RADV) | XDNA NPU |
| Port / APIs | `:8100` — OpenAI `/v1` | `:52625` — OpenAI `/v1` + Ollama-style `/api` |
| Lifecycle | **one** always-on unit; **one model resident**, auto-loaded on demand, **evicted before the next loads** (`--models-max 1`) | **one** model resident at a time; swaps on request |
| Adding a model | a new section in `models.ini` + restart | `flm pull <tag>` |
| "what's loaded?" | `curl :8100/v1/models` lists the *declared* roster; `cat /sys/class/drm/card1/device/mem_info_gtt_used` shows what's actually resident | no `ps` — observe with `xrt-smi examine` |
| Memory | GTT, 105.47 GiB hard cap | ordinary RAM (~3.9 GiB), **~0 GTT** |

⚠️ **Both engines' `/v1/models` lie, in opposite directions.** The router lists every **declared** section whether or not it is loaded. FLM lists its entire **downloadable catalog** — 36 entries — regardless of what is installed, and *requesting an uninstalled tag silently downloads it*. Neither answers "what is loaded right now". The real gate for a client is its own allow-list (opencode's `provider.flm.models` and omp's `enabledModels`, which each hold exactly one flm entry; pi, which now declares no flm provider at all). ⚠️ **That gate got more load-bearing on 2026-09-29:** the fleet sweep left **22 tags installed, 93 GB on disk** — any typo'd tag is now a real model that will load.

**Mental model:** pick the **engine by silicon** (iGPU/llama.cpp for smart/fast/agentic; NPU/flm for low-power parallel work with a *bounded* job) and the **client by task** (**pi for everything agentic**, the `sd-*` CLIs for images). *(**opencode** (§3.6) and **omp** (§3.7) hold the secondary seats — slower, more ceremonious, identical provider surfaces.)*

### 3.1 pi — the daily agentic harness (canonical config)

**Why pi holds the daily-driver seat** (the head-to-heads are in §3.3 — pi kept the seat):

- **🔓 Local-first and open.** A terminal-native, open agent fitting the no-cloud premise. The mainstream alternatives — Claude Code, GitHub Copilot CLI, OpenAI Codex CLI — are cloud-assistant tools that only *tolerate* a local backend, built around cloud models, accounts, and telemetry.
- **🪶 Minimal by design.** A lean system prompt and little per-turn ceremony. This is about *fixed per-turn overhead*, not total spend — pi trades tokens for depth, a knob you turn down with the thinking level.
- **🔎 Depth on real work.** In the four-harness comparison ([BENCHMARKING.md](BENCHMARKING.md)) pi went furthest past a literal reading of the task; its one weakness — thrashiness at `thinking=high` — is a tunable knob, not a design flaw.
- **🧪 The alternatives, and the one that stuck.** Claude Code on a local backend API-errored and was unusable; `codex` won the one-off benchmark but didn't hold up as a daily driver; `copilot` was competent but cloud-oriented. **`qwen-code`** held up in a full benchmark but showed no edge outside Qwen weights, was never adopted or configured against the current roster, and was **dropped as an alternative on 2026-09-28** (§3.3). The seats that survive are **`opencode`** (§3.6) and **`omp`** (§3.7) — **the slower secondary harnesses**: heavier per turn (larger system prompt, more ceremony, a duplicated skill scan that costs real prefill) and correspondingly harder to knock over. **pi stays the daily driver; reach for opencode or omp when pi misbehaves.**

**Mechanics (current — the live files are in `configs/pi/`):**
- **`~/.pi/agent/models.json`** declares **three** providers: **`llama-router`** (`http://127.0.0.1:8100/v1`, **all sixteen** router models, names normalised to `<Name> · <architecture> · <quant> · <context>`) and **`openrouter`** (`openrouter/free`, key by indirection: `!cat ~/.config/openrouter/key`). The **`flm`** provider (`gemma4-it:e2b` on the NPU) was removed on 2026-09-29 and **wired back in on 2026-11-11**; pi still has no small-model setting, so it is selectable but not a default. *(Historical: it was once a **disposable cache** regenerated by `ollama launch pi`; that era is over — the file is maintained by hand.)*
- **🔎 Web search is local too — pi's `web_search` is a hand-written extension, not a built-in.** `~/.pi/agent/extensions/searxng-web-search.ts` (59 lines, dependency-free) registers the tool against the **SearXNG** container, `http://127.0.0.1:8888/search?format=json` (override with `SEARXNG_URL`). It deliberately **does not** register `web_fetch` — the `pi-smart-fetch` package owns page extraction (browser-like TLS + Defuddle readability), so search stays on the robust local metasearch and fetching stays with the better extractor. ⚠️ It inherits SearXNG's **single working leg**: every scraping engine is blocked from this residential IP and only the keyless `google cse` endpoint answers, so an API-key engine remains the durable fix ([JOURNAL.md](JOURNAL.md)). Tracked at `configs/pi/extensions/`.
- **`settings.json` is the only maintained config.** Note pi **persists the last-used model/thinking level** back into it, so it drifts with use — expect `configs/sync.sh --check` to report that.
- **2026-10-01 settings:** `defaultProvider`/`defaultModel` = **`llama-router` / `tiel-coder`** (it held the seat 2026-09-25 → 09-30, lost it to `qwen3.8`, and **took it back on 2026-10-01** after the 16-metric roster sweep — via a few hours on `gemma4-moe-mtp` that morning) · `defaultThinkingLevel` **`medium`** · `enabledModels` lists **10** entries (nine router + openrouter; flm removed 2026-09-29) — note `--model <id>` and `--list-models` both **bypass** that gate, so neither is a check that the picker is right · `modelThinkingLevels` now pins **all nine** rather than letting two inherit the global default: tiel-coder `minimal` / qwen3.6 `minimal` / laguna-xs `low` / qwen3.8 `medium` / gemma4-moe-mtp `medium` / gemma4-dense-mtp `medium` / gpt-oss `medium` / muse-glimmer `high` / **mistral-small4 `high` (mandatory — every other value but `none` is an HTTP 500)** · `retry.provider.timeoutMs 3600000` · `httpIdleTimeoutMs 0` · `defaultTools` read/bash/edit/write/grep/find/ls. Valid pi levels: `off` · `minimal` · `low` · `medium` · `high` · `none`. ⚠️ **The default seat runs at `minimal` while the benchmark measured `tiel-coder` at `medium`** — the pin was already there and 18 of its 20 real selections used it, but the published accuracy came from more thinking than the default buys.
- **🎚️ pi has the finest thinking-level controls of the three harnesses, and the fewest model slots.** `modelThinkingLevels` is a *per-model* pin, which neither of the other two has in any usable form (§3.7). Against that, pi has exactly **one model slot** — `defaultModel`. There is no role system, no subagent model, no small/`smol` seat: its settings surface is `defaultModel`, `defaultProvider`, `defaultThinkingLevel`, `modelThinkingLevels`, `enabledModels`, `defaultTools`. Everything pi does runs on one model.
- ✅ **Thinking levels are validated, not assumed (2026-10-01).** `configs/check-thinking.py` holds the measured accept-set of every model's chat template and runs inside `configs/sync.sh --check`, so a pin that the template would reject fails the drift check instead of surfacing as empty output in a session.
- ✅ **Switching model is no longer switching unit.** Under the router a `Ctrl+P` hop just changes the `model` field. It is still not free — `--models-max 1` evicts the old model and the new one starts with a cold KV — so pick before the session, not during it.
- ⚠️ **`flm` is out of pi again (2026-09-29) — by request, and it is the right shape.** It was removed 2026-09-25 after both NPU models were handed pi's full tool catalogue and **neither emitted a single tool call**: `llama3.2:1b` narrated a web search it never ran and fabricated six citations, three spellings of "omarchy" and a subreddit; `gemma4-it:e4b` stated the correct plan then asked the operator which command to run. A model that cannot emit a tool call must not be reachable as a driver. **That finding did not survive re-testing on 2026-09-29** — `gemma4-it:e2b` emitted a well-formed tool call in a live pi session and `e4b` did so in direct probes, and a FastFlowLM *streaming* parser bug (§4) turns out to render reasoning as visible prose, which is what abdication looked like. The bounded-jobs convention stands on its own merits; the tool-call claim does not. The 2026-09-28 wiring pass put the flm tag back into both `models.json` and `enabledModels`, making the guarantee a convention rather than a gate. **On 2026-09-29 the whole provider block was deleted from `models.json` and its entry from `enabledModels`** (11 → 10), on the reasoning that the box's *driver* harness should not be able to reach a bounded-job model by accident — while the two secondary harnesses, whose small-model seat is exactly that bounded job, keep it. `pi --list-models` now returns **zero** flm entries. flm's proper jobs are OpenWebUI chat and RAG embeddings (§4) and the `small_model`/`smol` seat in opencode and omp (§3.6, §3.7).
- ⚠️ **`maxTokens` is the cap, not `--n-predict`.** Measured: a client asking for `max_tokens: 8000` is honoured against a server started with `--n-predict 4096`. Server-side `n-predict` is a *default*, not a ceiling — put the real bound in pi's `maxTokens`.
- **Endurance for slow (dense) models — the corrected story.** Long dense sessions *were* dying with `Stream ended without finish_reason`, and this doc once blamed pi's stream-idle timeout. That was **wrong**: the real cause is a **GPU driver crash** — RADV Vulkan `ErrorDeviceLost`, from the amdgpu compute-queue watchdog (§2.5) — reproducible with raw `curl` below any harness. Raising `httpIdleTimeoutMs` does **not** prevent it. The fix lives *below* the engine, in the **kernel cmdline** (`amdgpu.lockup_timeout`), with a `ubatch 512` pin as partial mitigation — **that pin was removed on 2026-09-29 (`74695e8`); the roster runs `2048` today and the raised watchdog stands alone.** It was briefly recorded as fixed by upstream PR #24872; that is **falsified** — it still reproduces on b11103 (§2.5).
- ⚖️ **Speculative decoding is a lever — on dense models with a standalone head.** This section once claimed it was "the only tg-increase lever"; that was withdrawn on 2026-09-25 as "all three variants lose." **Both statements were too absolute.** Measured 2026-09-27 on real prose: `gemma4-dense-mtp` **1.67×, flat with depth**, `gemma4-moe-mtp` 1.44× shallow → 1.07× by 37k. Two MTP sections now ship in the roster. qwen3 draft/n-gram still lose, and gpt-oss's EAGLE3 loses badly (§7).
- **Long-session hygiene:** run pi under **tmux** (a stray terminal `EIO` will otherwise kill the TUI) and **`/compact`** periodically.

### 3.2 open-webui — removed 2026-11-18

The Docker container, image, volume and the Tailscale serve entry on `:8443` were removed. Its data (chats, settings, RAG config) is archived as `~/open-webui-backup-2026-11-18.tar.gz`, outside the repo. Chat and image work now go through pi, pi-web, opencode and the `sd-*` CLIs. Earlier entries below that mention OpenWebUI are historical.

### 3.3 The harness head-to-head — and a single-run cautionary tale

🪦 **`qwen-code` was dropped as an alternative on 2026-09-28** — the alternative seat belongs to **`opencode`** (§3.6). This section is kept because the *pi* half of it is the box's sharpest lesson in single-run noise, and because it is the measurement that set pi's thinking default.

`qwen-code` (the Qwen team's open, Apache-licensed agentic CLI — a Gemini-CLI fork) ran fully local against the llama servers (`qwen --model <m> --auth-type openai -y`). It was benchmarked head-to-head against pi on the identical LAN-discovery task ("hardware/software/OS **+ current vs ideal usage/purpose**"), across the three most-used models, headless and solo. pi ran at its then-default (`thinking=high`, since removed); qwen-code at `-y`.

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

**Verdict — pi keeps the default seat.** pi **matched or beat** qwen-code on both Qwen models (2× faster on qwen3.8; faster/leaner on qwen3.6 at medium), and the one result that suggested otherwise was single-run noise. gemma4:26b was too shallow in *either* harness (a model limit) — and qwen-code showed **no edge on the non-Qwen model**, consistent with a Qwen-tuned harness helping most on Qwen weights. Its batched "one probe script piped to every host via `ssh 'bash -s'`" strategy was clean and it never flaked — but *never flaked* is not a seat. It was never adopted, never configured against the current nine-model roster, and was **dropped as the alternative on 2026-09-28**. That seat is now **`opencode`**: slower and more ceremonious than pi, and more robust for it (§3.6).

**Tuning that fell out:** pi's sweet spot is **`thinking=medium`** — medium (9 calls / 2m47s) and low (5 / 2m01s) do the task in a fraction of high's 33 / 7m15s, at ~1 host of depth. This *is* pi's built-in default.

*(⚠️ Methodology honesty: this section is the doc's own cautionary tale. A single run flagged pi as broken and briefly led to the wrong conclusion; only re-running it three times revealed the truth. **N=1 cells can lie** — the qwen-code cells are single runs too.)*

### 3.4 OpenClaw (SkaBot) — ops lessons (HISTORICAL — POC, retired 2026-08-31)

🪦 *The box's former *proactive* layer: a self-hosted [OpenClaw](https://openclaw.ai/) gateway running **SkaBot**, live on **WhatsApp**, driven by the local roster over ollama's native `:11434` API (native, **not** `/v1` — the OpenAI shim broke tool calling). OpenClaw was **retired 2026-08-31** (POC concluded → `pi`/`pi-web`; lessons → `OpsBit`). The lessons below remain instructive for running a cloud-shaped agent framework on local models; the full arc: [JOURNAL.md](JOURNAL.md), the distilled playbook: OPENCLAW_SDLC.md.*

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
- **Wiring (historical, OpenWebUI removed 2026-11-18):** OpenWebUI's built-in OpenAI STT route pointed at the server (repathed to `/v1/audio/transcriptions` on 2026-09-02). *(Historical: the POC wired it through OpenClaw `tools.media.models` as a `type:"cli"` entry pointing at `whisper-hot` — deliberately *not* an OpenAI-`baseUrl` HTTP provider, which silently fails, OpenClaw bug #9494; verified with `openclaw infer audio transcribe --file x.ogg --json` → `"transport":"local"`.)*
- **Desktop dictation (voxtype) → same server, on the iGPU (2026-09-12):** the push-to-talk dictation daemon (`voxtype.service`) shares this whisper-server. voxtype's *bundled* whisper (whisper-rs FFI) is compiled **CPU-only** (its log shows `devices = 1`, `CPU total size`), so rather than rebuild it (`voxtype setup gpu`, untested), it was moved off the CPU by setting `[whisper] mode = "remote"` + `remote_endpoint = "http://127.0.0.1:8080"` — it now POSTs audio to the resident Vulkan server (voxtype appends `/v1/audio/transcriptions`) and **reuses the already-loaded model**, so there's no per-dictation cold model load (which the alternative `whisper-mode = cli` would incur). Verified end-to-end: voxtype logs *"Using remote whisper transcription mode … completed in 0.24 s"* and the server journal shows the `processing … task = transcribe` request. Trade-off: dictation now **depends on `whisper-server` being up** (remote mode has no CPU fallback) — both are enabled `--user` services so they co-start on boot.

---

### 3.6 opencode — a secondary harness (canonical)

> 🔁 **Status: live, as a *slower, more robust* secondary harness (2026-09-28).** *(It shares that tier with `omp` since 2026-09-29 — §3.7, same roster, same sampling, same NPU small-model seat.)* `opencode` held a second-harness seat for two days (2026-09-23 → 09-25), was mothballed in favour of pi alone, and was **brought back on 2026-09-28** — its provider block resynced to the full nine-model roster — when `qwen-code` was dropped as the alternative (§3.3). It is mise-managed at **1.18.32**, `configs/opencode/opencode.json` is tracked, and the NPU `small_model` wiring is live. **pi remains the daily driver:** opencode is heavier per turn — larger system prompt, more ceremony, a duplicated skill scan — and that weight is exactly what makes it the sturdier fallback. The two KV-cache findings below are the most portable results on this page.

```json
{ "model": "llama-router/tiel-coder", "small_model": "flm/gemma4-it:e2b" }
```

*(Updated 2026-10-01: the main model follows pi's default seat, which moved `qwen3.8` → `gemma4-moe-mtp` → **`tiel-coder`** over the course of the day. The provider block carries **all nine** router models, names matching pi's. `small_model` stays on the NPU — see below, it is the one choice here that is load-bearing.)*

**Model slots, and the one that is sitting empty.** opencode has `model`, `small_model`, and built-in **`build`** and **`plan`** agents — 25 and 6 of this box's sessions respectively. There is **no `agent` block in the config**, so both agents run on the main model; **`agent.build.model` is an available, unused editing seat**, which matters more now that the default has no editing track record (see the current-state box). opencode also **sends no `reasoningEffort` at all unless a variant is selected**, which is why it was the one harness never hit by the chat-template accept-set problem (§3.1) — omitting the field is always valid.

**Why it was put away — and what brought it back.** The 2026-09-25 mothballing was never a defect verdict: the box has one agentic driver's worth of work, pi was always the intended one, and two harnesses meant two config surfaces, two skill mechanisms and two sets of cache behaviour to reason about. What changed on 2026-09-28 is that the *alternative* seat needed an occupant once `qwen-code` was dropped, and opencode is the only candidate here that is local-first, open, already configured against the live roster, and measurably hard to knock over. The costs below are now **accepted**, not disqualifying — they are the price of the robustness, and they are why it is the fallback rather than the driver.

- **`small_model` is used for exactly one thing — `agent=title`.** Verified in opencode's own binary and in its session DB. **Compaction does *not* use it** (it runs `small=false` against the main model), so this is not a quality risk anywhere that matters.
- **🎯 Why the NPU gets the job.** Generating a session title on the 22 GB main model is wasteful, and it *breaks the prefix cache* — a title request carries a different system prompt, so it is a 100% cache miss on the `--parallel 1` slot the real session is using. Pushing titles to separate silicon removes both problems.
- **🧲 Point `small_model` at the model FLM already has resident.** flm **does not free a model when it swaps**: measured 3.77 GiB serving `gemma4-it:e4b` alone, **7.00 GiB** after `gemma4 → llama3.2:1b → gemma4`, all `RssAnon` and not reclaimable — only a service restart brings it back. With `small_model` on a *non*-resident tag, every session title forces a swap and flm parks at ~7 GiB permanently. Pointed at the resident tag, it sits at **3.93 GiB**.
- **📝 Title quality, measured against opencode's real title prompt (6 cases, 2026-09-25):** `gemma4-it:e4b` **6/6 clean**, keeping technical terms and port numbers and honouring the conversational-input rule. `llama3.2:1b` **3/6 broken** — it answered `"hey"` with an example copied verbatim from the prompt, leaked the whole `<examples>` block into one title, and ran another to the token cap regurgitating the example list. That is the source of the `<crITICAL>` / `<task>` titles seen earlier: not noise, the model echoing the prompt's own markup. `llama3.2:1b` was uninstalled the same day. **Re-run 2026-09-29** for the model swap: `gemma4-it:e2b` also scores **6/6**, stable across three runs, so the seat moved to the smaller model — the full four-way table is in §4.
- **🧱 Bound the output.** `limit: {context: 65536, output: 512}` — matching FLM's `--ctx-len`, with 512 as pure insurance (gemma4's longest title was 17 tokens).
- ⚠️ **KV cache reuse is prefix-only.** Both an agent switch (different system prompt + tool catalogue) and a model swap are 100% cache misses. Agent switching is structural; the `small_model` miss was fixable, and is fixed.
- ⚠️ **One failure mode is the harness's, not the model's:** a tool call that returned **31 MB / 1.5M lines** blew out the context and the model confabulated its way onward. The loop was *downstream* of the oversized tool output, not a reasoning defect — bound tool output before blaming the model.

#### 🧊 Two harness-side KV-cache killers (measured 2026-09-25)

Both were found the same way: a **logging reverse proxy** between the harness and `:8100` that captured every `/v1/chat/completions` body, then a byte-diff of consecutive requests. Token counters alone cannot find either — they report totals, not *where* a prefix diverged. Neither is caused by the model; both were reproduced with `tiel-coder` and neither is specific to it.

**(a) Plan mode migrates a `<system-reminder>` between messages.** The harness attaches a ~1,570-character Plan Mode reminder as a **second content part on the *current* user message**. On the next turn it strips it from that message and attaches it to the new one. A message in the *middle* of the conversation therefore changes, and everything after it re-prefills:

```
### DIVERGENCE at messages[5]  role=user
  content:  A=1651 chars   B=83 chars
    A: [{"text":"\"Run `seq 1 1200 …\""}, {"text":"<system-reminder>\n# Plan Mode…"}]
    B: "\"Run `seq 1 1200 | paste -sd,` and tell me only how many numbers were printed.\""
```

Controlled A/B — same server process, same three turns, only the agent changed:

| agent | turn 2 start | turn 3 start |
|---|---|---|
| **plan** | lost 445 tok | **lost 5,376 tok** |
| **build** | lost 1 tok (11,247 / 11,248) | lost 1 tok (11,392 / 11,393) |

Build mode holds **100.0%** at every turn boundary; plan mode loses **45–50%** of the cache at each one. In a real session this cost **39,586 re-prefilled tokens ≈ 60 s of 488 s of model time (~12%)**.

**(b) A duplicated skill tree whose chosen path flips per process.** `~/.claude/skills/{caveman,diagnose-crash,omarchy,ponytail,tmux}` are **symlinks into `~/.agents/skills/`**. opencode scans both roots, finds each skill twice, and writes one resolved `<location>` per skill into the system prompt — picking a winner nondeterministically per process:

```
005.json  syslen=21209  .claude=10  .agents=7   sha=0dc1f1ce…
007.json  syslen=21209  .claude= 9  .agents=8   sha=<different>
```

`.claude` and `.agents` are **both exactly 7 characters**, so the system prompt's **length never changes** while its bytes do — invisible to any length or token-count check. The result is `cache_read = 0`: the entire conversation re-prefills. Observed cost in one session: two full wipes of **62,426 and 108,698 tokens** (~4.7 minutes at measured prefill rates).

> ↪ **Can opencode be pointed at one root instead? Tested 2026-09-25 — partly.** `skills.paths` in `opencode.json` is **additive only**. Two undocumented-in-schema env vars do gate the scans: `OPENCODE_DISABLE_EXTERNAL_SKILLS=1` drops both roots (18 skills → 1, prompt 21,209 → 9,744 chars) and `OPENCODE_DISABLE_CLAUDE_CODE_SKILLS=1` drops only `~/.claude/` (18 → 9, prompt → 13,860). **Neither is a fix**, because the duplication is by skill *name*, not by root: with the `.claude` scan off and its `synced/` tree re-added via `skills.paths`, `ponytail` still exists in two scanned locations and still flipped across three runs. Deduplicating would mean breaking either pi's global skills root or Claude Code's synced tree, so it stays as a recorded cost. *(pi is unaffected — it reads `~/.agents/skills` alone.)*

**The portable lessons:** ⚠️ *anything* injected into a prompt must be **append-only and position-stable**, or it is not a prompt addition, it is a cache invalidation; ⚠️ a prefix cache can be destroyed by a change that alters **zero** bytes of length; and ⚠️ when a local model looks slow, capture the wire before blaming the model — the assumption this investigation started from ("the assistant turn is replayed differently") was **wrong**, and the request bodies said so in one diff.

### 3.7 omp (oh-my-pi) — the second secondary harness (canonical)

> 🔁 **Status: live since 2026-09-29, at `omp/18.4.3`.** `omp` was **uninstalled without traces on 2026-09-25** (363 MB, sessions archived) during the same consolidation that mothballed opencode. It came back on 2026-09-29 by request, with a broken provider config, and was rebuilt to **mirror opencode exactly** — same nine router models, same sampling parameters, same `openrouter/free`, same NPU model in the small-model seat. It sits in the **same tier as opencode**: slower and more ceremonious than pi, which is the point of a fallback. ⚠️ **It stopped being an exact mirror on 2026-10-01**, when its `vision` and `dictation` roles were wired to hardware already running here and `mistral-small4` was set `reasoning: false` so omp could reach it at all — opencode has no equivalent of either. Configs tracked at `configs/omp/`.

```yaml
modelRoles:
  default:   llama-router/tiel-coder:minimal   # same seat as pi and opencode
  smol:      flm/gemma4-it:e2b                 # the NPU, same as opencode's small_model
  slow:      llama-router/qwen3.8
  task:      llama-router/qwen3.8
  plan:      llama-router/qwen3.8
  vision:    llama-router/tiel-coder           # fallback only — evicts the resident model
  dictation: whisper/large-v3-turbo            # whisper-server :8080, own process
```

> ⚠️ **The one gotcha that will cost you an hour: `omp` reads `models.yml`, not `models.json`.**
> The JSON is an *authoring* format — omp normalises it into `~/.omp/agent/models.yml` on
> first read and reads the YAML from then on. Edit only the JSON and **nothing happens**,
> silently, with no warning and no error. Diagnosed on 2026-09-29 by tracing which files the
> process actually opened. Both files are tracked in `configs/` so the pair cannot drift apart.

**What it carries** (mirroring §3.6, so the two fallbacks behave the same):

| | |
|---|---|
| `default` | `llama-router/tiel-coder:minimal` — the box's agentic seat since 2026-10-01. The `:level` suffix **is** honoured here (and nowhere else — see below) |
| `smol` | `flm/gemma4-it:e2b` — NPU, session titles (same reasoning as opencode's `small_model`: titles carry a different system prompt, so running them on the main model is a **100% prefix-cache miss on the `--parallel 1` slot the real session is using**) |
| `slow` / `task` / `plan` | `llama-router/qwen3.8` — the deep/slow seat, unchanged |
| `vision` | `@default` (flint) — **a fallback, not a route.** omp consults it only when the active model cannot take images, and five of the sixteen are text-only (`laguna-xs`, `gpt-oss`, `lfm2.5`, `north-mini-code`, `nemotron-lightning`). When it does fire, the call **evicts whatever is resident** (`--models-max 1` makes every cross-model call an eviction). `flm/gemma4-it:e2b` on the NPU would never evict — at 2B against 35B |
| `dictation` | `whisper/large-v3-turbo` via a new **`whisper` provider** at `http://127.0.0.1:8080/v1`. The `whisper-server` was already up (3.2 days) with `--inference-path /v1/audio/transcriptions`, exactly the endpoint omp's `speechToTextModel` calls. Separate process, separate port — touches neither `--models-max 1` nor `parallel 1` |
| `designer` / `speech` | **deliberately unset.** omp *removed* `designer` ("`modelRoles.designer` and `@designer` are no longer built in"); `speech` exists and calls `/v1/audio/speech`, but nothing on this machine serves TTS |
| `enabledModels` | 15 — sixteen router models + `flm/gemma4-it:e2b` + `openrouter/openrouter/free` |
| image input | `input: [text, image]` on the flm entry — the NPU model is multimodal (§4). Eight of the sixteen router models carry it too; the five text-only models above do not |
| embeddings | `mnemopi.embeddingApiUrl` → `http://127.0.0.1:52625/v1`, model `embed-gemma:300m` — wired, and `memory.backend` is now **`mnemopi`**, so it is live |

#### ⚠️ omp's thinking-level semantics — measured 2026-10-01, and they are narrower than they look

omp is a **pi fork that dropped both of pi's per-model levers.** Binary string counts: `modelThinkingLevels` **pi 17 / omp 0** · `thinkingLevelMap` **pi 79 / omp 0** · `modelRoles` **pi 0 / omp 46**. The fork traded per-model levels for roles.

| where you write `model:level` | does omp honour it? |
|---|---|
| `modelRoles` | **yes** — verified |
| `enabledModels` | **no** — silently ignored. Pinning `mistral-small4:high` there still sent `medium`: **12 template rejections, 0 successes** |

Everything not named in `modelRoles` therefore gets `defaultThinkingLevel`, whatever the `enabledModels` line says. That leaves **no way for omp to reach `mistral-small4` at a valid level**, since its template accepts only `none` and `high` (§3.1). The resolution is to send no level at all: **`reasoning: false` on that model in `models.yml`**, which makes omp omit `reasoning_effort` — a value that is never rejected. omp now answers from it (exit 0, zero rejections). ⚠️ **The cost is stated, not hidden:** omp gets the *non-reasoning* Mistral, and `configs/check-thinking.py` reports it as a **WARN** rather than passing it silently.

#### 🔀 …and one role omp has that the others do not

**`--prewalk` / `prewalk.enabled` / `--prewalk-into`** — *"Switch from the active model to a fast/cheap model at the first edit/write after the plan's todo list exists (default off)."* That is an **edit-triggered model switch**, which on a `--models-max 1` router means an eviction mid-task. It is **off and unconfigured here**, and recorded because it is the only model-switching mechanism on the box that fires without an operator asking for it. omp's CLI also exposes `--model`, `--smol`, `--slow`, `--plan`; `default` and `smol` are the two roles confirmed resolved in the binary, with `vision`, `dictation` and `speech` named in its own strings.

**Two field notes from the first day of use, both worth more than they look:**

- 📝 **A session titled "Review Diataxis Commit Diff" was not a mis-title.** The complaint was that `/ponytail-review` reviewed a commit instead of the repository. It did — and the title was accurate. The **skill** is the thing that is narrow: `ponytail-review`'s first instruction is literally *"Review diffs for unnecessary complexity."* The repo-wide skill is a different one, `ponytail-audit`. Compounding it, the working tree was clean, so with no diff to review the model reached for `HEAD`. ⚠️ **The lesson is about attribution:** the obvious suspect (the model mis-reading a prompt) was innocent — it read its instructions correctly and followed them. Read the skill before blaming the model. **Confirmed by the control run the same afternoon:** the user invoked `/ponytail-audit` instead, and omp on `tiel-coder` at `thinking=high` audited the whole tree, accepted a correction about a vendored skill, dropped the five findings that depended on it and returned a clean verdict — titled **"Perform ponytail audit now"** by the NPU in **10 seconds**. Same harness, same model, same operator; only the skill changed.
- ⏱️ **A title that took four minutes was an outage, not a slow model.** One session's title took `16:51:20 → 16:55:20` through two flm attempts and two fallbacks to `tiel-coder`. The NPU was down for the fleet sweep at the time (`flm.service` did not come back until `16:58:49`). ⚠️ **The fallback chain works but is expensive and silent** — it retried flm, fell back, got `no title returned`, retried flm again, fell back again. Titles on a live NPU take **1–2 s**. If small-model duty looks slow, check the endpoint before the model.

---

---

## 4. ⚡ The NPU — FastFlowLM (canonical)

The Ryzen AI Max+ 395 carries an **XDNA NPU** (`/dev/accel/accel0`, `RyzenAI-npu5`) — a separate low-power accelerator running **in parallel** with the iGPU, driven by **[FastFlowLM (FLM)](https://github.com/FastFlowLM/FastFlowLM)**, a C++ engine exposing dual APIs (OpenAI `/v1` + Ollama `/api`) on `:52625` as a systemd user service. Observe it with `xrt-smi examine` — amdgpu tooling can't see the NPU. It allocates from **ordinary RAM, not GTT** (measured ~0 GTT contribution) and locks the NPU exclusively.

**Role — a low-power sidekick with *bounded* jobs, never an agent.** It serves **`gemma4-it:e2b`** (2B) alongside the GPU models without competing for GPU memory (**3.67 GiB** of system RAM with embeddings co-resident). It replaced `gemma4-it:e4b` on **2026-09-29** — same 6/6 title score, **1.79× the throughput**, 0.78 GiB less RAM — and then **defended the seat against 19 challengers** the same day (*The fleet sweep*, below).

**Its live jobs**, all bounded, all text-in/text-out or embed-in/vector-out:

| consumer | job | why the NPU |
|---|---|---|
| `opencode` | `small_model` → session titles (§3.6) | a title on the main model is a **100% prefix-cache miss** on the `--parallel 1` slot |
| `omp` | `smol` → session titles (§3.7) | same reasoning, same model |
| `omp` | **embeddings** (`embed-gemma:300m`, `mnemopi.embeddingApiUrl`) | co-resides with the chat model for free — no swap, no eviction |

⚠️ **`pi` is deliberately *not* on that list** — its flm provider was deleted on 2026-09-29 (§3.1). The driver harness should not be able to reach a bounded-job model by accident; the two fallbacks, whose small-model seat *is* that bounded job, keep it.

> 🚫 **Not an agent — demonstrated twice, 2026-09-25.** Handed pi's full tool catalogue on a real task, **neither NPU model emitted a single tool call**, failing in mirror-image ways. `llama3.2:1b` *confabulated*: it narrated running `fastfetch -machine -news` and `fastfetch http://www.google.com/papers/ ...` (an invented CLI), then fabricated six citations to TechCrunch, The Verge, Wirecutter and a non-existent subreddit, concluding the machine was a smart speaker — and contradicted itself inside one answer. `gemma4-it:e4b` *abdicated*: it correctly stated it needed `fastfetch` first, then asked **"Which command should I run first?"** — the question it had just answered — with `bash` available and 38 output tokens spent. An earlier data point said the same thing more quietly: a gemma-e4b pi run made **1** tool call where a 26B GPU model made **88**. (NPU *embeddings* were also tried and failed — 4-bit quant collapses vector geometry — so the NPU stays generation-only.)

> ⚠️ **The channel-marker leak — FastFlowLM's streaming path, 2026-09-29.** Gemma4's reasoning channel uses an **asymmetric delimiter pair** — `<|channel>thought\n` to open, `\n<channel|>` to close — and neither is a real token in the tokenizer (grep `chat_template.jinja`: they are plain text the template emits, and `strip_thinking()` splits on them). **FLM parses them correctly with `stream:false` and unreliably with `stream:true`.** Non-streaming, across four configurations (plain, `reasoning_effort`, `chat_template_kwargs.enable_thinking`, both): `reasoning_content` populated, `content` clean, tool call well-formed. Streaming, same prompts: the assistant text comes back as `thought\n<a second reasoning trace>…<channel|>`, and on the hop after a tool result `reasoning_content` is **empty** with the whole trace in `content`, `<channel|>` sitting between it and the real answer. **The streaming splitter handles at most the first thought channel per completion** — so it only bites when a model reasons, calls a tool, then reasons again. `e4b` is affected too, and worse (`reasoning_content` empty on *both* hops), so this is not a property of the `e2b` swap. **Titles and plain chat are unaffected**: the full 6-case gate re-run over the streaming path leaked **0/6**. pi exposes no stream toggle, so the real fix is upstream.
>
> ♻️ **And it puts an asterisk on the "not an agent" finding above.** In a live pi session on 2026-09-29, `gemma4-it:e2b` — handed the full tool catalogue, 8,360-token system prompt — **emitted a well-formed `read` tool call**, consumed the result and reported all nine `~/.ssh/config` hosts correctly, even flagging `szbcs.is-a.dev` as probably-not-LAN. `e4b` emitted tool calls in the direct probes too. So *"neither NPU model emitted a single tool call"* does not reproduce under 2026-09-29 conditions, and some of what read as **abdication** in the 2026-09-25 runs may have been this leak — reasoning rendered as visible prose instead of a thinking block, which looks exactly like a model narrating a plan instead of acting. **The bounded-jobs rule still stands** (one session is one sample, and nothing here tests multi-step agentic reliability), but the hard claim underneath it does not.

**Three measured costs worth knowing:**
- **🧲 It never frees a swapped-out model.** 3.77 GiB serving gemma4 alone → **7.00 GiB** after one round-trip swap to another model and back, all `RssAnon`, not reclaimable; only `systemctl --user restart flm.service` recovers it. Keep every consumer pointed at the tag in the unit's `ExecStart`.
- **📏 Its tokenizer is expensive on agent prose.** Identical 14,193-character system prompt: `llama3.2:1b` **4,948** tokens, `gemma4-it:e4b` **7,882** — 59% more for the same bytes. Against `--ctx-len 65536` that is a materially smaller usable window and a proportionally longer prefill.
- **♻️ It *does* reuse the prefix — correction, 2026-09-29.** This section used to say *"every FLM turn is a cold prefill — `cacheRead: 0` on every request, because it hot-swaps per request."* **Both halves were wrong.** Measured directly against `:52625`: a first request reported `prompt_tokens` **2722**; a second request carrying a **strictly longer** prompt (same prefix plus two more turns) reported **18**; a third with a *changed* system prompt of the same length reported the full **2719**. That is ordinary prefix caching — FLM simply reports only the **uncached delta** as `prompt_tokens` and leaves `prompt_tokens_details` `null`, so nothing ever populates pi's `cacheRead`. The "hot-swaps per request" mechanism never applied with one model resident. ⚠️ **Consequence for cost accounting:** pi's per-turn `input` for an flm session reads like `8360 → 54 → 606`, which is the delta, not the context — cumulative input is badly under-counted, and a low number is not evidence that history was dropped.

**Which model serves — the 2026-09-29 bake-off.** The brief was *"the fastest of the available ones."* Speed alone is the wrong criterion here, and this repo already had the counter-example: `llama3.2:1b` is smaller **and** faster than `gemma4-it:e4b` and scored **3/6 broken** on opencode's real title prompt. So all four candidates were measured on both axes — throughput in an isolated `flm serve` (fresh process, NPU held exclusively, `flm.service` stopped and restored), then the same 6-case title gate:

| model | tok/s | RSS | title gate | verdict |
|---|---:|---:|---|---|
| `qwen3:0.6b` | **59.44** | 0.44 GiB | **4/6** — quote-wraps titles, echoes `"hey"` verbatim | ❌ |
| `qwen3.5:0.8b` | **41.75** | 0.65 GiB | **3/6** — *answers* the greeting (`"hey"` → *"How is your day going?"*) | ❌ |
| **`gemma4-it:e2b`** | **19.53** | **3.18 GiB** | **6/6**, three runs out of three | ✅ **serving** |
| `gemma4-it:e4b` | 10.94 | 3.96 GiB | 6/6 | fallback, installed |

⚠️ **The automated checker over-scored `qwen3.5:0.8b` at 5/6.** It tested single-line, length, markup leakage and keyword retention — every structural rule — and passed *"Greetings! How can I help you today?"* as a title. That output violates the prompt's `NEVER respond to questions, just generate a title`, which no structural check catches. Read as a title it is 3/6, and the lesson generalises: a title gate has to be read, not just parsed. `qwen3:0.6b`'s failures were structural and the checker did catch those.

So the answer is **the fastest one that passes**, not the fastest: `gemma4-it:e2b` at **1.79× e4b's throughput** and 0.78 GiB less RAM, for identical output quality. The two qwen candidates were uninstalled after the run.

#### 🏁 The fleet sweep — 20 models for one seat (2026-09-29)

The bake-off above compared four models on two axes. The sweep that followed the same day
compared **20 under one harness** — 17 full-protocol candidates plus 3 "flash" builds on a
restricted protocol — after upgrading FastFlowLM **1.0.4 → 1.0.6**. Each model was scored
out of 30 across ten gates (instruction-following, extraction, code, tool-calling, refusal
handling) with engine counters captured alongside. Full data, harness and bias audit:
[`bench/2026-09-29-flm-fleet/`](bench/2026-09-29-flm-fleet/README.md).

| model | footprint | decode | prefill @6k | TTFT | score |
|---|---:|---:|---:|---:|---:|
| `qwen3.6-moe:35b-a3b` | 22.1 GB | 17.12 t/s | 230 | 3.35 s | **30/30** |
| `gemma4-it:e4b` | 9.1 GB | 13.77 | 609 | 1.17 s | **30/30** |
| **`gemma4-it:e2b`** ✅ | **6.0 GB** | **25.35** | **966** | **0.82 s** | 29/30 |
| `gemma4-it:12b` | 9.4 GB | 6.83 | 328 | 1.53 s | 28/30 |
| `qwen3.5:4b` | 5.0 GB | 15.56 | 623 | 0.79 s | 27/30 |
| `qwen3vl-it:4b` | 3.9 GB | 20.47 | 580 | 0.94 s | 26/30 |
| `llama3.2:1b` | 1.3 GB | 67.14 | 1948 | 0.38 s | 18/30 |
| `nanbeige4.1:3b` | 3.1 GB | 19.00 | 658 | 1.16 s | 6/30 |

*(Eight of twenty shown — the full seventeen-row matrix is in the bench directory.)*

**`gemma4-it:e2b` keeps the seat.** It is *not* the highest scorer. Two models beat it —
by **one point**, which cannot be defended at n=1 — and buying that point costs **1.8× the
decode latency and 3 GB** (`e4b`) or **1.5× the latency and 16 GB** (`qwen3.6-moe`). For a
seat whose entire job is short, fast, bounded turns, that is the wrong trade.

Four results worth more than the verdict:

- **🐘 The bigger gemma is dominated on every axis.** `gemma4-it:12b` is the slowest, the
  largest **and** the lowest-scoring of the three gemma4 sizes. It also failed the tool
  round-trip — handed a tool result of `32`, it answered *"This machine has 8 CPU cores"* —
  where `e2b`, `e4b` and `qwen3.6-moe` each passed 5/5 on repeat.
- **🧠 Reasoning-tuned models are the wrong *shape* for this seat**, not merely worse at it.
  All of them finished in the bottom five, sorted by output cost: `nanbeige4.1:3b` burned
  **24,108 output tokens over 21 minutes to score 6/30**; `deepseek-r1-0528:8b` spent 26
  minutes and 15,126 tokens for 13/30. `e2b` scored 29/30 on **2,393 tokens in 2.7 minutes**.
  ⚠️ Honest caveat, recorded in the run's README: the 600–1800 token caps contributed, so the
  defensible claim is about fitness for *this* seat, not about model quality.
- **⚡ A 30/30 model can still be unusable.** `qwen3.6-moe:35b-a3b` tied for top score and
  took **7.7 seconds to answer "hey"** — its short-prompt prefill is 19.0 t/s at 147 tokens,
  climbing to 82.4 by 871. A seat that exists to title sessions cannot pay 7.7 s of TTFT.
- **📉 The "flash" builds optimise prefill only, and only at very short prompts.** Same
  weights, faster ingest kernel. Advertised figures reproduce **exactly** — and are prefill:

  | prompt tokens | `gemma4-it:e2b` | `gemma4e-flash:e2b` | advantage |
  |---:|---:|---:|---|
  | 146 | 174.7 | 421.3 | **2.4×** |
  | 524 | 450.5 | 594.6 | 1.32× |
  | 882 | 656.9 | 674.8 | **1.03× — gone** |

  Decode is unchanged (25.35 vs 25.12), the gain has evaporated by ~900 tokens (where a real
  title prompt sits), and flash drops the `tool-calling` label, is single-turn only and caps
  at 1k context. All three flash builds scored **0/4 on tools**.

> ⚖️ **The sweep audits itself — read the bias section before citing it.** The harness was
> smoke-tested **against the incumbent, twice, before any challenger ran**, and difficulty
> was tuned until the incumbent sat at 29/30. That is exactly how you crown an incumbent.
> The run's README carries an **eight-point bias audit** naming six de-bias runs that were
> *not* done, and the honest reading of the result is narrow: *"the cheapest thing that is
> good enough"* survived the audit; *"the best"* did not. ([BENCHMARKING.md](BENCHMARKING.md)
> lesson 22.) ⚠️ One harness defect is also recorded rather than silently patched:
> `gate_pyfunc` lets a `TimeoutExpired` escape the per-task loop and zero the whole gate,
> which cost `qwen3.5:0.8b` up to 2 points. It was **not** fixed mid-sweep — changing the
> scorer between models would have made the 20 runs non-comparable.

#### 🧮 Embeddings ride along for free (2026-09-29)

`flm serve <chat> --embed 1` loads **`embed-gemma:300m`** alongside the seat model. This is
the one FLM co-residency that does **not** trigger the never-frees-a-swapped-model problem —
measured across an interleaved chat → embed → batch-8 → chat sequence:

| | chat decode | chat latency | RssAnon |
|---|---:|---:|---:|
| before embeddings | 25.62 t/s | 1.443 s | 3.64 GiB |
| after single embed | 25.68 | 1.450 | 3.67 |
| after batch of 8 | 25.62 | 1.462 | 3.67 |

**No swap, no eviction, +0.03 GiB.** A single embedding takes **0.177 s** at **768 dims**;
a batch of 8 averages 0.174 s/item, which means FLM processes them **sequentially** — batching
saves the round-trips, not the compute. Wired into omp's `mnemopi.embeddingApiUrl` (and, until its removal, OpenWebUI's RAG engine). ⚠️ **OpenWebUI's config had to
be edited with the container stopped** — it holds config in memory and writes it back on exit,
so a live `webui.db` edit is silently reverted. The 384 → 768 dimension change cost nothing here
only because `knowledge`, `knowledge_file` and `document` were all **0 rows**; on a populated
instance that is a full re-index.

> 🪦 **This overturns the 2026-08-30 "NPU embeddings failed" result** (4-bit quant collapsing
> vector geometry). That was a different model on a different engine. `embed-gemma:300m` on FLM
> 1.0.6 returns well-formed 768-dim vectors at 0.177 s.

#### 👁️ Vision works. 🎙️ ASR breaks the seat — do not wire it.

`gemma4-it:e2b` **is multimodal**, and it is wired where that is useful: `attachment: true` +
`modalities.input: [text, image]` in opencode, `input: [text, image]` in omp. Verified end to
end — a 448 px image through `image_url` as a data-URI returns a correct answer, and payload
size is **not** a constraint (448 px through 2000 px / 6.3 MB base64 all work, identical
`prompt_n=276`).

⚠️ **`--asr 1` is a trap, and it cost a wrong conclusion before it was caught.** FLM will start
with `--asr 1`, `/v1/models` returns **200**, and `/v1/audio/transcriptions` genuinely works
(`whisper-v3:turbo`, transcribed correctly). But **every chat and vision request then returns
`{"error":"Failed to load gemma4-it:e2b model!"}`** — the flag does not add a capability, it
replaces the seat. The first pass through this reported vision as *broken by payload size*,
because the readiness check polled `/v1/models` and got a 200 from a server that could no
longer serve its own model. ⚠️ **A liveness probe that does not exercise the actual path is not
a liveness probe.** The unit deliberately carries `--embed 1` and **not** `--asr 1`; STT already
has a working home on whisper-server `:8080` (§3.5).


**Configuration** — `configs/systemd-user/flm.service`:
```
ExecStart=/usr/bin/flm serve gemma4-it:e2b --ctx-len 65536 --pmode turbo --prefill-chunk-len 32768 --embed 1
```
- ⚠️ **Installed models: 22 tags, 93 GB on disk** — and that is the fleet sweep's residue, not a design. The count was trimmed to **two** on 2026-09-25 (seven → `e4b` alone, 8,850 MiB reclaimed) and held at two through the 09-29 bake-off; then the 20-model sweep pulled every candidate. Only three tags are referenced by anything: `gemma4-it:e2b` (served), `embed-gemma:300m` (co-resident), `gemma4-it:e4b` (unserved fallback), plus `whisper-v3:turbo` which the ASR probe pulled. **The other 18 are dead weight** — a trim back to four would return ~84 GB. Left in place deliberately for now: re-running the sweep costs more download time than the disk is worth at 693 GB free.
- ⚠️ **`flm list` is the trap.** It answers *"what could I run?"* (the whole catalog), not *"what do I have?"* — use `flm list --filter installed`. Same for `/v1/models`, which advertises all 36 catalog entries; **requesting an uninstalled tag silently re-downloads it.** The real gate is each client's own allow-list — and they are in three different places: pi's `enabledModels` (`settings.json`), opencode's `provider.flm.models` map, and **OpenWebUI's per-model `is_active` flag in the `model` table of `webui.db`**. ⚠️ That last one is not `ui.default_models`: setting the default alone leaves the new model **invisible in the picker**, because OpenWebUI lists only rows with `is_active=1` (hit on 2026-09-29). Keep the unserved fallback tag `is_active=0` so a stray selection cannot trigger a hot-swap that never frees.
- **Hotswap:** the `serve` arg is only the boot default — any *installed* model loads on demand (one resident at a time). With one model installed, that path is now dormant by design, which is what keeps RAM flat.
- **Prerequisite:** `RLIMIT_MEMLOCK` unlimited (via `/etc/security/limits.d` + systemd `conf.d` drop-ins) — FLM won't load otherwise.
- **Tuning (A/B-measured):** `--prefill-chunk-len 32768` gives the best prefill (~15% over default); `--pmode` makes no measurable difference; `--ctx-len` is nearly free (KV scales with actual tokens).

**Delegating to the NPU as a *subagent*** (built 2026-08-24; verdict in [is-4b-for-me.md](is-4b-for-me.md)). The "not an agent" finding above is now much stronger evidence against this than it was: pi's `subagent` extension can pin a `handyman` to `flm/gemma4-it:e2b`, but the 2026-09-25 runs show the model will not emit tool calls, so any delegated task must be **pure text-in/text-out** — summarize, classify, extract, title. Within that envelope it works well (6/6 on titles). Outside it, it fails silently and plausibly, which is the worst failure mode there is.

---

## 5. 🎨 Image generation & editing — stable-diffusion.cpp on Vulkan (canonical)

ollama can't generate images (its experimental image-gen is macOS/MLX only; the Linux build 404s `/images/generations`). The image stack is the visual twin of the Vulkan decision: **[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) on RADV Vulkan** — no ROCm, no PyTorch. (ComfyUI would need ROCm-PyTorch on gfx1151 — fragile, GPU-hang history; see §7.)

**Install — AUR, upstream prebuilt.** `stable-diffusion.cpp-vulkan-git` builds from source and failed to compile here (`ggml_quantize_i8_convrot` undeclared = ggml symbol skew), so this ran for six weeks as a hand-unpacked zip in `~/.local/opt/sdcpp` — the only engine on the box outside any package manager. `stable-diffusion.cpp-vulkan-bin` (AUR, first submitted 2026-10-06) wraps *that same upstream zip*, so it was a drop-in; migrated 2026-10-09, `de298c2` → `3f8527a`:
```bash
yay -S stable-diffusion.cpp-vulkan-bin   # -> /usr/bin/sd-cli, /usr/bin/sd-server
sd-cli --list-devices    # shows:  Vulkan0  AMD Radeon 8060S Graphics (RADV STRIX_HALO)
```
Same shape as `llama.cpp-vulkan-bin`: files land in `/usr/lib/<pkgname>/` with `$ORIGIN` RUNPATH and symlinks into `/usr/bin`, so no `LD_LIBRARY_PATH` wrapper is needed. Both pin a release tag + sha256, so a newer upstream build needs two lines bumped in the PKGBUILD (`pkgver`, `sha256sums_x86_64`) — which is how llama.cpp sits at `b11103` while the AUR still says `b10453`.

**Server — `sd-server.service` (user), FLUX.2 klein 4B.** One hot server on `:7860` serves the A1111 routes (`/sdapi/v1/*`), the OpenAI image routes (`/v1/images/generations`, `/v1/images/edits`) and a built-in web UI at `/`. It replaced the FLUX.1-dev unit on 2026-11-18 (klein is ~8 s against 64 s at 768²); the old FLUX.1-dev files stay in `~/Models/sdcpp/flux/` for the Kontext fallback. Unit (`configs/systemd-user/sd-server.service`):
```ini
[Service]
ExecStart=/usr/bin/sd-server \
  --diffusion-model %h/Models/sdcpp/flux2/flux-2-klein-4b-Q8_0.gguf \
  --vae %h/Models/sdcpp/flux2/flux2-vae.safetensors \
  --llm %h/Models/sdcpp/flux2/Qwen3-4B-Q8_0.gguf \
  --flash-attn on --steps 4 --cfg-scale 1.0 \
  --listen-ip 127.0.0.1 --listen-port 7860
Restart=on-failure
```
`--cfg-scale 1.0` and `--steps 4` are the recipe for the distilled klein model (the sd-server default CFG of 7 washes it out). Model files (8.9 GB, Apache-2.0) are in `~/Models/sdcpp/flux2/`. klein's weakness is text inside images (letters dropped or garbled).

**Measured** ([`bench/2026-11-17-sd-cache/`](bench/2026-11-17-sd-cache/RESULTS.md)): klein 4 steps **7.9-8.4 s at 768²**, 12.8 s at 1024²; wrapper timings 4.4 s (`sd-gen` 768×512) and 13 s (`sd-edit`/`sd-insert` 768²). FLUX.1-dev Q8 at 20 steps took 64 s at 768², 39 s with `--cache-mode spectrum` (1.6-2×; useless at 4 steps).

**CLIs** (bodies in `configs/WRAPPERS.md`, skill in `configs/skills/sd-images/`):
```bash
sd-gen    "<prompt>" [out.png] [WxH]          # text to image
sd-edit   in.png "<instruction>" out.png      # whole-image edit, keeps the input size
sd-insert in.png "<instruction>" out.png      # surgical: the original is composited back where the edit changed little
SD_ENGINE=kontext sd-edit ...                 # cold FLUX.1-Kontext via sd-cli, 42-76 s, better at changing text in images
```
All three call `sd-render`, which talks to `:7860` (override with `SD_URL`). Outputs go to `~/Pictures/sd/`.

**Prompting for realism:** describe MATERIAL + LIGHT ("fine individual hairs, dark-brown, matched lighting"), name the target, add "keep everything else unchanged". Not yet tried: klein 9B, Z-Image Turbo, Qwen-Image (best in-image text).

---

## 6. 🛠️ Operational notes & gotchas (canonical)

- ⚠️ **`rocm-smi` power/clock readouts are unreliable.** It warns "low-power state" and shows N/A even at 100 W / 96% busy — it can't read the Strix Halo SMU. Use amdgpu sysfs + lm_sensors:
  - `cat /sys/class/drm/card1/device/gpu_busy_percent` — utilization
  - `sensors | grep PPT` — SoC power (~15 W idle → ~100 W load)
  - `cat /sys/class/drm/card1/device/mem_info_gtt_used` — GPU memory in use
- **Memory budget with everything hot (re-measured 2026-09-25).** The router keeps **one** model resident (`--models-max 1` evicts before it loads). **GTT is not a separate pool — on a UMA APU it is system RAM, pinned.** Hard GTT cap **105.47 GiB** (`mem_info_gtt_total` = 108,000 MiB) inside **121.5 GiB** of total RAM, so the real budget is the total. **tiel-coder (~24.4 GiB)**, **qwen3.6 (~27.8 GiB)** or **qwen3.8 (~31.4 GiB)** leave ample room for sd-server FLUX (~21 GB idle) + FLM (3.93 GB of *ordinary RAM*) + OS. With flash-next gone the whole roster is comfortably inside budget and this stopped being a live constraint — the numbers below are kept because the *failure modes* they document are general. **`qwen3.8-flash-next` *was* the hard case (retired 2026-09-25): 60.7 GiB GTT + 27.3 GiB host RAM = 88 GiB**, because 26.8 GiB of it (`per_layer_token_embd.weight`, `iq4_nl`) has **no Vulkan implementation** and cannot be offloaded at any setting — `-ot ...=Vulkan0` aborts with a core dump, and it is *not* a budget problem (Vulkan reports 110,638 MiB free and auto-fit says "no changes needed"). Measured placements, same model, faults during generation: `mmap`@262k **~188 faults/s sustained**; `mmap+mlock`@262k **1,343** and MemAvailable 7.9 GiB; `none`@262k **2,684** and **3.76 GiB of swap**; **`none`@65536 → 18 faults, zero swap, 26.5 t/s**. That last is the shipped config. The older trap still compounds it: **sd-server retains ~22 GB of compute buffers after a generation**, reclaimed by `sd-reclaim.timer`.
- **GTT "used" lingers after unload** — the TTM page pool retains freed pages (reclaimable under pressure).
- ⚠️ **CPU-instead-of-GPU — two Vulkan gotchas** *(ollama-era env vars; the diagnostic still applies to any Vulkan backend)*: (1) the iGPU-enable flag missing → iGPU dropped → CPU; (2) `GGML_VK_VISIBLE_DEVICES` as a multi-index list → enumerator core-dumps → CPU. Diagnostic: **100% CPU = backend failed; a partial split = model didn't fit.** (`nvidia_icd.json` is a harmless red herring — hyprland/steam depend on it.)
- **linux-firmware caution:** a late-2025 MES firmware caused GPU page faults with ROCm on gfx1151. If inference breaks after a firmware update, downgrade `linux-firmware` first.
- **Escape hatch:** the sharpest gfx1151 work (rocWMMA FA, newest Vulkan, sideloaded GGUFs) lands in **standalone llama.cpp** before any wrapper — which is exactly what the current stack is.

---

## 7. 🚫 Evaluated & rejected (canonical)

> 🔬 **The tuning research reported — 2026-10-01 (evening).** The pass flagged here this morning has landed. What it **settled** is folded into the table below and into §2.5; what it **did not** is listed under *Still open* immediately after. ⚠️ **No `models.ini` change is recommended on the strength of it.** Every open item below is a *"measure first"*, and the two known drifts it was asked about are now stated rather than resolved: `cache-type-k/v = q8_0` is on **three of nine** sections (`qwen3.8`, `gemma4-dense-mtp`, `laguna-xs` — verified in the live file), and `ubatch-size` is **`2048` roster-wide**, not the `512` pin §2.5 describes.
>
> **Settled, and closed:**
>
> | finding | status |
> |---|---|
> | **MoE expert-offload flags** (`--cpu-moe` / `--n-cpu-moe` / `-ot`) | **Rejected, permanently** — row below |
> | **`--swa-checkpoints` is not a second knob** | It is an *alias*. `llama-server --help` on b11103 prints one line, three spellings: `-ctxcp, --ctx-checkpoints, --swa-checkpoints N`. The router renders the config's `ctx-checkpoints` as `--swa-checkpoints 8` on the model process — **the same option, not a second one** |
> | **`ctx-checkpoints = 8` is correct** | Justified by `7220363`'s own measurement — 164 KiB/token parked against 30.8 KiB live. **Leave it** (`configs/README.md`) |
> | **MTP is already on, on three models** | `spec-type = draft-mtp` on **`qwen3.8`** (no `spec-draft-model` — an *embedded* head; `n-max 2`, draft KV `q8_0`), **`gemma4-moe-mtp`** (`mtp-gemma-4-26B-A4B-it-Q8_0.gguf`, `n-max 2`) and **`gemma4-dense-mtp`** (`mtp-gemma-4-31B-it-Q8_0.gguf`, `n-max 4`). Acceptance is **already observable without new instrumentation** — `mtp-test.log` line 21: `draft acceptance = 0.43750 ( 21 accepted / 48 generated), mean len = 2.31` |
> | **`flash-attn 1` is parsed, not silently ignored** | The router passes `--flash-attn 1` through to the model process verbatim (read off `/proc/<pid>/cmdline`). The 2025-era *"Vulkan FA falls back to CPU"* claim was **refuted 0–3** in verification — it rested on a March 2025 **Nvidia-only** statement |
> | **`reasoning-budget 4096` is correctly placed** | Between a ~932-token healthy peak and a 1,815-token runaway. **Leave it** |
>
> **Still open — these need measurement, and nothing below is a recommendation:**
>
> | open item | what is actually known | what is missing |
> |---|---|---|
> | **`ubatch 2048` at depth** — *the highest-risk setting on the box* | The `512` pins it replaced were the **measured** watchdog mitigation. What makes 2048 survivable is the raised compute watchdog: `amdgpu.lockup_timeout=2000,20000,2000,2000`, format `[GFX,Compute,SDMA,Video]` — **20 s on the compute ring** against a 2 s default (verified in `/proc/cmdline` and `/sys/module/amdgpu/parameters/lockup_timeout`). Rough sizing: 2048 tokens at the measured **401 tok/s at 110k ≈ 5.1 s** per submit, extrapolating to **~10 s at 262k** — inside 20 s, but not by much | A **per-model depth sweep**: 512/1024/2048 × 64k/128k/262k, `mistral-small4` and `gemma4-dense-mtp` first. ⚠️ The 5.1 s and ~10 s are **arithmetic on one measured rate**, not measurements of a submit. ⚠️ The gfx1151 ubatch knees circulating publicly were **voted down 0–3** and must not be imported |
> | **KV cache split** | Three of nine carry `cache-type-k/v = q8_0`; the other six are **f16 by inheritance from `74695e8`, not by decision**. Symmetric `q8_0` roster-wide is the candidate. KLD at 65k: q8_0/q8_0 **0.006425** · q8_0/q5_1 0.007628 · q8_0/q4_0 0.012340 | A measurement **on this box**. ⚠️ The q5_1 silent-fallback risk (197 t/s vs 1509 t/s, GPU at 0%) is **entirely CUDA evidence, zero Vulkan** — it does not transfer. ⚠️ **This is KV-cache quantization, not weight quantization: the repo's q4 weight floor does not apply to it.** And §2.5's arming combo (`q8_0` KV + MTP + long context, llama.cpp [#27076](https://github.com/ggml-org/llama.cpp/issues/27076)) argues the other way on exactly the three sections that already have it |
> | **MTP `n-max`** (2 / 2 / 4) | Never swept. The claim that depth is non-monotonic *here* was **refuted 0–3** | A sweep. Refuted ≠ disproven — it is **unsettled** |
> | **ngram speculative decoding** | `--spec-type` on b11103 accepts `none,draft-simple,draft-eagle3,draft-mtp,draft-dflash,draft-dspark,ngram-simple,ngram-map-k,ngram-map-k4v,ngram-mod,ngram-cache` (verified). ngram drafters carry **no resident weights** — the asymmetry that stops draft-*model* economics transferring to unified memory — and they are **the only speculation option for the six models with no MTP head** | A measurement. The 2026-09-25 `ngram-simple` rejection (~10% slower) tested **one** of the five ngram variants |
> | **`-cms` / `--checkpoint-min-step`** | Default **8192**, unused here | It is the **cheaper neighbour** to raising the checkpoint count, and has never been tried |
> | **`cache-ram` vs GTT** | `mistral-small4` resident (**88.69 GiB**, measured earlier — not re-read tonight, since loading it would evict the resident model) plus a fully-occupied 28 GiB prompt cache ≈ **117 of 121.5 GiB**. The one configuration where they genuinely contend | ⚠️ **That arithmetic assumes the router is alone, and it is not** — `openjev` on `:8102` holds a 16 GB model resident *outside* `--models-max 1`, permanently. The honest canary is **`/proc/pressure/memory`**, not `MemAvailable` |

| Tweak / option | Verdict |
|---|---|
| `amd_iommu=off` | <2% tg gain; disables the XDNA NPU + USB4 DMA protection. |
| `iommu=pt` | Measured no-op on Strix Halo. |
| `amdgpu.gttsize` | Deprecated — `ttm.pages_limit` instead. |
| 90–96 GB BIOS VRAM carve | Worse than GTT: caps GPU memory lower, starves the OS, no live resize. tg is bandwidth-limited regardless. |
| `HSA_OVERRIDE_GFX_VERSION` | Unneeded with current ROCm; irrelevant on Vulkan. |
| CPU governor tweaks | Already performance EPP; tg is bandwidth-bound. |
| Quantized KV cache (`q8_0`/`q4_0`) | **Partially adopted — for capacity, not speed — and the roster is split.** The 2026-08 measurement still stands: ~5–6% pp cost for **no tg gain**, so judge it as a memory lever, not a speed one. ⚠️ **Corrected 2026-10-01:** this row used to read *"every router model now runs `cache-type-k/v = q8_0`"*. **It does not.** Three of nine do — `qwen3.8`, `gemma4-dense-mtp`, `laguna-xs` — and the other six are **f16 by inheritance from `74695e8`, not by decision**. Symmetric `q8_0` roster-wide is a candidate, **unmeasured here**; see *Still open* above, and note §2.5's arming combo cuts the other way. ([BENCHMARKING.md](BENCHMARKING.md)) |
| Manual flash-attention flag | **Still ±2% in A/B — but the "redundant" half of this row was wrong.** It claimed the engine *already* launches `--flash-attn auto`. On this box `models.ini` sets `flash-attn = 1` on all nine sections and the router passes **`--flash-attn 1`** verbatim to the model process (read off `/proc/<pid>/cmdline`, 2026-10-01). It is **parsed and honoured, not silently ignored** — the 2025-era "Vulkan FA falls back to CPU" claim was refuted 0–3, resting on a March 2025 **Nvidia-only** statement. Keep the flag; expect ±2%, not a win. |
| ollama in Docker (ROCm images) | Broken on Strix Halo — native install instead. |
| AUR `ollama-vulkan` / `-bin` | Lags official (new models won't pull); its config crashed Vulkan (`GGML_VK_VISIBLE_DEVICES=0,1,2,3`). |
| Vulkan → ROCm | *(⚠️ time-sensitive — re-test)* gfx1151 mid-2026: ~+20% pp but **~−25% tg** (the bottleneck); no official gfx1151 ROCm. Vulkan wins for generation **today** — most likely assumption to be overturned by a ROCm release. (rocm-experiment/) |
| Ubuntu ("AMD's official distro") | Arch kernel/Mesa (7.1.x / 26.1.x) is **newer than Ubuntu 26.04 LTS**; gfx1151 ROCm unsupported on any distro; the NPU already works. A downgrade for this chip. |
| ollama for image generation | Experimental image-gen is macOS/MLX only; Linux 404s. sd.cpp-Vulkan instead (§5). |
| ComfyUI for image generation | PyTorch → ROCm-only on gfx1151; GPU-hang history. sd.cpp-Vulkan instead, unless the full node/LoRA/ControlNet ecosystem is required (then the [`comfyui-gfx1151`](https://github.com/IgnatBeresnev/comfyui-gfx1151) ROCm Docker). |
| [FreeToken](https://github.com/FlashML-org/FreeToken) (edge MoE co-exec engine) | N/A here — **NVIDIA-only** (RTX 30/40/50); its CPU↔GPU expert-offload thesis is moot on a unified-memory APU (no VRAM/RAM split to optimize), and it targets huge **MoE**, not our slow *dense* qwen3.8. |
| Speculative decoding — `draft-simple` | **Rejected (2026-09-25).** qwen3.6 as draft for flash-next measured **3.9 t/s against a 17–20 t/s baseline — 0.2×**. MoE expert scatter: verifying N tokens in one pass touches up to N×10 distinct experts, cancelling the bandwidth amortisation speculation depends on. |
| Speculative decoding — `ngram-simple` | **Rejected (2026-09-25).** ~10% slower than baseline. No draft model, but the same verification cost. |
| Speculative decoding — `draft-mtp` (native MTP head) | **Does not load on mainline llama.cpp (2026-09-25).** unsloth's `mtp-shared-Q8_0.gguf` has no embedding table by design; mainline's draft loader demands a standalone model → `check_tensor_dims: tensor 'token_embd.weight' not found`, server exits 1, router answers **HTTP 500**. Needs unsloth's patched build. **BUT this is head-specific, not a mainline limitation (revised 2026-09-27):** gemma4's *standalone* MTP heads load on stock b11103 and win — `mtp-gemma-4-31B-it-Q8_0.gguf` **1.67× flat across depth**, 26B-A4B 1.44×→1.07×. Both ship in the roster. ⚠️ **Three roster models run `spec-type = draft-mtp`, not one, and the odd one out is the opposite of what you would guess:** `gemma4-moe-mtp` and `gemma4-dense-mtp` each name a **separate** `spec-draft-model` file, while **`qwen3.8` names none** — its head is *embedded* in the weights (`blk.N.nextn.*`). Do not restate this as *"only qwen3.8 uses a draft model"*; that is backwards, and it has been written down backwards before. `--spec-type` is **required**: it defaults to `none`, so `-md` alone is a silent no-op. ⚠️ A bad draft model doesn't degrade the model — it takes it **offline**. |
| `--spec-type` left unset while passing `--model-draft` | **Silent no-op.** `--spec-type` defaults to `none`, so a draft model alone does nothing and warns about nothing. Cost an entire misdiagnosis before it was caught. |
| `--swa-full` | **Superseded and now harmful.** Context checkpoints (b11103, 32 by default) do the job: 10,432/10,443 tokens reused, **8,726 ms → 210 ms (41×)**, 5.2 GiB of KV instead of 55 GiB — and `--swa-full` attempted a 220 GiB allocation and crashed. gemma4-swa/ carries a superseded banner. |
| `gemma-4-12B-it-agentic-v2` for the agentic seat | **Rejected (2026-09-29), both quants.** `Q4_K_M` fails at both ends of the sampling range — a **46-minute, 14,871-token non-yielding turn** at `temp 1.0`, and **39 byte-identical repeated tool calls** at `temp 0.3`. `Q8_0` at `temp 0.3` is the only configuration that finishes (209 s, 6 calls), and it gathers **nothing**: every `bash` call put `$(…)` inside single quotes so each substitution ran locally, after which it fabricated the table (an `Apple M1 Pro` for an i7-4870HQ). Scores **5/28** — all coincidence — against `tiel-coder`'s **28/28 in 73 s**. ⚠️ Its early failures looked like a broken GGUF and were **the roster's sampling preset**: `temp 1.0 / top_k 64` gives `bash -n` **0/3**, `temp 0.3 / top_k 20` **3/3**. Gemma's official preset is fine on `gemma4-dense-mtp` and `gemma4-moe-mtp` — this is the fine-tune. ([BENCHMARKING.md](BENCHMARKING.md) lessons 20–21) |
| MoE expert offload — `--cpu-moe` / `--n-cpu-moe` / `-ot` | **Rejected, permanently (2026-10-01).** These add **no offload mechanism**: [PR #15077](https://github.com/ggml-org/llama.cpp/pull/15077) touches **exactly one file, `common/arg.cpp` (+23/−7)** — argument parsing, with no `ggml/` or `src/llama-*.cpp` change (verified against the GitHub API). All they do is bind expert-FFN tensors to the **CPU buffer type** via tensor-name regexes. ⚠️ **`--n-cpu-moe N` means the first N _layers_, not an expert count** (`llama-server --help`: *"keep the Mixture of Experts (MoE) weights of the first N layers in the CPU"*). Both legs of the dGPU rationale are **absent here**: there is no PCIe hop to avoid, and `ttm.pages_limit=27648000` gives a **105.47 GiB GTT cap** (`mem_info_gtt_total` = 113,246,208,000 B) that already holds `mistral-small4` at 88.69 GiB. Sibling flags **`-ncffn`/`--n-cpu-ffn`** and **`-ncmoed`/`--n-cpu-moe-draft`** are rejected for the same reason. **There is no `moe_expert_reuse` or expert-parallelism flag in llama.cpp at all** — grepped the full `--help` on b11103; it does not exist. |
| eGPU (external NVIDIA GPU) | **Viable future path, parked** — see sidenote ↓. |

> **↪ Sidenote — the eGPU escape hatch (considered 2026-09-01, not adopted).** The two chronic pains are both consequences of *this* silicon: dense qwen3.8 at ~9 t/s (the ~212 GB/s bandwidth ceiling) and RADV `ErrorDeviceLost` crashes. A discrete **24 GB NVIDIA eGPU** (3090/4090, ~1000 GB/s) fixes both — qwen3.8 (16 GB, fits) → **~45 t/s (~5×)**, prefill much faster, and **CUDA is crash-free** (no RADV). The eGPU link (USB4/OCuLink) is only a one-time weight-load cost, not per-token, so it isn't the bottleneck. **Best config = hybrid:** keep qwen3.6 on the iGPU (~57 t/s, fine), move qwen3.8 to the eGPU. **The catch:** it caps GPU-resident models to ~24 GB — surrendering this box's whole *128 GB unified-memory, run-huge-models* thesis — plus cost (~$900–2k), a USB4/OCuLink port (**verify on the EVO-X2**; OCuLink > USB4 for load speed), NVIDIA-on-Linux + eGPU-hotplug friction, and a bulky enclosure. **Verdict:** worth it *only if* fast + stable qwen3.8-class inference matters more than big-model capacity — and since we've trimmed to ≤24 GB models anyway, it aligns with actual usage. Bookmarked, not bought.

---

## 8. 📚 References

**In this repo:**
- [JOURNAL.md](JOURNAL.md) — the archive: harness pivot (2026-08-31), ollama decommission (2026-09-02), AUR prebuilt migration (2026-09-03), SearXNG fix, **the router consolidation + speculation verdict (2026-09-25)**, postmortem, log-anchored timeline, ollama-era config record
- [BENCHMARKING.md](BENCHMARKING.md) — every measured table + operator lessons + method
- MIGRATION.md — the ollama → llama.cpp / llama-swap decision record
- OPENCLAW_SDLC.md — the portable SDLC playbook (retired-gateway pattern doc) · [principles.md](principles.md) · [hybrid_sdlc_system_prompt.md](hybrid_sdlc_system_prompt.md)
- `configs/` — **the live configs, tracked** (`models.ini`, the systemd units, pi, opencode, omp, the kernel cmdline) + `sync.sh`
- [`bench/`](bench/README.md) — **the benchmark harness** (`runmodel.sh`, `probes.py`, `hardprobes.py`, `agentic.py`) + `ggufcheck.py`, which reads a GGUF's tensor dtypes over an HTTP **Range** request so a model can be vetted *before* downloading it
- [is-4b-for-me.md](is-4b-for-me.md) — the small-model analysis · rocm-experiment/ · gemma4-swa/

**External:**
- [Strix Halo homelab wiki](https://strixhalo.wiki) · [llm-tracker.info — Strix Halo](https://llm-tracker.info/_TOORG/Strix-Halo) · [kyuz0/amd-strix-halo-toolboxes](https://github.com/kyuz0/amd-strix-halo-toolboxes)
- [Jeff Geerling — VRAM allocation on AMD AI APUs under Linux](https://www.jeffgeerling.com/blog)
- [ollama GPU docs](https://github.com/ollama/ollama/blob/main/docs/gpu.md) · [llama.cpp Vulkan flash-attention PR #19625](https://github.com/ggml-org/llama.cpp/pull/19625) · ROCm gfx1151 gpt-oss deadlock reports ([ollama #16480](https://github.com/ollama/ollama/issues/16480), [ROCm #6027](https://github.com/ROCm/ROCm/issues/6027))
- [stable-diffusion.cpp (leejet)](https://github.com/leejet/stable-diffusion.cpp) · [FastFlowLM](https://github.com/FastFlowLM/FastFlowLM) · [Artificial Analysis](https://artificialanalysis.ai) · [Scale SWE-Bench Pro leaderboard](https://scale.com/leaderboard)

---

*Verified on this box, 2026-10-01, on `linux-omarchy 7.2.5-3` (§1.6): llama.cpp AUR prebuilt (`llama.cpp-vulkan-bin` b11103, Vulkan/RADV) in **router mode** on `:8100` — one unit, nine models (`tiel-coder` default, at thinking `minimal` · `qwen3.8` · `laguna-xs` · `gemma4-moe-mtp` · `qwen3.6` · `gemma4-dense-mtp` · `muse-glimmer` · `gpt-oss` · `mistral-small4`; 205 GiB of GGUF), `--models-max 1` + `--parallel 1` + `--cache-ram 28672` + `--cache-reuse 256`, never co-resident, every model carrying a `reasoning-budget` backstop, and **every harness slot that can reach the router pointing at `tiel-coder`** (15 slots audited, 0 can evict); a standalone `openjev` on `:8102` resident outside the router; kernel cmdline pinned `amdgpu.lockup_timeout=2000,20000,2000,2000` — serving **pi/pi-web** (web-search via the local SearXNG `:8888`) · FastFlowLM (XDNA NPU, `gemma4-it:e2b` + `embed-gemma:300m` co-resident) on session titles and embeddings · stable-diffusion.cpp Vulkan (FLUX.2 klein) · whisper.cpp Vulkan (STT) · whisper · FLUX · browser TTS · NPU chat + embeddings) · **no ollama, no OpenClaw; `opencode` and `omp` live as the two secondary harnesses; `qwen-code` dropped; `qwen3.8-flash-next` retired and its weights deleted**. Live configs tracked in `configs/`. See [JOURNAL.md](JOURNAL.md) for build history + postmortem and [BENCHMARKING.md](BENCHMARKING.md) for measured results.*
