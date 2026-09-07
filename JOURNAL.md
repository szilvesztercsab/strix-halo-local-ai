# 📜 Dev journal & postmortem — GMKtec EVO-X2 local-AI build

*The box arrived **2026-07-16 ~14:00**. This is the honest record of turning it into a local-AI host — what got built, what got torn down, and what it taught. This doc is the **archive**: history lands here and nothing leaves it. Current state lives elsewhere — [README.md](README.md) (the how/why guide + the canonical current-state box) · [BENCHMARKING.md](BENCHMARKING.md) (the measured results) · [MIGRATION.md](MIGRATION.md) (the ollama→llama.cpp decision record) · [OPENCLAW_SDLC.md](OPENCLAW_SDLC.md) (the retired gateway's portable playbook).*

---

## 🔄 The harness pivot (2026-08-31) — OpenClaw retired

> **⚡ Update 2026-08-31.** The OpenClaw / SkaBot always-on WhatsApp agent (a recurring subject below) was **evaluated as a POC and removed** — too obtrusive and complex to operate on this box (config sprawled across ~6 stores, a persistent docs-vs-reality gap). The live agent harness is now **`pi` + `pi-web`** on **`llama.cpp` built from git master**, serving `qwen3.6` (:8090, MoE driver) + `qwen3.8` (:8081, dense reasoner); ollama backed OpenWebUI + fallback. *(That pre-swap topology was the THEN-current state — it was renamed + port-swapped on 2026-09-04, and the engine moved off git master on 2026-09-03: see the timeline. The current table is the [README current-state box](README.md).)*
>
> The OpenClaw run **seeded `OpsBit`** — a WIP autonomous ops & observability assistant. The payoff was the lessons: *observe-the-agent-itself* (the whole debug arc needed raw-stream capture + sqlite spelunking to see what the agent did), hard/robust runaway guards, context-as-a-resource, model-tier = tool-calling ability, scoped tool surfaces, single-source observable state.
>
> The POC's portable SDLC playbook (HITL gates, skills, sandboxing) was distilled into [OPENCLAW_SDLC.md](OPENCLAW_SDLC.md); the serving-layer decision record is [MIGRATION.md](MIGRATION.md). Everything below stands as the honest record of that arc.

---

## 📜 Postmortem (the short, honest version)

### 🎯 The goal

Make one Strix Halo mini-PC (Ryzen AI Max+ 395, 128 GB unified, ~212 GB/s, one iGPU + an XDNA2 NPU) a self-contained AI host — local LLMs (ollama/Vulkan), an always-on agent (OpenClaw/SkaBot on WhatsApp), a terminal agent (pi), speech-to-text, and image generation — no cloud dependency.

### ✅ What went right

- **The one rule held all the way down.** `tg ≈ 212 GB/s ÷ active-bytes-per-token` predicted every speed outcome — MoE fast, dense slow, and it even explained why *big context* is slow (KV is bandwidth too). Every model and config decision traced back to it. (The rule itself: [README — the one rule](README.md).)
- **Measured, didn't assume.** The wins that stuck were the ones we put on a scale: Vulkan-beats-ROCm (+8.5/+13%, [rocm-experiment/](rocm-experiment/README.md)), KV-f16 (the "q8 is 40% faster" claim was just wrong — [BENCHMARKING.md](BENCHMARKING.md)), tokens/sec ≠ tasks/sec, and the base-context trim (9.3k→7.8k). RAG (corroborated web research) repeatedly caught confident-but-wrong reasoning before it became a config.
- **Every experiment was reversible.** The ROCm and swa-full detours live on as tear-down-able scripts, not scars ([rocm-experiment/](rocm-experiment/README.md) · [gemma4-swa/](gemma4-swa/README.md)). Nothing important was ever one command from unrecoverable.
- **We landed clean.** qwen3.6 as a fast, reliable driver; a trimmed roster; a stall-proof "smart consultant" reasoner; ollama on the version that fixes the cold-start; ~50 GB reclaimed.

### ❌ What went wrong — one root cause, three hats

The failures below were the *assistant's* implementation calls; the operator's instincts were consistently the **course-corrections** (see the meta-lesson). What matters for prevention isn't whose they were — self-blame ("I overcomplicated") isn't a control you can rely on — it's that **three of the five share a single root cause: building before running the cheap test that would have falsified the premise.** So the fix is one guardrail, not three apologies:

| # | Failure | What happened |
|---|---------|---------------|
| 1 | **The swa-full container — a day on a false premise** | "Knew" ollama couldn't reuse gemma4's SWA cache and built a whole external llama-server around it. One direct measurement — ollama warm-caching a follow-up in 1.3 s — proved the premise wrong. ([gemma4-swa/](gemma4-swa/README.md)) |
| 2 | **NPU embeddings — wired before verified** | Built the whole embedding pipeline before checking that the NPU's 4-bit quant preserves vector geometry. It doesn't (a *different* pair scored higher than a *similar* one) → reverted to nomic on the iGPU; the NPU stays a *generation* engine. |
| 3 | **qwen3.8 as orchestrator — deployed before its tool-loop was tested** | A dense reasoning model stalled (600 s, zero output) and gummed up the gateway on autonomous multi-step tool tasks — predictable from its nature, and ≤5 min to have tested first. |

→ **Root cause: no falsification gate.** Each of the three would have cost minutes to disprove up front and instead cost hours. The fix is a *control*, not "be smarter next time": run the smallest experiment that could kill the idea before building on it (**action item #1**).

Two more, different in kind:

- **The `NUM_PARALLEL=3` regression.** Chasing "max everything," a config that looked fine at load (lazy KV) **crashed** every real large-context request. **Where we got lucky:** it surfaced in our own testing, not in the operator's live 267k-token session — which it would have taken down. That was luck, not process. *Lesson: exercise the real path, not the load path.*
- **The keep-warm ping** — half-baked first as a fix, then as a fear, until RAG showed it was neither and the real cause was the known ollama v0.32 recurrent-layer bug (fixed upstream in 0.33.x; we ran 0.33.2).

### 🧭 The meta-lesson

On this hardware the *constraints* win — one GPU, one memory bus, one slot. Simple + native + measured beats clever + complex almost every time. The best course-corrections came from the human's instincts ("keep it simple," "don't cut the context," "use the NPU for what it's good at," "invert the orchestrator") meeting breadth-plus-measurement. The right process isn't being right the first time — it's making every claim cheap to falsify.

---

## ✅ Action items

*What a postmortem is actually for: the lessons above as tracked work, not just wisdom. Status as of 2026-08-30. The gateway these target is gone (retired 2026-08-31) — the table is historical.*

| # | Item | Type | Status | Next step |
|---|------|------|--------|-----------|
| 1 | **Falsification gate** — run the ≤5-min premise-killing test before building any workaround | process | **adopted** | record the test + result in [BENCHMARKING.md](BENCHMARKING.md) each time it applies |
| 2 | **Gateway hangs on restart** (needs `SIGKILL`) — the one *live* defect | reliability | **OPEN · unrooted** | trace which plugin/session ignores `SIGTERM`; workaround `systemctl --user kill -s KILL openclaw-gateway` |
| 3 | **Fast-fallback on timeout is unverified** | reliability | **OPEN · untested** | fault-inject — kill a model mid-turn, confirm the fallback actually fires |
| 4 | **Agent `exec` is an unrestricted host shell** | security | **OPEN** | allowlist tools or sandbox `tools.exec` |
| 5 | **No metrics/alerting on the always-on gateway** | observability | **OPEN** | health-check + one alert (gateway up · GTT headroom · p95 turn latency) |
| 6 | **`openclaw.json` versioned only via `.bak` files** | config-mgmt | **OPEN** | put the config under git |

*(#1–2 came out of this postmortem; #3–6 out of the SRE review of the stack — this table is where both land.)*

---

## 🗓️ Timeline — reconstructed from the box's own logs

*This replaces an earlier "weekly dev journal" that imposed an even week-by-week cadence the work never had. Every date below is anchored to a hard fingerprint — `/var/log/pacman.log` transactions, `openclaw.json.bak-*` mtimes, Claude session transcripts, dated memory notes — not to recollection. Where a claim can't be log-verified it's marked. The real shape isn't a steady climb — it's two short early bursts, a ~3-week quiet stretch, and a compressed four-day sprint at the end that produced most of the stack as documented:*

```mermaid
timeline
    Jul 16-17 : Box arrives ~14:00, archinstall 20:08 : ollama-rocm 22:46, removed Jul 17 16:08 : Vulkan wins day two
    Jul 21 - Aug 11 : 20-day quiet stretch (zero package activity)
    Aug 12-18 : 8-model pi benchmark : FastFlowLM (Aug 14) : 4-harness comparison : KV-cache A/B (Aug 18)
    Aug 25 : principles.md written
    Aug 26-28 : OpenClaw config sprint : whisper-STT saga (Aug 28) : ollama 0.33.2
    Aug 29 : ROCm A/B + gemma4-SWA saga (one day)
    Aug 30 : Consolidation : NPU-embeddings failure : NUM_PARALLEL=3 crash : postmortem
    Aug 31 : Harness pivot - OpenClaw retired, pi + pi-web on llama.cpp
    Sep 1-2 : ollama decommissioned : OpenWebUI re-homed 100% local : llama.cpp hardening
    Sep 3 : AUR prebuilt migration : SearXNG fix (CORRECTED)
    Sep 4 : Port swap (8081/8090) + unit renames
```

### Jul 16–17 — Arrival & the backend bake-off (2 days)

Box arrived Jul 16 (user recalls ~14:00 — unverifiable; the first hard timestamp is the OS install that evening). By **20:08** an `archinstall` was writing base + btrfs + amd-ucode to disk `[pacman genesis]`, Vulkan/RADV packages in by 20:10. Both backends were then actually *tried*: `ollama-rocm` + the full ROCm stack installed **Jul 16 22:46**, and only the next afternoon — **Jul 17 16:08** — was `ollama-rocm` removed and `ollama-vulkan` kept `[pacman]`. So the Vulkan-over-ROCm choice wasn't a decisive day-one rejection; it was a **head-to-head that Vulkan won on day two.** ollama 0.31.2 (AUR-source).

### Jul 18–21 — Settling

ollama bumped 0.31.2 → **0.32.1** on Jul 21 `[pacman]`. `qwen3-coder-next` dropped ~Jul 22 after losing to plain qwen3.6 in pi tests *(from session notes — the model's gone, so not log-verifiable)*.

### Jul 22 – Aug 10 — The quiet stretch (~3 weeks, mostly idle)

**Zero package activity for 20 days** `[pacman calendar jumps 07-21 → 08-11]`; a single Claude session on Jul 30 `[transcript]` is the only fingerprint. The box was set up and then largely left alone. The old journal papered this over with "roster experimentation (sparse in the record)" — honestly, there just wasn't much.

### Aug 11–12 — ollama packaging churn (3 hops, not one clean switch)

AUR-source `ollama` (0.32.1) → AUR-**binary** `ollama-bin` **0.32.8** (Aug 11 22:11) → **all pacman ollama removed** (Aug 12 16:33), moving to the **official `/usr/local` installer** `[pacman]`. *(The old journal's "switched to official 08-12, 0.32.9+" compressed this and mis-stated the version — it was 0.32.8.)* `gemma4:31b` retired ~Aug 11; Laguna 118B-A8B tried and measured smart-but-slow (~11.7 t/s — a 118B's always-on mass drags dense-like).

### Aug 12–18 — Measurement week (the benchmarks that hold up)

The 8-model pi agent benchmark (Aug 12–13). **FastFlowLM installed Aug 14 14:05** `[pacman]` — the NPU engine, earlier than the old journal's week-6/7 placement. The 4-way harness comparison (Aug 14 `[Claude sessions 22:33]`) and the KV-cache A/B (Aug 18 `[Claude session 17:35]`) — both **corroborated by dated sessions**, both accurate as recorded: the fastest generator wasted the most wall-clock in the loop; q8 KV isn't dramatically faster, keep f16. `KEEP_ALIVE=-1`; flash-attention confirmed auto-on. (The measured tables: [BENCHMARKING.md](BENCHMARKING.md).)

### Aug 19–25 — Sparse

Light activity (Aug 23 `[pacman]`); `principles.md` written **Aug 25 18:30** `[mtime]`.

### Aug 26–28 — OpenClaw bring-up, first docs, and whisper

The OpenClaw config sprint *begins* — first `openclaw.json` backup **Aug 26 04:02** `[mtime]`. README first drafted ~Aug 28. ollama upgraded to **0.33.2** (Aug 28, `/usr/local/bin/ollama` mtime 23:12) — the recurrent-layer restore-point fix (this is the real "cold-reprocess-after-idle" cure; it was the ollama v0.32 bug, not the harness). And the whole **whisper-STT saga happened the evening of Aug 28**, *not* "week 6": `whisper-cpp`+`ggml` installed **21:56**, the `ggml-vulkan`→`ggml-cpu`→`ggml-vulkan` backend dance **21:56–22:59** `[pacman]`, memory note **23:03** `[mtime]`. The fix that mattered was installing `ggml-cpu` alongside `ggml-vulkan` (~12× CPU on the iGPU). The old journal misfiled this a full week early.

### Aug 29 — The ROCm A/B and the gemma4-SWA saga (one day)

Both big experiments landed here `[backups bak-rocm-wire 02:43, bak-swa-wire 04:20; memory rocm-vs-vulkan 02:45, gemma4-swa 15:48]`. ROCm re-evaluated cleanly — Vulkan still wins the all-MoE roster (+8.5% pp / +13% tg), kept reversible ([rocm-experiment/](rocm-experiment/README.md)). The SWA container chased a "snail on OpenClaw" into a false premise (ollama caches fine) and was retired ([gemma4-swa/](gemma4-swa/README.md)); real culprits were compaction thrash + context ballooning.

### Aug 30 — Consolidation, the NPU-embeddings failure, the reasoner, and this postmortem (one day)

The final sprint `[backups bak-maxctx 02:04 → bak-reasoner 17:15]`:

- **NPU embeddings tried and failed** — 4-bit quant collapses the vector space → reverted to nomic on the iGPU; the NPU stays a *generation* engine ([README §4](README.md), [is-4b-for-me.md](is-4b-for-me.md)).
- The self-inflicted **`NUM_PARALLEL=3` crash** caught and reverted to 1.
- **Roster consolidated to three** — **qwen3.6** (driver, both OpenClaw + pi) · **gemma4** (light + fallback) · **qwen3.8** (smartest, now the opt-in `reasoner`) — dropping ornith/gpt-oss/muse-glimmer (recipes saved, ~50 GB reclaimed).
- Base context trimmed 9.3k→7.8k; reasoning-streaming on; the **inverted orchestrator** wired and gated opt-in (qwen3.6 drives; qwen3.8 consults *only on explicit operator request*).
- Then every doc — BENCHMARKING, this JOURNAL, the two experiment READMEs, the README modernization — rewritten and **fact-checked against these same logs**, which is how the timeline errors corrected above were caught in the first place.

### 🪦 Sep 1–2 — ollama decommission (2026-09-02) + OpenWebUI re-homed all-local + llama.cpp hardening

With OpenClaw gone and pi/pi-web on llama.cpp, ollama had no consumers left → **removed entirely** (binary, `/usr/local` libs, `~/.ollama`, the user, the disabled `ollama.service` unit) plus the concluded ROCm-vs-Vulkan toolbox images (~10 GB Docker reclaim).

**OpenWebUI was re-homed off ollama onto 100% local services:**

| Function | New home |
|---|---|
| STT | resident `whisper-server` (:8080, repathed to `/v1/audio/transcriptions`) |
| Image gen/edit | `sd-server` (:7860, FLUX.1-dev via the Automatic1111 API) |
| Web-search | **SearXNG** (Docker :8888) |
| TTS | browser Web Speech API |
| NPU chat | stays `gemma4-it:e4b` via FastFlowLM (:52625, the only consumer of that seat — right model, undecided job) |

Stale creds/pointers stripped (a dangling **ollama.com** web-search key, a dead `api.openai.com` model provider, an ollama image-gen endpoint). **Vision enabled** on both llama servers (`--mmproj`, verified). Also confirmed no Tailscale exit-node escape: every fixed node shares the same home public IP.

**🔎 SearXNG web-search reality (read from its own logs, not guessed):** every *scraping* engine is IP-blocked from this residential IP (DDG CAPTCHA, Brave 429, Bing/Mojeek/Wikidata 403/timeout) → results silently degrade to **0**; the only durable fix is an **API-key engine** (Tavily/Serper/google_cse) — scraper-swapping is whack-a-mole (`bing` was one such patch, now also dead).

> **[CORRECTED 2026-09-03:** the scrapers ARE all hard-blocked (confirmed in the container logs: bing 403, DDG CAPTCHA, brave 429, startpage CAPTCHA-suspended-1h, wikidata 403) — but the *actual* cause of the flaky/0/geo-skewed results was our own `keep_only: [bing, mojeek, wikipedia, wikidata]` config **excluding `google cse`**, the one engine this IP can reach (keyless public Custom-Search endpoint — no api_key, no quota, not bot-blocked like the scrapers). Fixed by `use_default_settings: true` (all default engines) → **20 correct, correctly-geolocated results in ~0.5 s**; the geo-skew fixed itself via google cse (no `default_lang` needed). Caveat: google cse is now a **single working leg** (redundancy in name only), so a real API-key second engine remains the durable reliability fix — see memory `searxng-web-search-config`. The hand-written `searxng-web-search.ts` extension was never the problem; the backend config was.]**

**🔧 llama.cpp hardening (Sep 1–2):**

- `--reasoning-budget 2048` on **qwen3.6 only** (the AFK/autonomous MoE driver — caps runaway thinking to a ~49 s worst-case + graceful wrap-up; qwen3.8, the supervised reasoner, left unbounded).
- Discovered **`--cache-reuse` ⊥ `--mmproj`** (multimodal disables cache-reuse — it's vision XOR cache-reuse on this build).
- Diagnosed a "Hi → blank bubble / stray `</tool_call>`" glitch as **`PI_REASONING_LEVEL=high`** (a stale env forcing high reasoning-effort → a degenerate thinking-only turn stripped to empty content), *not* a server flag.
- Measured live: qwen3.8 **~9.5 t/s** decode (dense 27B, bandwidth-bound) vs qwen3.6 **~42–47 t/s** (MoE) — the default `qwen3.8` is the source of "Working…" latency; switch to qwen3.6 for snappy interactive.

### 📦 Sep 3 — AUR prebuilt migration (2026-09-03)

For most of this project the two `llama-server` instances ran a hand-built git-master tree at `~/.local/opt/llamacpp-vulkan` (Vulkan/RADV). The *reason* for building from source was concrete: the RADV device-lost crash at ~53–62k context (the long-session killer) was only fixed in git master (PR #24872, UMA auto-disable) before any package carried it. By now that fix is in every current prebuilt, so the source build had outlived its purpose.

Migrated both units to the AUR **`llama.cpp-vulkan-bin`** (`b10453`, `/usr/bin/llama-server`, self-contained rpath libs — dropped the custom `LD_LIBRARY_PATH`/WorkingDirectory, kept **all** model-tuning flags). Done with discipline:

1. **Install first** (additive).
2. **Validate on the crash-prone canary** — packaged qwen3.8 prefilled **64,326 tokens clean** straight through the old crash zone (zero device-lost) with decode **9.9 t/s = parity**, and a real pi session came back clean (provider llama-cpp-reasoner→:8081, thinking medium, 12/12 turns reasoned, 0 tool errors, 0 blank-bubble, warm to 37.7k ctx).
3. **Only then** migrated qwen3.6 — **one server at a time, never both down.**

Official `extra/llama-cpp` is CPU-only 0.2.0 (no Vulkan) → the AUR Vulkan prebuilt is the maintained path. Deliberately **not** `IgnorePkg`-pinned (updates flow via `yay -Syu`; re-verify after each). Rollback was dropped and the **source tree removed** (713 MB reclaimed) once the AUR runtime was proven. Router-server mode (`--models-dir/-preset/-max`, now in-build) was evaluated and rejected: it collapses the two independent-lifecycle units into one process/one-fate, breaking the "never restart both at once / never mid-session" safety that the two-unit design exists to protect (reaffirms the llama-swap-not-adopted call in [MIGRATION.md](MIGRATION.md); the transferable lesson: [BENCHMARKING.md](BENCHMARKING.md)).

---

## 🪦 Ollama-era config record (historical)

*🪦 ollama was decommissioned 2026-09-02 — everything below is a historical record, not live config. Absorbed from the old README §1.2–1.5/§6 when those sections were demoted to pointers. Current stack: [README current state](README.md).*

### Backend env vars — the two mandatory, the one that crashes

The backend was the **official ollama install** (`curl -fsSL https://ollama.com/install.sh | sh`); as of **0.32.13 the official build bundles a Vulkan backend** (`/usr/local/lib/ollama/vulkan/libggml-vulkan.so`), so the AUR was no longer required.

- **`OLLAMA_VULKAN=1`** — Vulkan is **experimental/opt-in**; without it the backend is ignored. (Undocumented in `ollama help serve` but real.)
- **`OLLAMA_IGPU_ENABLE=1`** — the backend **drops integrated GPUs by default** (logs *"dropping integrated GPU; to enable, set OLLAMA_IGPU_ENABLE=1"*). Without it everything runs on CPU.
- ⚠️ **`GGML_VK_VISIBLE_DEVICES` must not be set to a multi-index list.** There is one real device (index 0); bogus indices (e.g. `0,1,2,3`) **crash the Vulkan enumerator** — a core dump during `--list-devices` → silent CPU fallback. Leave it **unset**.
- **The AUR (`ollama-vulkan-bin`) dead end:** it was necessary before upstream shipped Vulkan, but it **lags official** (new models won't pull) and its packaged config set exactly the crashing device list above. Sources are not mixed.
- **Diagnosis when it silently runs on CPU:** 100% CPU = backend failed (one of the vars above); a partial CPU/GPU split = the model didn't fit. (`nvidia_icd.json` is a harmless red herring — hyprland/steam depend on it.)

### System service + owned drop-in

The install script enables a **system** service (`/etc/systemd/system/ollama.service`) as user `ollama`, models in **`/var/lib/ollama/.ollama/models`**. A competing user service is avoided (the next `install.sh` re-enables the system one; they'd collide on `:11434`). Config is layered as an **owned drop-in** that survives upgrades and reinstalls.

**Applied** — `/etc/systemd/system/ollama.service.d/override.conf`:

```
[Service]
Environment="OLLAMA_VULKAN=1"              # enable the (opt-in) Vulkan backend
Environment="OLLAMA_IGPU_ENABLE=1"         # keep the iGPU (dropped by default)
Environment="OLLAMA_KEEP_ALIVE=-1"         # never idle-unload — models stay warm
Environment="OLLAMA_MAX_LOADED_MODELS=3"   # hold three models resident; a 4th evicts the LRU
Environment="OLLAMA_CONTEXT_LENGTH=262144" # full native window — no token-cutting
Environment="OLLAMA_NUM_PARALLEL=1"        # ⚠️ mandatory at full context
```

- The first two are the only vars strictly required for the GPU; `KEEP_ALIVE=-1` + `MAX_LOADED_MODELS=3` keep the working set hot (the driver + a light model + an embedder, or the reasoner).
- **`CONTEXT_LENGTH=262144` was raised from an earlier `131072` cap** — an operator call (*no token-cutting, even while benchmarking*). It is only safe **because `NUM_PARALLEL=1`**: with a single slot one session gets the entire KV budget and a 256k window fits; multi-slot would reserve `N × 262144` of KV and blow past the ~105 GB GTT. The full mutual-exclusion constraint (measured 2026-08-30) is in [BENCHMARKING.md](BENCHMARKING.md).
- **`OLLAMA_LOAD_TIMEOUT=15m`** — default `5m`; 60–90 GB models load slower from disk.
- **KV cache left at the f16 default** — `q8_0`/`q4_0` engage (FA on) and halve/quarter KV, but measured ~5–6% pp for **no tg gain** ([BENCHMARKING.md](BENCHMARKING.md)).
- **Flash attention left unset** — ollama launches `--flash-attn auto` and enables FA on Vulkan automatically; setting `OLLAMA_FLASH_ATTENTION=1` is redundant (A/B: ±2%).
- **Per-model vs. global scoping.** Per-model: `num_ctx` + all sampling params (Modelfile `PARAMETER` or per-request `options`). Global-only: `OLLAMA_KV_CACHE_TYPE`, flash-attention, `OLLAMA_NUM_PARALLEL`. The only per-model lever worth pinning was `num_ctx` (e.g. cap the dense `qwen3.8` so 256K doesn't reserve ~16 GB of KV up front). The **global** `OLLAMA_CONTEXT_LENGTH` forces one window on every model — fine because all retained models share a large native window — and it's the **only lever that reaches pi over `/v1`**, which can't pass `num_ctx` (safe at `NUM_PARALLEL=1`); a per-model Modelfile `num_ctx` only when a model needs a *divergent* window.
- **Shipped sampling was the stock `temperature 1` set** (Qwen `temp 1 / top_k 20 / top_p 0.95 / pp 1.5`; Gemma `temp 1 / top_k 64 / top_p 0.95`) — wrong for instruct/tool-calling. The first fix, per-model `-tuned` Modelfiles (0.7/0.80/20), **regressed into canned replies and was reverted 2026-08-28**; the `-tuned` tags were deleted and each model's official sampling **baked into its own tag via an `ollama create` param-overlay** (single-owner params; `FROM` inherits the template/renderer/parser, so native tool-calling was untouched). The full sampling story: [README §2.6](README.md).
- **`OLLAMA_HOST`** stayed at the default **`127.0.0.1`** (secure); `0.0.0.0` only to deliberately expose ollama on the tailnet. `:11434` was never exposed.
- **Ops notes:** `install.sh` **re-enables the system service after each upgrade** — the `override.conf` drop-in and models persist; `ollama ps` confirms the GPU came back. `OLLAMA_GPU_OVERHEAD` reserves GPU headroom if the desktop is squeezed.

### The 8-step as-applied reproduction (ollama era)

Packages went through the Omarchy wrappers (command table: [README §1.5](README.md)); raw `pacman`/`yay` still work.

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

# 5. Config: create the owned drop-in holding the 6-variable override.conf above
#    (it survives install.sh re-runs), then reload:
sudo install -d /etc/systemd/system/ollama.service.d
sudoedit /etc/systemd/system/ollama.service.d/override.conf
sudo systemctl daemon-reload && sudo systemctl restart ollama

# 6. Models; 7. Clients; 8. Power: Balanced (85 W)
```

**Sanity checks:** `curl -s localhost:11434/api/version` · `cat /sys/class/drm/card1/device/mem_info_gtt_total` (~108 GB) · `free -h` (~121 GiB) · a loaded model shows **100% GPU** in `ollama ps` · `using device Vulkan0 (… RADV STRIX_HALO)` in the journal.

### The ollama-era DeviceLost fix — `num_batch=128`

Dense models lost the GPU past ~53k context (RADV `ErrorDeviceLost`; llama.cpp [#20515](https://github.com/ggml-org/llama.cpp/issues/20515)/[#21724](https://github.com/ggml-org/llama.cpp/issues/21724); reproduced via raw `curl`, below any client). The ollama-era fix: pin **`num_batch=128`** in a per-model Modelfile ([`modelfiles/qwen3.8.Modelfile`](modelfiles/qwen3.8.Modelfile)) → smaller submits stay under the kernel GPU-job watchdog. **Verified stable to 122k; ~10% slower prefill, no tg cost** (batch only affects prefill). `num_batch` isn't settable via `/v1`, so the Modelfile was the correct universal layer; re-apply after any `ollama pull`. Superseded by [PR #24872](https://github.com/ggml-org/llama.cpp/pull/24872) (UMA auto-disable) — the current record is [README §2.5](README.md).

### Version history

`0.31.2` (AUR-source, Jul 16) → `0.32.1` (Jul 21) → `0.32.8` (AUR-binary, Aug 11) → official `/usr/local` installer (Aug 12) → **`0.33.2`** (Aug 28 — the recurrent-layer cold-start fix) → removed 2026-09-02.

---

## 📍 Where it stands — port swap (2026-09-04)

*This entry states the state **as of that date**. The canonical current table (ports, units, providers) is the [README current-state box](README.md) — it supersedes every older port mention in this repo.*

**Service topology (renamed + ports swapped 2026-09-04):** qwen3.8 → `:8090` (`llama-qwen3.8.service` / pi provider `llama-qwen3.8`, default), qwen3.6 → `:8081` (`llama-qwen3.6.service` / pi provider `llama-qwen3.6`). Also: pi `contextWindow` raised to 262144 (matches server), `modelThinkingLevels` set (qwen3.8 medium / qwen3.6 minimal), `retry.provider.timeoutMs 3600000`.

Stable, native, **all-local**:

| Layer | State on 2026-09-04 |
|---|---|
| iGPU (llama.cpp/Vulkan — both on the AUR `llama.cpp-vulkan-bin` prebuilt, no longer built from source) | qwen3.8 (:8090, dense reasoner — vision, unbounded) + qwen3.6 (:8081, MoE driver — vision, `--reasoning-budget 2048`) serving pi/pi-web |
| Resident services | `whisper-server` (STT) + `sd-server` (FLUX image) |
| NPU | FastFlowLM `gemma4-it:e4b` (OpenWebUI chat) |
| OpenWebUI | 100% local — whisper STT · FLUX image · SearXNG search · browser TTS; **no ollama anywhere on the box** |
| Web-search caveat | SearXNG's scraping engines are IP-blocked → needs an API-key engine (Tavily/Serper) for durable results |

Config is reversible; nothing half-applied. The retired-OpenClaw [Action-items table](#-action-items) above is historical (that gateway is gone); the live loose thread is the stale `PI_REASONING_LEVEL=high` export.
