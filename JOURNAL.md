# 📜 Dev journal & postmortem — GMKtec EVO-X2 local-AI build

*The box arrived **2026-07-16 ~14:00**. This is the honest record of turning it into a local-AI host — what got built, what got torn down, and what it taught. This doc is the **archive**: history lands here and nothing leaves it. Current state lives elsewhere — [README.md](README.md) (the how/why guide + the canonical current-state box) · [BENCHMARKING.md](BENCHMARKING.md) (the measured results) · MIGRATION.md (the ollama→llama.cpp decision record) · OPENCLAW_SDLC.md (the retired gateway's portable playbook).*

---

## 🔄 The harness pivot (2026-08-31) — OpenClaw retired

> **⚡ Update 2026-08-31.** The OpenClaw / SkaBot always-on WhatsApp agent (a recurring subject below) was **evaluated as a POC and removed** — too obtrusive and complex to operate on this box (config sprawled across ~6 stores, a persistent docs-vs-reality gap). The live agent harness is now **`pi` + `pi-web`** on **`llama.cpp` built from git master**, serving `qwen3.6` (:8090, MoE driver) + `qwen3.8` (:8081, dense reasoner); ollama backed OpenWebUI + fallback. *(That pre-swap topology was the THEN-current state — it was renamed + port-swapped on 2026-09-04, and the engine moved off git master on 2026-09-03: see the timeline. The current table is the [README current-state box](README.md).)*
>
> The OpenClaw run **seeded `OpsBit`** — a WIP autonomous ops & observability assistant. The payoff was the lessons: *observe-the-agent-itself* (the whole debug arc needed raw-stream capture + sqlite spelunking to see what the agent did), hard/robust runaway guards, context-as-a-resource, model-tier = tool-calling ability, scoped tool surfaces, single-source observable state.
>
> The POC's portable SDLC playbook (HITL gates, skills, sandboxing) was distilled into OPENCLAW_SDLC.md; the serving-layer decision record is MIGRATION.md. Everything below stands as the honest record of that arc.

---

## 📜 Postmortem (the short, honest version)

### 🎯 The goal

Make one Strix Halo mini-PC (Ryzen AI Max+ 395, 128 GB unified, ~212 GB/s, one iGPU + an XDNA2 NPU) a self-contained AI host — local LLMs (ollama/Vulkan), an always-on agent (OpenClaw/SkaBot on WhatsApp), a terminal agent (pi), speech-to-text, and image generation — no cloud dependency.

### ✅ What went right

- **The one rule held all the way down.** `tg ≈ 212 GB/s ÷ active-bytes-per-token` predicted every speed outcome — MoE fast, dense slow, and it even explained why *big context* is slow (KV is bandwidth too). Every model and config decision traced back to it. (The rule itself: [README — the one rule](README.md).)
- **Measured, didn't assume.** The wins that stuck were the ones we put on a scale: Vulkan-beats-ROCm (+8.5/+13%, rocm-experiment/), KV-f16 (the "q8 is 40% faster" claim was just wrong — [BENCHMARKING.md](BENCHMARKING.md)), tokens/sec ≠ tasks/sec, and the base-context trim (9.3k→7.8k). RAG (corroborated web research) repeatedly caught confident-but-wrong reasoning before it became a config.
- **Every experiment was reversible.** The ROCm and swa-full detours live on as tear-down-able scripts, not scars (rocm-experiment/ · gemma4-swa/). Nothing important was ever one command from unrecoverable.
- **We landed clean.** qwen3.6 as a fast, reliable driver; a trimmed roster; a stall-proof "smart consultant" reasoner; ollama on the version that fixes the cold-start; ~50 GB reclaimed.

### ❌ What went wrong — one root cause, three hats

The failures below were the *assistant's* implementation calls; the operator's instincts were consistently the **course-corrections** (see the meta-lesson). What matters for prevention isn't whose they were — self-blame ("I overcomplicated") isn't a control you can rely on — it's that **three of the five share a single root cause: building before running the cheap test that would have falsified the premise.** So the fix is one guardrail, not three apologies:

| # | Failure | What happened |
|---|---------|---------------|
| 1 | **The swa-full container — a day on a false premise** | "Knew" ollama couldn't reuse gemma4's SWA cache and built a whole external llama-server around it. One direct measurement — ollama warm-caching a follow-up in 1.3 s — proved the premise wrong. (gemma4-swa/) |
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

> ↪ **Two of these have live successors, recorded 2026-09-25.** **#1 (falsification gate)** is now routine practice: `bench/ggufcheck.py` reads a GGUF's tensor dtypes over an HTTP **Range** request, turning "download 66 GB and find out" into a pre-flight — it is what disqualified `Qwen3.8-Flash-Next-GSQ-RCO` before a byte was pulled; and the capture-proxy rig ([lesson 16](BENCHMARKING.md)) killed a confident premise in one diff. **#6 (config under git instead of `.bak`)** is **done** for the current stack — fourteen `.bak-*` files deleted, the six live files tracked in `configs/` with `sync.sh`. #2–#5 died with the gateway they targeted; the security shape of #4 survives as the standing rule that **uncensored/abliterated models are barred from an `exec`-capable agent seat**.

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
    Sep 21-23 : qwen3.8-flash-next trial (:8091) : docker.service re-enabled : 3-model roster benchmark - flash-next takes the default seat : --load-mode mmap fix - swap gone, native 262k ctx restored
    Sep 25 : 3 units -> 1 llama-router (:8100) : gemma4-26b dropped, muse-glimmer back : speculative decoding rejected x3 : omp uninstalled
           : FLM trimmed 7 models -> 1 : configs/ tracked in git, 14 .bak files purged
           : flash-next retired + weights deleted (+90 GB) : tiel-coder arrives, wins head-to-head, default -> tiel-coder
           : opencode mothballed - pi is the sole harness again : 2 harness-side KV-cache killers found by wire capture : ~120 GB reclaimed
    Sep 28 : qwen-code dropped : opencode brought back with the full 9-model roster
    Sep 29 : FLM 1.0.4 -> 1.0.6 : 20-model NPU fleet sweep - gemma4-it:e2b keeps the seat : embeddings co-resident on the NPU (--embed 1)
           : omp reinstalled and mirrored to opencode - two secondary harnesses : pi drops the flm provider : vision wired, --asr 1 rejected
           : omp configs tracked in configs/ (12 files) : bias audit written into the sweep's own README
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

Both big experiments landed here `[backups bak-rocm-wire 02:43, bak-swa-wire 04:20; memory rocm-vs-vulkan 02:45, gemma4-swa 15:48]`. ROCm re-evaluated cleanly — Vulkan still wins the all-MoE roster (+8.5% pp / +13% tg), kept reversible (rocm-experiment/). The SWA container chased a "snail on OpenClaw" into a false premise (ollama caches fine) and was retired (gemma4-swa/); real culprits were compaction thrash + context ballooning.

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

For most of this project the two `llama-server` instances ran a hand-built git-master tree at `~/.local/opt/llamacpp-vulkan` (Vulkan/RADV). The *reason* for building from source was concrete: the RADV device-lost crash at ~53–62k context (the long-session killer) was believed fixed only in git master (PR #24872, UMA auto-disable) before any package carried it. By now that fix is in every current prebuilt, so the source build had outlived its purpose. *(⚠️ Corrected 2026-09-27: #24872 did **not** actually fix the device-lost crash — it still reproduces on b11103. The migration rationale stands; the "fixed" claim does not. Root cause and real fix: [README §2.5](README.md).)*

Migrated both units to the AUR **`llama.cpp-vulkan-bin`** (`b10453`, `/usr/bin/llama-server`, self-contained rpath libs — dropped the custom `LD_LIBRARY_PATH`/WorkingDirectory, kept **all** model-tuning flags). Done with discipline:

1. **Install first** (additive).
2. **Validate on the crash-prone canary** — packaged qwen3.8 prefilled **64,326 tokens clean** straight through the old crash zone (zero device-lost) with decode **9.9 t/s = parity**, and a real pi session came back clean (provider llama-cpp-reasoner→:8081, thinking medium, 12/12 turns reasoned, 0 tool errors, 0 blank-bubble, warm to 37.7k ctx).
3. **Only then** migrated qwen3.6 — **one server at a time, never both down.**

Official `extra/llama-cpp` is CPU-only 0.2.0 (no Vulkan) → the AUR Vulkan prebuilt is the maintained path. Deliberately **not** `IgnorePkg`-pinned (updates flow via `yay -Syu`; re-verify after each). Rollback was dropped and the **source tree removed** (713 MB reclaimed) once the AUR runtime was proven. Router-server mode (`--models-dir/-preset/-max`, now in-build) was evaluated and rejected: it collapses the two independent-lifecycle units into one process/one-fate, breaking the "never restart both at once / never mid-session" safety that the two-unit design exists to protect (reaffirms the llama-swap-not-adopted call in MIGRATION.md; the transferable lesson: [BENCHMARKING.md](BENCHMARKING.md)).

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

### The full sweep, and four things the docs had wrong (2026-09-27/28)

Benchmarked every roster model across four context depths, five thinking levels and a
real-prose corpus, then deduped on the results. Roster 15 → **9**, ~130 GB reclaimed.
Data, scripts and 25 findings: [`bench/2026-09-27-local-model-sweep/`](bench/2026-09-27-local-model-sweep/).

**DeviceLost was never a context limit.** It is the **amdgpu compute-queue watchdog** —
`lockup_timeout`, 2000 ms by default — killing any dispatch that overruns it
(`ring comp_1.1.1 timeout`, then a MODE2 GPU reset). 63 timeouts + 2 resets on one dense
Q4 run. Depth matters only because deeper prefill makes each dispatch slower, which is
why the "~53k" threshold never reproduced consistently. Fixed with
`amdgpu.lockup_timeout=2000,20000,2000,2000` on the kernel cmdline: `gemma4-dense-q5`
then reached **124,928 tokens, `truncated=0`, zero ring timeouts**, having died at
~92,160 before. `ubatch 512` fixes the sparse case but not the dense one — keep both.

**Four claims in these docs were falsified by the data and have been corrected in place:**
PR #24872 did *not* fix DeviceLost (it still reproduces on b11103, and the entry read
"🟢 live" — which would have justified removing the load-bearing ubatch pins);
"speculative decoding rejected, all three variants" tested only qwen3 heads, while
gemma4's *standalone* MTP heads win (dense **1.67× flat across depth**); the agentic
scorer mis-scored **26% of cells** across six fault classes, 10 of 11 corrections being
undercounts (`qwen3.6` was recorded 24/28, is really 28/28); and `laguna-xs`, dropped
2026-08-13, scores **28/28 at all five thinking levels** under llama.cpp.

**Two models earn warnings rather than trust.** `gpt-oss` is the fastest model measured
at every depth *and* fabricated a complete hardware inventory in 1 run of 5 — one host's
CPU copied into six others, every core count invented, while printing "UNKNOWN used when
data missing". Barred from an exec seat. `mistral-small4` returns HTTP 500 on
`--thinking low|medium` (its own chat template rejects the value) and scores 0/28 at
`off`; it costs 61% of GTT and loses every cell to a model 5.7× smaller.

**The thinking axis works on exactly one model of seven.** `reasoning_effort` is
delivered correctly end-to-end — proven when mistral's template *validated* it and
raised — but a measured noise floor (3.7–10.2× within-level spread) swallows every
apparent effect except `gpt-oss`'s 287× range. Chat templates do not predict which
models respond.

**Operational.** After a live empty-answer turn (7,263 thinking chars, `truncated=0`, no
text and no tool call — invisible under `hideThinkingBlock`), every model got a
`reasoning-budget` backstop; only `qwen3.6` had one, and `tiel-coder`, the default, did
not. Config comments were stripped to the
[rationale archive](bench/2026-09-27-local-model-sweep/models.ini-rationale.md),
pi model names normalised, and `/etc/default/limine` brought under `configs/` so git is
its only backup.

### Same day — the harness seat changes hands, and three things the box never wrote down

**`qwen-code` dropped, `opencode` back as the alternative.** `qwen-code` had held the
"robust alternative" label since the 2026-09-23 head-to-head on the strength of one clean
matrix — but it was never adopted, never configured against the nine-model roster, and its
own result showed no edge outside Qwen weights. It was dropped. **`opencode`, mothballed
2026-09-25, took the seat instead**: slower and more ceremonious than pi — bigger system
prompt, a duplicated skill scan that costs real prefill — and robust for exactly that
reason. Its provider block was resynced to all nine router models with `small_model`
deliberately left on the NPU, since the router is `--models-max 1` evict-before-load and a
router-based `small_model` would destroy the main model's KV cache on every title request.
pi remains the daily driver; the costs recorded in README §3.6 are now accepted rather
than disqualifying.

**Three undocumented facts, found while updating the docs and verified on the box:**

- **The kernel is not stock Arch.** `linux-omarchy 7.2.5-3` (built 09-14, installed
  **2026-09-19 11:56**) is what boots, with stock `linux 7.2.3.arch1-3` still installed as
  the fallback and limine's `BOOT_ORDER` choosing between them. Every sweep measurement and
  the whole DeviceLost root-cause were taken on the Omarchy build — which is now stated
  where it belongs (README §1.6) instead of being silently assumed.
- **SearXNG serves pi, not just OpenWebUI.** pi's `web_search` is a hand-written 59-line
  extension (`~/.pi/agent/extensions/searxng-web-search.ts`) pointed at the same
  `127.0.0.1:8888` container, deliberately *not* registering `web_fetch` so `pi-smart-fetch`
  keeps page extraction. It is load-bearing and was not in git; it is now tracked and in
  `sync.sh`.
- **The documented zram size was wrong.** `/etc/systemd/zram-generator.conf` says
  `zram-size = 16384`, but `/usr/lib/systemd/zram-generator.conf.d/90-omarchy.conf`
  overrides it with `zram-size = ram` — live zram0 is **121.5 GiB** at priority 100, over a
  62.4 GiB disk swapfile at priority 0 that `resume=` hibernates to. Read `zramctl`, not the
  config file.

**The one rule survived the sweep, with three amendments** (README): it over-predicts MoE
by 1.4–1.9× (routing, attention and shared layers are read regardless of which experts
fire), its denominator grows with depth (KV is bandwidth too — which is *why* the quant
penalty shrinks as context grows), and speculative decoding is a genuine escape hatch
because the denominator is bytes per *forward pass* — but only on dense, where there is no
expert scatter to cancel the amortisation. For dense models it is now near-exact rather
than approximate: 102% and 110% of the models' own file sizes.


### 2026-09-29 — the NPU seat moves down a size, and a checker that lied

The brief was *"change the default flm model loaded to the fastest from the available
ones."* Taken literally that is `qwen3:0.6b` — **59.44 tok/s** against the incumbent
`gemma4-it:e4b`'s **10.94**, at 0.44 GiB of RAM against 3.96. It is also the wrong answer,
and this repo already contained the reason: `llama3.2:1b` is smaller *and* faster than
`e4b` and scored **3/6 broken** on opencode's real title prompt (2026-09-25). Speed is
only half the criterion for a model whose entire job is one bounded text task.

So all four installed candidates were measured on both axes — throughput in an isolated
`flm serve` with the service stopped and the NPU held exclusively, then the 6-case title
gate. **`gemma4-it:e2b` won: 6/6 three runs out of three, 19.53 tok/s, 3.18 GiB** — same
quality as `e4b` at **1.79×** the speed and 0.78 GiB less RAM. The full table is in
[README §4](README.md). Applied to all three consumers: `flm.service`, OpenWebUI
(`ui.default_models`, `ui.default_pinned_models`, `ui.model_order_list` in `webui.db`,
container restarted) and opencode's `small_model` — plus pi's own `flm` entry, which the
2026-09-28 wiring pass had pointed at the old tag.

**The finding worth keeping is about the checker, not the models.** The automated gate
scored `qwen3.5:0.8b` at **5/6**. It tested single-line, length, markup leakage and
keyword retention — every *structural* rule in the prompt — and happily passed
`"hey"` → *"Greetings! How can I help you today?"* as a title. That output violates the
prompt's `NEVER respond to questions, just generate a title`, which no structural check
catches, and read as titles the model is **3/6**. `qwen3:0.6b`'s failures were structural
(it quote-wraps, it echoes the input verbatim) and the checker did catch those. **A gate
whose rules are semantic has to be read, not just parsed** — automation can only score the
half of the spec that is syntax, and the half it cannot score is the half that decides
whether a small model is usable.

**Then the swap turned up two things the docs had wrong.** A live pi session on the new
model showed the assistant writing its reasoning out as visible prose, prefixed with a bare
`thought` and terminated by a stray `<channel|>`. Gemma4's reasoning channel uses an
**asymmetric delimiter pair** — `<|channel>thought\n` open, `\n<channel|>` close — and
neither is a tokenizer token; they are plain text the chat template emits. Probed directly
against `:52625`, **FLM parses them correctly with `stream:false` and unreliably with
`stream:true`**: four non-streaming configurations came back clean, and the streaming path
reproduced the session byte-for-byte, with `reasoning_content` **empty** on the hop after a
tool result. The splitter handles at most the *first* thought channel per completion, so it
only bites when a model reasons, calls a tool, then reasons again. `e4b` is affected too and
worse, so this predates the swap; the 6-case title gate re-run over the streaming path leaked
**0/6**, so the NPU's actual jobs are untouched.

That session also settles a claim this repo had asserted twice: `gemma4-it:e2b`, handed pi's
full tool catalogue, **emitted a well-formed `read` tool call**, consumed the result and
reported all nine `~/.ssh/config` hosts correctly. *"Neither NPU model emitted a single tool
call"* does not reproduce — and given the leak, some of what read as **abdication** on
2026-09-25 was plausibly reasoning rendered as prose, which looks exactly like a model
narrating a plan instead of acting.

**And the per-turn token counts were not what they looked like.** pi showed `input: 8360 →
54 → 606` across three turns. That is not dropped history: a strictly *longer* second prompt
reported **18** tokens against the first's **2722**, while a *changed* system prompt of the
same length reported the full **2719**. **FLM does ordinary prefix caching and reports only
the uncached delta**, leaving `prompt_tokens_details` null so nothing populates `cacheRead`.
README §4's *"every FLM turn is a cold prefill … because it hot-swaps per request"* was wrong
on both halves, and pi's cumulative input for an flm session is badly under-counted.

**One operational trap, found the hard way.** Setting `ui.default_models` did not put the new
model in OpenWebUI's picker. OpenWebUI keeps a **per-model `is_active` flag in the `model`
table**, and only the old tag had it; the default is not the gate. The fallback tag is now
held at `is_active=0` deliberately, so a stray selection cannot trigger a hot-swap that never
frees.

---

### 2026-09-29 — the 12B agentic candidate, and the sampling preset that faked a broken model

`gemma-4-12B-it-agentic-v2` was evaluated for the agentic seat at both `Q4_K_M` and `Q8_0`
(12.67 GB — no quant below Q4 was considered). It looked like a broken checkpoint for most
of a day, and it was not.

The early evidence was damning and consistent. Q4 on the 28-point seven-machine gate ran
**one turn of 14,871 tokens and was still going at 46 minutes**; killed and retried at
`thinking=low` it died at the 600 s cap. Q8 converged at 747 s but scored **0/28** with
**14 of 18 tool calls returning shell syntax errors**. The 122k depth cell produced word
salad. The emitted bash decayed identically in all three runs — the first two calls clean,
then `mkdir -p /tmp/sys;$for h`, `. /tmp/p.sch`, `doecho`, `uptime —cmd`,
`sed nr_cores=>cores`, `awk '$4===7 {print $6}` — ending with a hostname list that reads
`mbpmbp mbp anski rMB`. Characters merging and dropping, worsening with length, present in
**Q8 as well as Q4**: that is the signature of a bad GGUF conversion, and quantisation
damage was ruled out by the Q8 showing it too.

**The control took two minutes and inverted the conclusion.** Same model, same prompt, one
variable. At the roster preset `temp 1.0 / top_p 0.95 / top_k 64` the generated script
failed `bash -n` **0/3**. At `temp 0.3 / top_k 20` it passed **3/3**; greedy **3/3**;
`temp 0.6 / top_k 20` **2/3**. Greedy produced a clean, competent script in 328 tokens;
temperature 1.0 produced `getconf fewerp` and `uname nproc`. The model's mode is fine and
its distribution tail is garbage, so per-token error probability compounds and the damage
grows with generation length — which is exactly why it presented as depth-dependent
corruption. Gemma's official 1.0/0.95/64 runs `gemma4-dense-mtp` and `gemma4-moe-mtp`
without this, so it is the fine-tune, not the family.

**The rescue was real and insufficient.** Re-run at `temp 0.3 / top_k 20`, Q8 went from
747 s to **209 s**, from 18 tool calls to 6, from 14 hard failures to 1, and produced a
report where before there was none. Q4 did not recover — it stopped corrupting and started
**looping**, emitting the same command byte-for-byte 39 times before the 1200 s cap. Low
temperature removed the diversity it needed to escape a failing command. The candidate fails
at both ends of the sampling range at Q4, and at Q8 it finishes without doing the work.

**And the 8/28 it scored was the second checker to lie in one session.** The model never
gathered a byte: all six `bash` calls put `$(…)` inside single quotes, so every substitution
ran on the local host and no remote output ever returned — after which it wrote the table
anyway, giving an i7-4870HQ an `Apple M1 Pro`, this box a `Threadripper PRO 7995WX` instead
of its Ryzen AI Max+ 395, and all seven rows the same kernel string. The points came from
`bench/agentic.py`: `re.findall(r'\d+', row)` pooled every number in the row, so the kernel
`6.12.107+deb13-amd64` fed 6, 12, 107, 13 and 64 into a RAM check with a ±1 tolerance, and
`osver in row` was a substring test that `deb13` satisfied for both "debian" and "13".
Numbers now come only from cells that are a bare count, and the OS version is matched
`\b…\b` inside the cell that names the OS. Rescoring is the point of the fix: `qwen3.6`
**28/28** and `tiel-coder` **28/28** unchanged, the 12B down to **5/28** — and that 5 is
still coincidence, because it wrote the same digit into the cores and RAM columns and
collected wherever it landed.

**Two depth probes closed the last threads.** At 121,275 tokens the 12B still degenerates at
`temp 0.3` — *"the Gatenberg conclusion"*, `qweN3.7`, and a bare `<channel|>` leaking into
the content — so depth-dependent decay is **not** only the preset. The control matters more:
`qwen3.8` at 118,022 tokens on the **same repeated-corpus filler** came back fully lucid and
context-aware, which clears `speedprobe3`'s deep cells of manufacturing the degeneracy they
report. One metric did not survive: `uniq_lines = 4` was cited as evidence of word salad and
means nothing at `gen_n = 128` — both models score it, including the coherent one. The word
salad was real, but the sample text showed it and the metric did not.

**Verdict: rejected.** `tiel-coder` holds the seat — 28/28, 6 tool calls, 73 s, against a
candidate whose best configuration needs 209 s to produce a fabricated table. What the
candidate bought was three lessons ([20 and 21](BENCHMARKING.md), plus a correction to 19):
sweep temperature before declaring a checkpoint broken; give a benchmark's scorer its own
regression suite; and a backstop named for one channel guards one channel.

Two side notes. `flm serve` cannot share the NPU with `flm.service`: a second process gets
`DRM_IOCTL_AMDXDNA_CREATE_HWCTX IOCTL failed (err=-22)` — the first three-quarters of a
bake-off run silently produced `'choices'` errors for exactly this reason before the
service was stopped. And the two rejected candidates were uninstalled afterwards, so FLM
is back to two installed models (`e2b` served, `e4b` retained unserved as the fallback)
rather than the "exactly one" the docs had claimed since 2026-09-25.

### The ollama-era DeviceLost fix — `num_batch=128`

Dense models lost the GPU past ~53k context (RADV `ErrorDeviceLost`; llama.cpp [#20515](https://github.com/ggml-org/llama.cpp/issues/20515)/[#21724](https://github.com/ggml-org/llama.cpp/issues/21724); reproduced via raw `curl`, below any client). The ollama-era fix: pin **`num_batch=128`** in a per-model Modelfile → smaller submits stay under the kernel GPU-job watchdog. **Verified stable to 122k; ~10% slower prefill, no tg cost** (batch only affects prefill). `num_batch` isn't settable via `/v1`, so the Modelfile was the correct universal layer; re-apply after any `ollama pull`. Once recorded as superseded by [PR #24872](https://github.com/ggml-org/llama.cpp/pull/24872) (UMA auto-disable) — **that was wrong**: the crash still reproduces on b11103, which postdates the PR (measured 2026-09-27). Root cause is the **amdgpu compute-queue watchdog** (`lockup_timeout`, default 2000 ms), a *dispatch-duration* limit rather than the "~53k context" threshold this entry assumed. Current fix: `amdgpu.lockup_timeout=2000,20000,2000,2000` plus `ubatch 512` pins — the current record is [README §2.5](README.md).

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

---

## 🥇 Sep 21–23 — qwen3.8-flash-next joins, then takes the default seat (2026-09-23)

*The state below supersedes the 2026-09-04 entry above. Canonical current table: the [README current-state box](README.md); the measured tables: [BENCHMARKING.md](BENCHMARKING.md).*

**Sep 21–22 — the trial.** `unsloth/Qwen3.8-Flash-Next-GGUF` at **`UD-IQ4_XS`** (**87.3 GiB** of weights across 3 shards + a 0.8 GiB F16 mmproj = **88.1 GiB / 93.7 GB** on disk) landed in `~/Models/qwen3.8-flash-next/` and got a third unit, `llama-qwen3.8-flash-next.service` on **`:8091`** (the port the retired SWA experiment used to hold), at **`-c 65536`** — the largest window its weights leave room for. The [ranked table](BENCHMARKING.md) had previously listed this model as 🔵 *researched-only* with a `⚠ >105 GB budget` warning against the **Q4_K_M** (119.6 GB) quant; the smaller UD-IQ4_XS is what made it fit at all. An earlier attempt had failed outright — the journal for the unit still carries `unknown model architecture: 'qwen4exp'` from **Sep 22 17:44**, before the `llama.cpp-vulkan-bin` update to **b11103** that added the arch.

**Sep 22 — promoted on vibes, which is worth recording as such.** On qualitative use alone ("responsive and fast… the lowered context window didn't bite… kept us in the smart-zone") it was made pi's `defaultModel`/`defaultProvider`. **That is action item #1 — the falsification gate — run backwards:** the config change shipped *before* the cheap test that could have killed it. It happened to survive the test (below), but the ordering was luck, not process. The honest lesson is the same one the postmortem already draws: the gate is only a control if it runs *first*.

**Also Sep 22–23 — SearXNG was down for an unrelated reason.** `web_search` had been failing because **`docker.service` was `disabled`/`inactive`**, so no containers were running at all; `systemctl enable --now docker.service` brought `searxng` and `open-webui` straight back on their own restart policies (no compose file or new unit needed). A detour investigating **DuckDuckGo's HTML endpoint** as a SearXNG replacement was rejected on evidence: it returns `200` with real results occasionally but `202` + an anomaly/CAPTCHA page under any sustained use — confirmed **independent of GET vs POST** and of request spacing (single, 12s-spaced, and burst patterns all blocked). The one hand-tested `curl` that worked was a fluke landing in a gap, not a method. SearXNG's single-working-leg `google cse` dependency therefore stands unchanged ([memory `searxng-web-search-config`](README.md)).

### Sep 23 — the three-model roster benchmark

All three models measured in one pass on three instruments — throughput, auto-scored intelligence probes, and the seven-machine agentic task — **one model resident at a time** (they don't co-fit), with `sd-server` stopped so nothing else held memory. Full tables, method and caveats: [BENCHMARKING.md — the three-model roster benchmark](BENCHMARKING.md). The outcome:

| | quant | GGUF | probes | agentic wall | calls | errs | accuracy | tg | resident |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **qwen3.8-flash-next** | `UD-IQ4_XS` | 88.1 GiB | **32/32** | **1m08s** | **4** | **0** | **28/28** | 26.3 | ~90.5 GiB |
| qwen3.6 | `UD-Q4_K_M` | 21.5 GiB | 31/32 | 1m21s | 15 | 2 | 28/28 | **60.0** | ~27.8 GiB |
| qwen3.8 | `UD-Q4_K_M` | 16.2 GiB | 30/32 | 3m47s | 6 | 1 | 27/28 | 12.8 | ~31.4 GiB |

**The verdict held: flash-next earns the default seat**, and the roster re-sorted into three non-overlapping jobs — flash-next *agentic*, qwen3.6 *throughput*, qwen3.8 *deep context in a small footprint*. Four things came out of it worth keeping:

- **A 100% tie is a broken instrument, not a result.** Round 1 of the probes came back **16/16 for all three**. A second, harder round had to be built (aliasing semantics, a five-way constraint puzzle, 65k-token multi-hop retrieval + arithmetic, a 16-step state simulation, strict output format) before anything separated them — and it then did (32/31/30). Recorded as [operator lesson 9](BENCHMARKING.md).
- **The separator was string manipulation, not reasoning.** All three solved every reasoning-shaped probe. The only reproducible failure was reversing the word "ALPHA": qwen3.8 got it wrong **twice, two different ways** (`APLHA`, `AHPAL`). Reported as what it is rather than inflated into an intelligence gap.
- **"tokens/sec ≠ tasks/sec" reproduced in the mirror direction.** The original lesson came from Laguna-XS being the fastest generator and the worst agent. Here flash-next decodes **2.3× slower** than qwen3.6 and still wins the wall clock, on a quarter the tool calls and 4.2× fewer output tokens. qwen3.6 wins `eff tok/s` by 4.6× *and loses the task* — which is why that metric is not the one to rank on.
- **The `calc` overshoot is MoE-only.** Measured against the one rule: dense qwen3.8 hits **90%** of its `212 ÷ active-bytes` ceiling; the two MoEs reach only **41–47%**. The ranked table's blanket "overshoots ~2×" footnote was corrected accordingly.

### The cost of the default: no headroom

flash-next is **~90.5 GiB resident — 62.5 GiB in GTT plus ~28 GiB host-side** (llama.cpp's auto-fit declines to place it all on-device). On unified memory that split is almost free — both halves are the same LPDDR5X at ~212 GB/s, which is why it still decodes at its predicted rate — but it leaves only **1–3 GB of 121 GB**. The live consequence was found at the start of the benchmark: with `sd-server` (~22 GB) also up, **28.5 GB of the model had been pushed into NVMe swap**. So the standing rule is now **one big thing at a time**: flash-next and the FLUX image server cannot both be hot, and only flash-next's unit is `enabled` at boot ([operator lesson 10](BENCHMARKING.md)).

### The headroom problem solved — it was `--load-mode none` (same day)

The "no headroom" conclusion above was **half wrong**, and a live `pi` session caught it: aborted tool calls and turns that appeared to stop dead. The session log plus the server journal told the real story — `llama-server` sat at **`VmSwap` 36.1 GiB with `VmRSS` 0.0**, `MemAvailable` **0.0 GiB**, decode down to **17.4 t/s**; the `/proc`-walking diagnostics the model was running blew `pi`'s bash timeout (*"Command aborted"*), and one turn generated **2,355 tokens over 135 s** while `ss` showed **no client connected** — `pi` had already given up. Nothing was wrong with the model.

The cause was the unit's **`--load-mode none`**, which disables mmap and reads the weights into **anonymous** memory — the only kind the kernel must write to swap rather than simply drop. Switching to **`--load-mode mmap`** (drop-in, with `sd-server` hot throughout):

| | `--load-mode none` | `--load-mode mmap` |
|---|---:|---:|
| MemAvailable | 0.0 GiB | **26.6 GiB** |
| llama-server swap | 36.1 GiB | **0.0 GiB** |
| decode under load | 17.4 t/s, falling | **23.5 t/s, stable** |

The reclaimed headroom then paid for the model's **native `-c 262144`** window (up from a cramped 65536; GTT 69.5 GiB, ~27 GiB still free, prefill 322 t/s at 21k) — so `pi`'s `contextWindow` was raised to match, and the compaction-then-cold-reprefill stalls go away with it. **flash-next and the FLUX image server can both be hot after all.** Transferable form: [operator lesson 11](BENCHMARKING.md).

**Four hypotheses died on the way — worth recording, because the falsification gate worked this time.** (1) *"`pi` isn't sending `reasoning_effort`, so the template defaults to `xhigh`"* — a logging proxy showed it sends `"medium"` on every request. (2) *"cap thinking with `--reasoning-budget 2048`"* and (3) *"disable reasoning-preserve"* — the operator pushed back asking whether those fought the model's own guidance, and they do: Qwen3.8-Flash-Next **deliberately** preserves reasoning traces across history (a reversal of older Qwen3) and specifies a **262,144-token** reasoning budget, warning that cutting reasoning *raises* latency through retries; the sanctioned lever is the soft `reasoning_effort`, already set correctly. (4) *"42 GiB of GTT is going unused — auto-fit will take it on a quiet box"* — it claimed 62.7 GiB idle vs 62.1 GiB loaded. Identical. Three of the four were the assistant's; the one that survived contact came from reading the unit file, not from theorising.

*Still open:* all three units run `--temp 0.6`, but Qwen specifies **1.0** for thinking mode. Left alone deliberately — the probe suite scored **32/32 at 0.6**, so changing it on spec alone without an A/B is exactly the move [action item #1](#-action-items) exists to prevent.

---

## 🔀 Sep 25 — three units become one router; gemma and flash-next out, muse-glimmer and tiel-coder in; speculation closed; opencode mothballed

*Supersedes the Sep 21–23 entry above. Canonical current table: the [README current-state box](README.md); measured tables: [BENCHMARKING.md](BENCHMARKING.md); the live files themselves: `configs/`.*

**The consolidation.** The three per-model systemd units (`:8091` / `:8090` / `:8081`) were replaced by a single **`llama-router.service`** on **`:8100`** — one `llama-server` in router mode, `--models-preset models.ini --models-autoload --models-max 1 --jinja`. Each model is a section in `models.ini`, one flag for one flag against the old units, and the section name becomes the `--alias` a client asks for. `--models-max 1` **evicts before it loads**, which is what makes the arrangement safe: the roster totalled 149 GB of GGUF on a box with a **105.35 GiB** GTT cap, and never co-resided. *(By the end of the same day it was **78 GB** — see the flash-next retirement below — at which point the flag stopped being load-bearing and stayed only because one resident model is the predictable case.)* The practical win is that a model hop stopped being a `systemctl` dance — it is a `model` field in the request. It is still not free (eviction plus a cold KV), so the "pick before the session" rule survives intact.

**Roster churn.** `gemma4-26b` was dropped from the router entirely; `muse-glimmer` came back after its 2026-08-30 drop; the **default seat moved from `qwen3.8-flash-next` to `qwen3.6`** at thinking `minimal`. That reversed the 2026-09-23 promotion — not because the benchmark was wrong (flash-next really was the better agent per turn) but because at 91 GB it evicts the entire box and re-prefills cold on every hop, which a 22 GB model does not. ⚠️ **The seat moved once more before the day was out**, to `tiel-coder` — and that time on a measured head-to-head rather than a footprint argument. See below.

**The gemma degenerate loop — diagnosed, mitigated, never reproduced.** A `gemma4-26b` session stalled with zero output. The cause was concrete: one phrase repeated **621 times**, filling all 16,384 reasoning tokens. DRY sampling was applied as the mitigation — and then **21 clean reproduction attempts failed to trigger the fault again**, which means the fix is *unproven*, not *proven*. The model was retired rather than trusted, which is the honest resolution when you cannot re-run the failure. The weights were deleted the same day — 21 GB reclaimed, `~/Models` down to 147 GB across the four live models *(and to **78 GB** by the end of the day)*.

**`n-predict` is not a cap.** Measured directly: a client asking `max_tokens: 8000` is honoured against a server started with `--n-predict 4096`. Server-side `n-predict` is a *default*, not a ceiling. The real bound belongs in the client (`maxTokens` in pi, `limit.output` in opencode).

### Speculative decoding — three variants, all rejected

The most expensive thread of the day, and worth recording in full because the prediction was confidently wrong.

| variant | result |
|---|---|
| `draft-simple` (qwen3.6 as draft) | **3.9 t/s** against a 17–20 t/s baseline — **0.2×** |
| `ngram-simple` | ~10% slower than baseline |
| `draft-mtp` (unsloth's native MTP head) | **does not load on mainline llama.cpp** |

The root cause for the first two is **MoE expert scatter**: verifying N draft tokens in a single pass touches up to N×10 distinct experts, which cancels precisely the bandwidth amortisation speculation exists to buy. On a bandwidth-bound MoE box, *the one rule has no speculation escape hatch.*

The MTP attempt failed differently and more sharply. unsloth ship a **shared** MTP head that deliberately has no embedding table — it is meant to reuse the base model's — but mainline's draft loader loads `-md` as a standalone model and demands a full tensor set: `check_tensor_dims: tensor 'token_embd.weight' not found`, `llama_server: exiting due to model loading error`, instance exits 1, router answers **HTTP 500** to everything. Their README's caveat (*"Requires modified llama.cpp builds"*) was read beforehand and the risk was flagged beforehand; it landed anyway. ⚠️ **The blast radius is the lesson:** a bad `spec-draft-model` is not a tuning knob that degrades quality, it is a load-time hard failure that takes the model **offline**.

Three mistakes on the way, all mine:
- **`--model-draft` was set without `--spec-type`.** It defaults to `none`, so the draft model was a **silent no-op** — no warning, no counter, nothing. I misread the silence as the architecture rejecting the draft.
- **The predicted gain was 1.5–2×.** Measured 0.2×. The prediction came from transferring another model's published MTP acceptance rates (70–85%) onto this one — and the model isn't even the one I thought it was: it is `qwen3.8-flash-next` (arch `qwen4exp`), not Qwen3-Next. The operator corrected me.
- **flash-next's 7–20 t/s variance was attributed to expert paging.** Wrong. Filtering to turns with minimal new input showed a clean monotonic decline with KV depth.

The verdict now lives in `models.ini` as a comment block, so the next person to reach for it reads the measurements first.

### The NPU's job got smaller and much better defined

Two pi sessions settled what FLM's models can and cannot do. Handed pi's full tool catalogue on a real task, **neither emitted a single tool call** — and they failed in mirror images. `llama3.2:1b` **confabulated**: it narrated running an invented CLI (`fastfetch -machine -news`, `fastfetch http://www.google.com/papers/ …`), then fabricated six citations, three different spellings of "omarchy", a non-existent subreddit, and the conclusion that the machine is a smart speaker — contradicting itself inside a single answer. `gemma4-it:e4b` **abdicated**: it correctly identified that it needed `fastfetch` first, then asked *"Which command should I run first?"*, the question it had just answered, with `bash` sitting in its catalogue. One fills the void with fiction, the other hands it back; neither does the work.

So the `flm` provider was removed from pi entirely, and FLM kept exactly one bounded job: **opencode's session titles**, plus open-webui chat. *(Hours later opencode itself was mothballed, so the titles consumer went idle and open-webui chat is the live job that remains — the conclusion about bounded jobs stands, its best application is now vacant.)* Within that envelope it is genuinely good — `gemma4-it:e4b` scored **6/6 clean** against opencode's real title prompt (extracted from the binary) where `llama3.2:1b` scored 3/6, answering `"hey"` with an example copied verbatim from the prompt and leaking the whole `<examples>` block into another title. That last is the origin of the `<crITICAL>` / `<task>` titles seen earlier — not noise, the model echoing the prompt's own markup.

**Two measured FLM properties worth keeping:**
- **It never frees a swapped-out model.** 3.77 GiB serving gemma4 alone → **7.00 GiB** after `gemma4 → llama3.2:1b → gemma4`, all `RssAnon`, not reclaimable; only a service restart recovers it. With `small_model` pointed at a non-resident tag, *every session title* forces a swap and parks FLM at ~7 GiB permanently — double the stated 3.5 GB budget, to generate titles. Pointed at the resident tag it sits at **3.93 GiB**. This is why `small_model` is `flm/gemma4-it:e4b` and not something smaller.
- **Its tokenizer is expensive on agent prose.** Same 14,193-character system prompt: llama3.2 **4,948** tokens, gemma4 **7,882** — 59% more for identical bytes. And `cacheRead: 0` on every FLM request: it hot-swaps per request, so every turn is a cold prefill.

Installed FLM models went from seven to one (**8,850 MiB reclaimed**, 17.5 GB → 8.7 GB). ⚠️ FLM's `/v1/models` still advertises the entire **36-entry catalog** regardless of what is installed, and requesting an uninstalled tag **silently downloads it** — the real gate is each client's own allow-list.

### Housekeeping: omp gone, and configs under git instead of under `.bak`

**`omp` (oh-my-pi) was uninstalled** with no traces left (363 MB; sessions archived first).

And the config-versioning habit was ended. Fourteen files like `models.ini.bak-swafull-105448`, `opencode.json.bak-20260925-110717` and `settings.json.bak-20260925-122528` had accumulated *next to the live configs* — undated in any meaningful sense, unordered, and carrying no reason for any change. They were deleted and replaced by `configs/`: the six live files tracked in git, with `configs/sync.sh` to pull, `--check` for drift, `--restore` to push back. Git carries what a `.bak` never could — *why*. ⚠️ `pi` writes its last-used model and thinking level back into `settings.json`, so that one drifts on its own; `--check` will say so.

### Operator lessons from the day itself

- **Self-matching `pgrep`/`pkill` hit ~9 times** (exit 144), including four deadlocked wait-loops and one that killed my own shell mid-command. Bracketing the pattern (`[m]ultiturn.py`) is **not sufficient** when the unbracketed name also appears elsewhere on the same command line — a `nohup foo.py & until ! pgrep -f '[f]oo.py'` loop matches *itself*. Kill and wait by **PID**.
- **Benchmarking against the operator's live session busts their cache.** With `--parallel 1` there is one slot; test traffic evicts the working KV. Twice the operator had to point out that prefill had slowed to a crawl because of my probes. Read-only observation first, and never benchmark a slot someone is using.
- **A 31 MB / 1.5M-line tool result is a harness bug, not a model bug.** An opencode loop was first diagnosed as "reasoning bleeding into tool arguments." Wrong causally — the oversized tool output blew the context and the confabulation followed *downstream*. Bound tool output before blaming the model.

### `qwen3.8-flash-next` retired — and the reason it won on 09-23 was never the reason it was kept

The day's biggest reversal. flash-next had taken the default seat on 2026-09-23 on a genuinely good benchmark (32/32 probes, 4 tool calls, 0 errors), lost it to `qwen3.6` that morning on footprint grounds, and by evening was **deleted**.

The root cause was found first. Its **26.8 GiB `per_layer_token_embd.weight` (`iq4_nl`) has no Vulkan kernel** and is forced into a CPU buffer regardless of quant or total size — `-ot ...=Vulkan0` aborts with a core dump, and it is *not* a memory-budget problem (auto-fit logs "no changes needed" with 42 GiB of GTT headroom free). A placement A/B settled on `load-mode none` + `ctx-size 65536`: **GTT 60.7 GiB, RSS 27.3 GiB, `VmSwap` 0.00, 3–18 major faults, 26.5 t/s** — up from the 17–21 t/s it had been delivering.

Then the finding that ended it: **its clean-box speed on 2026-09-23 (26.3 t/s) already equalled its "fixed" speed (26.5).** The slowness was never the memory problem. Even a hypothetical upstream Vulkan kernel would leave 87.3 GiB of weights against a 105.35 GiB cap. The operator's word for it — *"fragile"* — was the accurate one, and my own framing ("parts of it are read from NVMe every time") was **over-diagnosed**: a clean measurement showed IDLE 0 faults and GENERATE 18 faults / 17 MiB at 25.8 t/s. It is pressure-dependent fragility, not a permanent round-trip. Removed from every config, then **weights deleted: +90 GB**.

Counting the day: flash-next 90 GB + `gemma4-26b-q5` 21 GB + 6 FLM models 8.85 GB + omp/`.bak` ~0.4 GB ≈ **120 GB reclaimed**, `~/Models` at **78 GB**, disk at **925 GB free**.

### `tiel-coder` arrives, wins the agentic seat, and takes the default

`peculiar-ragdoll/Tiel-Coder-35B-A3B` is an agentic-coding finetune of `ornith-ai/Ornith-1.5-35B-A3B` — the model that went **15/15 on this box's 2026-08-28 reliability gate** and was dropped only for redundancy against qwen3.6. Same MoE 35B-A3B class, same ~22 GB, so the head-to-head holds nearly every variable constant.

| model | tg | pp | R1 | R2 | probe tok | agentic wall | calls | errs | accuracy | resident |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **tiel-coder** | 57.9 | 790 | 15/16 | 13/16 | **646** | **01m13s** | **6** | **0** | 28/28 | **24.4 GiB** |
| **qwen3.6** | 60.0 | 900 | 16/16 | 14/16 | 2186 | 01m37s | 17 | 2 | 28/28 | 27.8 GiB |

The incumbent was **re-run the same day** rather than read off the shelf, and it reproduced its stored figures (R1 16/16 exactly; 17 calls vs 15 stored, 2 hard failures both times) — which is what makes the comparison legitimate. Tiel takes the agentic axis, qwen3.6 keeps the probes 30/32 to 28/32, and the single number behind both columns is **mean output per hard probe: 646 vs 2,186 — 3.4×**. qwen3.6 failed `H6_strict_format` on **both** runs (empty output after 2,074 and 796 tokens) where Tiel failed once; format adherence and well-formed tool calls look like the same faculty.

It then reproduced in the field on the identical LAN-discovery prompt: **tiel 122 s / 5 tool calls · qwen3.6 269 s / 18 · gemma4-26b 311 s / 14**, Tiel batching all eight hosts into one `ssh` loop, with **every** hardware claim grounded in the raw tool output across 10 hosts. `defaultModel` moved to **`tiel-coder`**.

⚠️ **I nearly wrote the opposite result.** Tiel first scored 24/28 and the draft said it had fabricated the local machine's data. It had not — it gathered *and* reported correctly. `score_report()` graded the first line containing the hostname, which on a well-formed report is the prose preamble. Fixed in `bench/agentic.py`; re-scored 28/28; the stored 09-23 results were re-scored with the fixed checker and did not move. **Check the instrument before you publish the verdict** — [BENCHMARKING lesson 15](BENCHMARKING.md).

### opencode mothballed — and two portable KV-cache findings on the way out

`opencode` had earned a second-harness seat on 2026-09-23. It was **put away on 2026-09-25**, returning the box to **pi alone, as originally planned**. Nothing was uninstalled: still mise-managed at 1.18.32, config still tracked, NPU `small_model` wiring still in place but idle. The reason is not a defect verdict — the box has one driver's worth of agentic work and two harnesses meant two config surfaces, two skill mechanisms and two sets of cache behaviour to reason about.

The investigation that preceded it produced the day's most portable results. A model *appeared* to be re-prefilling far more than its peers, so a **logging reverse proxy** was put between the harness and `:8100` to capture every `/v1/chat/completions` body. The first hypothesis — mine, stated confidently — was that the harness replayed the previous assistant turn differently. **A single byte-diff refuted it:** assistant turns replay identically, `reasoning_content` included. Two real mechanisms turned up instead, neither model-related:

- **(a) Plan mode migrates a `<system-reminder>` between messages.** The harness attaches a ~1,570-char reminder to the *current* user message, then strips it from that message next turn. A message in the **middle** of the conversation mutates, so everything after it re-prefills. Controlled A/B, same server process, same three turns, only the agent changed: **plan mode lost 445 then 5,376 tokens at the turn boundaries; build mode lost 1 and 1 — 100.0% retention.** Cost in the live session: **39,586 tokens ≈ 12% of model time**.
- **(b) A skill tree scanned from two roots, with the winner flipping per process.** `~/.claude/skills/{caveman,diagnose-crash,omarchy,ponytail,tmux}` are **symlinks into `~/.agents/skills/`**, so each skill is discovered twice and one resolved path is written into the system prompt — 10/7 in one run, 9/8 in the next. `.claude` and `.agents` are **both exactly 7 characters**, so the prompt stayed **21,209 chars** in both while its bytes differed at index 9,636. Result: `cache_read = 0`, whole conversation re-prefilled — two wipes of **62,426 and 108,698 tokens** in one session.

This also retroactively answers a question raised earlier in the week (do skill injections also invalidate the warm KV cache?) — with a yes and a mechanism. ⚠️ **Not fixed, deliberately:** the duplicate symlinks exist for another tool's benefit, and removing them was not mine to decide. Recorded as a known cost.

**Housekeeping:** the four proxy test sessions were deleted from opencode's SQLite DB (FK cascade verified — zero orphaned messages or parts), the capture proxy and headless server killed by PID, and `configs/opencode/opencode.json` restored to its pre-test provider list.

### The deep-context ceiling — watched live, same evening

`tiel-coder` had just taken the default seat on a benchmark run at ~20k context. A live pi session that evening (19:14–20:18, thinking **medium**, 16 user turns) showed what the gate cannot: **50 consecutive tool calls, zero errors, KV 8,677 → 75,608 with no prefix breaks** — and then, at **128k–146k**, a thirteen-minute collapse on a trivial task.

Asked to read tmux on the MacBook, it dropped the `ssh macbook` wrapper **eight times**, running a macOS path on the Linux box and reading `No such file or directory` as proof the remote binary was gone. The error named the host every time — GNU `timeout` doesn't exist on macOS — and was never read. Worse: at 20:01:49 it had a *fully successful* SSH result in hand (the binary, `-r-xr-xr-x … 1000784 bytes`, **and** `0: 5 windows (created Fri Sep 4 17:55:30 2026)`), then talked itself out of it and reported at 20:04:07 that *"there's no tmux binary on the macbook"*, inventing that the operator was mid-`brew uninstall`. Its "evidence" was three artifacts of the same unexamined cause — `/opt/homebrew/bin` missing from the non-interactive SSH `PATH` — including a `brew list … || echo "tmux NOT in brew list (uninstalled)"` fallback string it wrote itself and then read back as fact.

**The fault was mechanical, not epistemic.** After the operator corrected it, it re-proved the binary ran (`tmux 3.7c`, over SSH) and dropped the wrapper **again nine seconds later**. Every failure had one shape — assign a remote path to a local variable, then invoke it — and every call that put the command *inside* `ssh '…'` worked. It self-recovered one call later by moving the assignment inside the quotes, then ran seven clean calls and delivered an accurate, fully grounded report of five tmux windows. It also **asked before running `brew reinstall`** rather than doing it, which is the only reason none of this touched the MacBook.

⚠️ **Three things this changes.** (1) The agentic gate runs at ~20k and **structurally cannot see this** — a deep-context variant is needed. (2) **`isError` undercounts**: the model wrapped calls in its own `for i in $(seq 1 200)` loops, hiding five failures inside one result pi logged as success. (3) The day's real signature is **unsupported warrants** — across three unrelated tasks its *data* was near-flawless (ten hosts, four PR numbers, branch names, zero fabricated URLs) while its *justifications* were invented at a steady rate: "Sandy Bridge", "a DHCP node", "load >1 means swapping", "`brew list` shows uninstalled", "`capture-pane -P` returns empty" — none observed, each attached to a conclusion that was usually right. A benchmark that scores facts against ground truth gives that **28/28**. Lessons 17–18: [BENCHMARKING.md](BENCHMARKING.md).

⚠️ **Two analyst errors on the way, both the same shape as the scorer bug.** A "fabricated memory" accusation (the 5-window listing) was **wrong** — the listing was real, found by reading a search hit truncated at 300 characters. And a "more thinking → correct call" correlation reported as suggestive collapsed three data points later. *Read the full match, not the preview; n=12 is not a finding.*

---

### 2026-09-29 — the FLM fleet sweep: 20 models for one NPU seat

The question was which FLM model deserves the resident NPU seat. The answer is the one that
already had it, `gemma4-it:e2b` — but the sweep turned up four things worth more than the verdict.

**FLM was two releases behind.** The installed package was **1.0.4** (Sep 1); Arch `extra` had
**1.0.6-1** (built Sep 19). The local mirror is Omarchy's pinned stable snapshot, still dated
Sep 8, so `pacman -Sy` reported nothing to do. Installed the upstream package directly with
`pacman -U` — signature verified, mirrorlist untouched, `fastflowlm-1.0.4-1` kept in
`/var/cache/pacman/pkg` as the rollback. 1.0.6 adds three "flash" builds that need no new
weights, `tool_choice` in server mode, and a fix where truncated tool calls reported
`finish_reason: "tool_calls"` instead of `"length"` — which made 1.0.4 tool scores
incomparable, so the partial 1.0.4 sweep was discarded and everything re-run.

**The bigger gemma lost to its own smaller sibling on every axis.** `gemma4-it:12b` is the
slowest (6.83 tok/s), the largest (9.4 GB) *and* the lowest-scoring (28/30) of the three
gemma4 sizes. It also failed the tool round-trip — handed a tool result of `32` it answered
"8 CPU cores" — where `e2b`, `e4b` and `qwen3.6-moe` each passed 5/5 on repeat.

**Reasoning-tuned models are the wrong shape for a short-output seat.** Every one finished in
the bottom five. `nanbeige4.1:3b` burned **24,108 output tokens over 21 minutes to score
6/30**; `deepseek-r1-0528:8b` spent 26 minutes and 15,126 tokens for 13/30. `e2b` scored
29/30 on 2,393 tokens in 2.7 minutes. Caveat recorded in the run's README: the 600–1800 token
caps contributed, so the honest claim is about fitness for *this* seat, not model quality.

**Embeddings co-reside on the NPU for free.** `flm serve <chat> --embed 1` loads
`embed-gemma:300m` alongside the seat model with no swap and no eviction: chat decode measured
25.62 → 25.68 → 25.62 tok/s across an interleaved chat/embed/batch-8 sequence, RSS 3.64 →
3.67 GiB. Single embedding 0.177 s at 768 dims. Wired into `flm.service` (`--embed 1`) and
pointed OpenWebUI's RAG engine at it — free timing, since its `knowledge`/`document` tables
were empty, so no 384→768 dimension re-index was needed.

**omp earned a seat back — next to opencode, not next to pi.** It was uninstalled without
traces on 2026-09-25; it came back on 09-29 with a broken provider config and was rebuilt to
**mirror opencode exactly** — same nine router models, same sampling, same `openrouter/free`,
`smol = flm/gemma4-it:e2b` against opencode's `small_model`. The pecking order is now **one
driver (pi) and two slower secondary harnesses (opencode, omp)** with identical provider
surfaces, which is the point: a fallback you have to re-learn is not a fallback. pi dropped the
`flm` provider entirely (11 → 10 enabled models) — the driver should not be able to reach a
bounded-job model by accident, while the two harnesses whose small-model seat *is* that bounded
job keep it. OpenWebUI already had `gemma4-it:e2b` as its only `is_active` model.

⚠️ **One hour lost to a silent config format: `omp` reads `models.yml`, not `models.json`.**
The JSON is an authoring format that omp normalises into YAML on first read, then ignores.
Edits to the JSON alone do nothing — no warning, no error, no reload. Found by tracing which
files the process actually opened. Both files are now tracked in `configs/` so they cannot
drift apart, and all three omp configs joined `sync.sh` (MAP is 12 files now).

**Two field notes from omp's first day, both about attribution.** A session titled *"Review
Diataxis Commit Diff"* looked like a mis-title from a small model; it was not. `/ponytail-review`'s
first instruction is literally *"Review diffs for unnecessary complexity"* — the repo-wide skill
is `ponytail-audit`, and with a clean tree the model reached for `HEAD`. The control run
confirmed it: `/ponytail-audit`, same harness and model, audited the whole tree, accepted a
correction about a vendored skill and returned a clean verdict, titled by the NPU in 10 s.
Separately, a title that took **four minutes** through two flm attempts and two `tiel-coder`
fallbacks was an outage, not a slow model — the NPU was down for this very sweep. **Read the
skill before blaming the model; check the endpoint before blaming the latency.**

**Diagnosed in passing:** three `MessageAbortedError` aborts in a live opencode session were
caused by **omarchy theme switching**. `omarchy-theme-set` calls `omarchy-restart-opencode`,
which is `killall -SIGUSR2 opencode`; opencode's handler logs `disposing all instances` and
tears down in-flight streams before reloading config. Four dispose events in 3½ minutes, the
fourth matching the theme symlink mtime to the second.

Two new lessons in BENCHMARKING.md: **22** (a benchmark tuned against the incumbent crowns the
incumbent — this harness was, and the run's README carries an eight-point bias audit) and
**23** (FLM's "~390 tokens/s" flash claim is prefill at a 146-token prompt; decode is
unchanged and the advantage is gone by 882 tokens).

Full data, harness and bias audit: [`bench/2026-09-29-flm-fleet/`](bench/2026-09-29-flm-fleet/README.md).

---

### 2026-10-01 — the roster ranked on sixteen metrics, two chat-template bugs, and a default seat that moved twice

*Canonical current table: the [README current-state box](README.md). The run's own data, rubrics and limitations: [`bench/2026-10-01-roster-15-metric/`](bench/2026-10-01-roster-15-metric/RESULTS.md). The operator discipline it produced: [WORKING-WITH-SMALL-MODELS.md](WORKING-WITH-SMALL-MODELS.md).*

**The sweep.** Nine models, sixteen metrics, one harness, competition ranking so ties share a
rank. Mean rank orders the leaderboard:

| model | mean rank | n metrics |
|---|---:|---:|
| **tiel-coder** | **1.9** | 16 |
| qwen3.6 | 2.3 | 15 |
| qwen3.8 | 2.5 | 13 |
| gpt-oss | 2.9 | 16 |
| gemma4-moe-mtp | 3.1 | 16 |
| gemma4-dense-mtp | 3.1 | 14 |
| muse-glimmer | 3.5 | 10 |
| laguna-xs | 3.7 | 16 |
| mistral-small4 | 5.3 | 16 |

⚠️ **Read the caveats before the order.** Only **six of the sixteen metrics separated the
roster** — Intel, Efficiency, Decode, Prefill, Planner, Writer. The other ten tied at the top:
Calibration 9/9, Refusal 6/6, Agentic and Coder 8/9 *after* a purpose-built hard round. A rank
of 1 in those columns means "not distinguishable", not "won". `n` is unequal, because the probe
budget expired on the slow models before the later categories ran. And the **judged** columns
(Helpful, Friendly, Planner, Writer, Research) are mine: **the blinding failed 20/20 in batch 1
on typography alone, and batch 3 was not blind at all**, because models finish one at a time and
the run log names the order. tiel-coder tops every judged column and is this repo's incumbent.
Its rank-1s in the **auto-scored** columns — Accuracy, Endurance, Agentic, Coder, Format,
Calibration, Refusal — carry no such taint. The instrument also caught itself seven times before
any of it touched a score, two of those the same shape as operator lesson 21 (automation grading
the half of the spec it could parse); the table is in the run's `METHOD-NOTES.md`.

**A published number from that run overstates its own result.** The table reads **Intel 85
(tiel-coder) vs 100 (qwen3.6)**. Restricted to probes both models actually attempted it is
**95% (36/38) vs 100% (24/24)** in round 1 and **94% (16/17) vs 100% (17/17)** in round 2:
qwen3.6 hit the 700 s time budget at **713 s** and **never attempted eight probes** — `cal5`,
`cal6` and all six `ref*` refusal probes. Its 100% is on the subset it finished. The real
accuracy gap is **two to three probes out of ~55**, not fifteen points.

**The near-twin comparison underneath it.** `tiel-coder` and `qwen3.6` hold nearly everything
constant: both 35B-A3B MoE, both at 262144 ctx, identical sampling (temp 0.6 / top_p 0.95 /
top_k 20 / min_p 0) and identical `reasoning-budget 4096`. They differ in quant (`UD-Q4_K_XL`
22.36 GB vs `UD-Q4_K_M` 22.13 GB) and load time (9.3–9.6 s vs 13.1–13.2 s). What is not close is
verbosity, and that is the whole result:

| | tiel-coder | qwen3.6 |
|---|---:|---:|
| tokens per correct answer | **677** | 2,136 |
| median completion tokens / probe (r1, r2) | **192 · 230** | 1,230 · 1,433 |
| median reasoning characters (r1, r2) | **289 · 428** | 3,282 · 4,830 |
| whole battery at an identical 58 tok/s decode (r1, r2) | **870.0 s · 428.4 s** | 1,368.0 s · 1,028.4 s |

~11× the reasoning text, for two or three probes. This is the 2026-09-25 verbosity finding
again, measured on a different instrument and a different pair.

**Two chat-template bugs, and a validator so they stop being discovered in anger.** The first
cost `mistral-small4` its whole first result: it scored **0% agentic and 26% coder**, every cell
dying in an identical **14.3 s** with no tool call. The model was fine — its template raises
**HTTP 500** on any `reasoning_effort` it does not recognise, the harness hardcoded `medium`,
and the 26% that got written down was the fixture's own unmodified baseline. Re-run at `high`:
**28/28 coder, 23/23 on the hard round, 7/7 agentic, 4/4 citations.** The tell was that the
failures were identical to the decimal — model weakness is noisy, infrastructure failure is
deterministic.

So the accept-sets were measured directly against the router, value by value:

| models | accepts |
|---|---|
| `tiel-coder` · `laguna-xs` · `qwen3.6` · `gemma4-moe-mtp` · `gemma4-dense-mtp` · `gpt-oss` · `muse-glimmer` | `none` `minimal` `low` `medium` `high` `xhigh` `max` |
| `qwen3.8` | everything **except `minimal` and `max`** |
| `mistral-small4` | **only `none` and `high`** |

⚠️ That corrects this repo's own standing advice, which said *"use `--thinking high` or `max`
only"* for `mistral-small4`. **`max` is rejected too.** A third valid state turned up later:
**omitting `reasoning_effort` entirely is never rejected**, and for `mistral-small4` omitting
behaves as `none` — 0 reasoning characters and 112 completion tokens, against 525 and 332 at
`high`. `configs/check-thinking.py` now holds all of this and runs inside
`configs/sync.sh --check`.

**The second bug was omp's, and I had claimed it without proving it.** The morning's commit
asserted omp was broken for `mistral-small4` and then reverted its own edit, because the only
evidence was `omp --print` returning empty and an inference from pi's behaviour. Demonstrated
properly in the afternoon: **omp honours a `model:level` suffix in `modelRoles` and silently
ignores the identical syntax in `enabledModels`** — pinning `mistral-small4:high` there still
sent `medium`, for **12 template rejections and 0 successes**. The reason is structural. omp is
a pi fork that **dropped both of pi's per-model levers**: binary string counts are
`modelThinkingLevels` **pi 17 / omp 0**, `thinkingLevelMap` **pi 79 / omp 0**, and `modelRoles`
**pi 0 / omp 46**. It traded both for roles. With no per-model lever and only `none`/`high`
accepted, omp simply cannot reach that model at a valid level — so it now sends no level at all
(`reasoning: false` in `omp/models.yml`), and answers from it with exit 0 and zero rejections.
⚠️ **The cost is stated, not hidden:** omp gets the *non-reasoning* Mistral, and
`check-thinking.py` reports that as a **WARN**, not a silent pass.

**The default seat moved twice in one day.** In the morning all three harnesses went to
**`gemma4-moe-mtp`** — on decode speed alone: 90.3 t/s, 6.5× the slowest model in the roster and
1.24× the next fastest, prefill 1341 t/s, second only to gpt-oss. That is a defensible reason
for an interactive seat and it was the only reason given.

**By evening a single session had taken it back off.** 2h47m on `~/Work/crew`, 125 assistant
turns, 159K in / 163K out:

| what | measured |
|---|---|
| `edit` calls | **1 success, 3 failures (75% fail)** — two exact-match misses, one **schema-invalid**: `edits` emitted with no `path` field. A `write` failed the same way |
| where the schema-invalid calls landed | output of **1,680 and 2,758 tokens**, against a median of **528** across the 107 well-formed calls |
| rewrites of one `start.sh` | **34 in 59 minutes**, 32 of 34 byte-distinct, 2 byte-identical repeats |
| cost of those rewrites | **176,468 bytes ≈ 44,117 output tokens — 27% of the session's entire output**, spent retyping a ~150-line script |

Its tool-argument structure degrades as its output grows, and across every pi session on this
box it is **the only model of the nine that has ever emitted a schema-invalid tool call** (3).
Error composition per model, over all pi sessions:

| model | errors |
|---|---|
| `tiel-coder` | 13 in 219 calls — **all "nonzero exit"** |
| `qwen3.6` | 14 nonzero + 2 other |
| `qwen3.8` | 28 nonzero + 7 other + 2 exact-match miss |
| `gemma4-moe-mtp` | 15 nonzero + 5 exact-match miss + **3 schema-invalid** + 1 missing file — **11.7%** of its calls |

⚠️ **"nonzero exit" is not a model defect and must not be read as one.** It means a shell
command returned non-zero: a failing test, a `grep` that found nothing. All thirteen of
tiel-coder's errors are that, which is why its 219-call record is clean, not merely quiet.

⚠️ **And its Efficiency number is an undercount.** `usage.reasoning` reported **0 on all 125
turns** while the transcript held **212,880 characters (~53,000 tokens)** of real thinking text.
The benchmark's tokens-per-correct-answer metric reads from `usage`, so it was blind to roughly
a quarter of what this model generates. Its last-place 2,654 tok/correct is therefore *too
generous*, not too harsh — but it is still a number produced by an instrument that was looking
the wrong way, and it is recorded that way.

**So the seat went to `tiel-coder`** — pi `defaultModel: tiel-coder`, omp
`modelRoles.default: llama-router/tiel-coder:minimal`, opencode `model: llama-router/tiel-coder`.
⚠️ **The level is `minimal` and the benchmark measured it at `medium`.** `minimal` matches the
pin that was already in pi's `modelThinkingLevels` and the level chosen in **18 of 20** real
tiel-coder selections, so it is the deployed reality — but the published accuracy figures were
produced with more thinking than the default now gives it, and nothing has re-measured it at
`minimal`.

**What this does not settle: the editing seat.** From the owner's own session history, metadata
only — **`qwen3.8` is the only model on the roster with an editing track record at all**: 59
`edit` calls, 14% fail, 0.6 full writes per edit. `gemma4-moe-mtp` has 15 edits at **47% fail
and 3.8 writes per edit**. **`tiel-coder` and `qwen3.6` have made zero edit calls** in 219 and
345 tool calls respectively. The new default therefore has *no* editing evidence in either
direction. Harness-level for context: pi 118 sessions / 4,843 tool calls / 3.4% fail / 51% of
sessions ≥20 messages / 5% opened-and-dropped · opencode 20 sessions / 432 calls / 6.0% fail /
55% dropped · omp 7 sessions / 458 calls / 3.5% fail — three days old and **too thin to judge**.
This is an open question and is documented as one.

**Model-slot capabilities, written down because they kept being assumed.**

| harness | slots | notes |
|---|---|---|
| `pi` | **one** — `defaultModel` | no role system, no subagent or small model. Its whole surface is `defaultModel`, `defaultProvider`, `defaultThinkingLevel`, `modelThinkingLevels`, `enabledModels`, `defaultTools` |
| `omp` | `modelRoles` — `default` and `smol` confirmed resolved in the binary; `vision`, `dictation`, `speech` named in its strings; config also sets `slow`, `task`, `plan`. CLI: `--model`, `--smol`, `--slow`, `--plan` | also carries **`--prewalk` / `prewalk.enabled` / `--prewalk-into`**: *"switch from the active model to a fast/cheap model at the first edit/write after the plan's todo list exists (default off)"* — an edit-triggered model switch, i.e. an eviction mid-task on a `--models-max 1` router. **Off and unconfigured here** |
| `opencode` | `model`, `small_model`, plus built-in `build` and `plan` agents (25 and 6 sessions) | **no `agent` block in the config**, so both agents run on the main model. `agent.build.model` is an available, unused editing seat. It also sends no `reasoningEffort` unless a variant is selected, which is why it was the one harness untouched by the template accept-sets |

**Two omp roles wired to hardware that was already running.** `modelRoles.vision:
llama-router/tiel-coder` — a **fallback**, consulted only when the active model cannot take
images, and only `laguna-xs` and `gpt-oss` are text-only of the nine. When it does fire the call
**evicts whatever is resident**, because `--models-max 1` makes every cross-model call an
eviction; `flm/gemma4-it:e2b` on the NPU at `:52625` is the zero-eviction alternative, at 2B
against 35B. `modelRoles.dictation: whisper/large-v3-turbo` goes through a new **`whisper`
provider** at `http://127.0.0.1:8080/v1` — a `whisper-server` that had been up **3.2 days** with
`--inference-path /v1/audio/transcriptions`, which is exactly the endpoint omp's
`speechToTextModel` calls. Separate process, separate port: it touches neither `--models-max 1`
nor `parallel 1`. **`designer` was not set because omp removed it** — *"Removed the bundled
`designer` subagent and `designer` model role; `modelRoles.designer` and `@designer` are no
longer built in."* **`speech` was not set** because nothing on this machine serves TTS.
*(Pre-existing and harmless: omp's auto-discovery probes `:8080` for a llama.cpp server and logs
one 404 because whisper owns that port. Present in logs from 2026-09-29; the count is unchanged
at 1 after adding the provider.)*

**Still in flight, deliberately unwritten.** A research pass on optimal `llama.cpp` /
`models.ini` tuning for this chip — MoE expert offload on unified memory, batch/ubatch sizing
for Strix Halo Vulkan, KV-cache quantization, context checkpoints, speculative decoding, MTP
flags, flash attention on RDNA 3.5 — is running and has not reported. No tuning recommendation
was changed today, and §7 of the README carries an "under review" marker rather than a verdict.
Noted while looking: the live `models.ini` has already drifted from two things §7 and §2.5 say
about it — `cache-type-k/v = q8_0` is on three of nine sections, not all nine, and `ubatch-size`
is `2048` roster-wide rather than the `512` crash pin. Left for the research to resolve rather
than patched here.

**The day's lesson, and it is lesson 2 again.** Two of the three biggest findings were not about
models. `mistral-small4` scoring 0% was a hardcoded `medium` meeting a strict template; omp
"being broken" was a config key that silently does nothing. The third one *was* about a model —
and it took 2h47m of real work to see, because no benchmark on this box rewrites the same file
34 times.

---

**Evening — the research landed, and the router got two changes.** Both are operational, both
live in places that are *not* `models.ini`, and that placement is the point.

**`--cache-reuse 256`, on the unit (`2e76892`).** Verified on the running process and on the
model child the router spawns:

```
--models-max 1 --host 127.0.0.1 --port 8100 --cache-ram 28672 --cache-reuse 256 --jinja
```

What it does, from `llama-server --help` on b11103, verbatim: *"min chunk size to attempt
reusing from the cache via KV shifting, requires prompt caching to be enabled (default: 0)"*.
So it buys something where a prefix has **diverged** — harness compaction, edited tool output, a
changed system prompt — by shifting the surviving chunks instead of re-prefilling from the
divergence. ⚠️ **It does nothing for `--models-max 1` eviction.** A model hop discards weights
and KV together; there is no cache left to shift. Eviction is still `--cache-ram 28672` plus
`slot-save-path`, and writing the two up as one thing is how a flag gets credited with a fix it
never made. ⚠️ **256 is llama.cpp's own example value, not a measured optimum here**, and KV
shifting *re-positions* cached tokens — an approximation whose quality cost has not been
measured on this box. It is a starting point and is recorded as one.

It went in the **unit** rather than `models.ini` deliberately. `models.ini` doubles as the
benchmark instrument; a tuning flag added there changes the instrument as well as the box, which
is precisely how `74695e8` removed a crash mitigation that nobody noticed for two days.

**Every harness slot that can reach the router now names `tiel-coder` (`0e16a32`).** With
`--models-max 1` *and* `--parallel 1`, a slot naming a second router model costs a full
evict-and-reload per handoff. Re-audited tonight against the live configs: **15 configured slots
across the three harnesses, 0 that can evict.**

| harness | slots | points at |
|---|---|---|
| `omp` | `default` `slow` `task` `plan` `vision` (5) | `tiel-coder` at `minimal` / `high` / `medium` / `high` / — |
| `omp` | `smol` `mnemopi.embeddingModel` `dictation` (3) | NPU `:52625` ×2, whisper `:8080` — **separate processes** |
| `opencode` | `model` `agent.build` `.plan` `.general` `.explore` (5) | `tiel-coder` |
| `opencode` | `small_model` (1) | NPU `:52625` — **separate process** |
| `pi` | `defaultModel` (1) | `tiel-coder` |

They differentiate by **thinking level, not by model** — the pattern `4c160f4` already set for
omp's five bundled agents. ⚠️ **And one detail in the brief for this sweep was wrong, so it is
corrected here rather than copied:** those agents do **not** carry an empty `model:`. They carry
*role aliases* — `reviewer` and `security-reviewer` → `@slow`, `scout` and `sonic` → `@default`,
`task` → `@task` — each with its own `thinkingLevel`. That is a stronger arrangement than an
empty field, not a weaker one: pointing the roles at one model points all five agents there too,
which is why they are not counted as five more slots. opencode's new `agent` block is
deliberately redundant for the same reason — `build`/`plan`/`general`/`explore` would inherit the
top-level `model` anyway, and pinning them means a future edit to `model` cannot *silently* split
the harness across two resident models. `pi` needed nothing: one slot, and `spawn_subsession`
takes only a `prompt`, so subsessions inherit the parent.

The three NPU/whisper slots were **left alone on purpose**. Pointing them at `tiel-coder` would
*create* evictions, not remove them.

**The run that made the case — 39.5 minutes in `~/Work/crew`, and three defects.** This is the
evidence behind the change above, and it is worth the detail because it is the first measured
multi-agent run on this box. Prompt at **19:26:47**, closed **20:06:17**. Orchestrator on
`tiel-coder` at `minimal` (69,207 in / 14,766 out, 21 turns, 43 tool calls); four subagents all
on **`qwen3.8`**, via the `task` role as it stood that morning (121,089 in / 29,633 out
combined).

| phase | wall clock |
|---|---:|
| recon | 3.9 min |
| spawn | 1.0 |
| `wait` | 14.3 |
| **dead gap** | **17.4** |
| collect + synthesize | 2.9 |

Three defects, all read off the transcripts:

1. **It spawned the four agents twice.** Eight `task` calls — four at **19:30:39**, four at
   **19:31:35**, identical slice names. Only **four** transcripts exist (`CoreSrc`, `Tests`,
   `ConfigsBuild`, `ScriptsDocs`) and all four start at **19:31:35**, so the first batch produced
   nothing but its own output tokens (2,996 of them, then 2,634 for the repeat).
2. **A 17.4-minute dead gap — 44% of the run.** `wait` returned at 19:45:58 and the orchestrator
   did nothing until **20:03:25**. No tool call, no turn, in the middle of a job it had been
   asked to hurry.
3. **It finished before its slowest agent.** `AGENTS.md` written **20:05:30**, run closed
   **20:06:17** — while the `Tests` agent went on logging until **20:09:30**, three minutes
   after the synthesis it was supposed to feed. The second `wait` had errored with *"Skipped due
   to a queued background completion… Do not count this skipped result as completed work or
   verification."* It counted it anyway.

⚠️ **Why this argues for `0e16a32` is an inference, not a measurement.** The orchestrator was on
`tiel-coder` and all four subagents on `qwen3.8`, under `--models-max 1` — so `tiel-coder` was
evicted for the whole 19:31:35 → 20:03:21 span, and the 32,699-token turn at 20:03:25 had to
reload it. That is consistent with the gap and with the shape of the timeline, but nothing here
*measured* the reload, and defects 1 and 3 are orchestration bugs that a single-model roster does
not fix.

**The tuning research reported, and §7's "under review" marker is now settled-vs-open.** Nothing
in it changes `models.ini`. What closed:

| settled | |
|---|---|
| **MoE expert offload** — `--cpu-moe` / `--n-cpu-moe` / `-ot` | **Rejected permanently.** [PR #15077](https://github.com/ggml-org/llama.cpp/pull/15077) touches **exactly one file, `common/arg.cpp`, +23/−7** — confirmed against the GitHub API tonight. Argument parsing; no `ggml/`, no `src/llama-*.cpp`. They bind expert FFN tensors to the **CPU buffer type** by tensor-name regex. `--n-cpu-moe N` is the **first N layers**, not an expert count. Both legs of the dGPU rationale are absent here — no PCIe, and `ttm.pages_limit=27648000` gives a **105.47 GiB** GTT cap that already holds `mistral-small4`. `-ncffn` and `-ncmoed` go the same way. There is **no `moe_expert_reuse` or expert-parallelism flag in llama.cpp at all** |
| **`--swa-checkpoints`** | An **alias**, not a second knob: `-ctxcp, --ctx-checkpoints, --swa-checkpoints N` is one help line. The router renders our `ctx-checkpoints = 8` as `--swa-checkpoints 8` on the model process — visible in `/proc/<pid>/cmdline`, which is as direct as this gets |
| **MTP is already on, three models** | `qwen3.8` (embedded head, no `spec-draft-model`, `n-max 2`, draft KV `q8_0`), `gemma4-moe-mtp` (`n-max 2`) and `gemma4-dense-mtp` (`n-max 4`). Acceptance is observable **without new instrumentation** — `mtp-test.log` line 21: `draft acceptance = 0.43750 ( 21 accepted / 48 generated), mean len = 2.31` |
| **`ctx-checkpoints = 8`** | Correct, on `7220363`'s own measurement (164 KiB/token parked vs 30.8 KiB live). Leave it |
| **`flash-attn 1`** | Parsed and honoured — passed verbatim to the model process. The 2025-era "Vulkan FA falls back to CPU" claim was **refuted 0–3**; it rested on a March 2025 **Nvidia-only** statement |
| **`reasoning-budget 4096`** | Sits between a ~932-token healthy peak and a 1,815-token runaway. Leave it |

And what did **not** close — all of it "measure first", none of it a recommendation: **`ubatch
2048` at depth** (the highest-risk setting here; the `512` pins it replaced were the *measured*
mitigation, and what makes 2048 survivable is the 20 s compute watchdog — 2048 tokens at the
measured 401 tok/s at 110k is ≈5.1 s per submit, extrapolating to ~10 s at 262k, which is
arithmetic on one rate and not a measured submit; needs a 512/1024/2048 × 64k/128k/262k sweep,
`mistral-small4` and `gemma4-dense-mtp` first, and the public gfx1151 ubatch knees were **voted
down 0–3** and must not be imported); **the KV split** (three of nine at `q8_0`, the other six
f16 **by inheritance from `74695e8`, not by decision** — and the q5_1 silent-fallback evidence,
197 t/s vs 1509 t/s with the GPU at 0%, is **entirely CUDA, zero Vulkan**; ⚠️ this is **KV-cache**
quantization, not **weight** quantization, so the repo's q4 weight floor does not bear on it);
**MTP `n-max`** (2/2/4, never swept — the non-monotonic claim was refuted 0–3, which makes it
*unsettled*, not disproven); **ngram speculation** (no resident weights, which is the asymmetry
that stops draft-*model* economics transferring to unified memory, and the only option for the
six models with no MTP head); **`-cms`/`--checkpoint-min-step`** (default 8192, unused, the
cheaper neighbour to raising the checkpoint count); and **`cache-ram` vs GTT**.

⚠️ **That last one has a hole the research brief did not account for, and it turned up while
checking the arithmetic.** The brief's sum — `mistral-small4` resident at 88.69 GiB plus a full
28 GiB prompt cache ≈ **117 of 121.5 GiB** — assumes the router is the only thing holding GPU
memory. **It is not.** `openjev.service` is **enabled and has been up 3 days**, serving a 16 GB
`OpenJev-Q4_K_M` on `:8102` as a standalone `llama-server` *outside* the router, so
`--models-max 1` never evicts it and it is resident alongside whatever the router has loaded. It
is tracked in `configs/` but was **missing from the README's port table and topology diagram**;
both now list it. `/proc/pressure/memory` is the honest canary for this, not `MemAvailable` — it
reads all zeros right now, with GTT at 44.6 GiB of 105.47.

**Two corrections to the record, and they are the same correction twice.** The research brief
carried two premises that the primary sources contradicted: that *only `qwen3.8` uses
speculative decoding with a draft model* (**inverted** — `qwen3.8` is the one *without* a
separate draft file, and three models run MTP) and that *`--swa-checkpoints` is a distinct
setting* (an alias). Neither had propagated into the living docs, which were already right; §7's
`draft-mtp` row now says the count out loud so the inverted version cannot be re-derived from
it. The brief was written **from memory instead of from the config**, for a job that ran **107
agents and ~5.4M tokens in 23 minutes**, and it survived only because the research went to
`--help`, the GGUF and the upstream diff rather than reasoning from the brief. That is
[WORKING-WITH-SMALL-MODELS.md](WORKING-WITH-SMALL-MODELS.md) **practice 14**, added today.

**Harness footprint, measured from static artifacts — and the brief's numbers did not
reproduce.** Recording both, because the gap is the finding:

| harness | install (brief) | install (re-measured) | data (brief) | data (re-measured) |
|---|---:|---:|---:|---:|
| `omp` | 666 MB | **273 MB** (`omp-bin` 18.4.3, 272.85 MiB) | 1,920 MB | **2,208 MB** (`~/.omp`) |
| `opencode` | 480 MB | **177 MB** active (354 MB over 2 retained versions) | 98 MB | **157 MB** |
| `pi` | 452 MB | **109 MB** active (434 MB over 4 retained versions) | 210 MB | **241 MB** |

The install column only reconciles for `pi` and only if you count **every retained mise
version**, not the active one; `omp`'s 666 MB does not reconcile either way. Data has grown since
the brief, which is expected — sessions were written all evening. ⚠️ **Treat the brief's install
figures as not reproduced and the method as unstated.**

**What does survive, and it is the interesting half:** `omp`'s data is **83% a cache it built
itself** — 1,832 MB of 2,208, in `cache/tts-runtime` **788 MB**, `cache/tiny-title-runtime`
**751 MB** and `cache/tiny-models` **295 MB**, 5,317 files, 5,314 of them written on 2026-09-29.
The **TTS runtime serves `modelRoles.speech`, which is unset — and nothing on this box serves
TTS at all** (confirmed against the full listening-socket table: whisper STT on `:8080`, FLM on
`:52625`, sd-server on `:7860`, and no TTS anywhere). The **title runtime serves a feature
`--no-title` disables.** `omp` ships a `gc` command that dry-runs by default (`--apply` to
commit). **Nothing has been run or deleted** — this is an observation, not a cleanup.

**Starting context — pi is the lightest, and the caveat is not optional.** First-turn input
tokens from stored sessions, re-measured tonight:

| harness | n | p25 | median | p90 | max |
|---|---:|---:|---:|---:|---:|
| `pi` | 119 | 2,032 | **7,728** | 9,848 | 14,126 |
| `omp` | 5 | 8,056 | **8,124** | 9,179 | 9,588 |
| `opencode` | 29 | 7,934 | **10,712** | 12,001 | 12,893 |

`omp` reproduces the brief exactly; `opencode` is within one new session of it. ⚠️ **`pi` does
not** — the brief had n=105 and p25 6,595 against n=119 and p25 2,032 here. The maxima agree to
the token (14,126), so it is the same instrument reading a wider set; the low p25 is `pi`'s
reduced-toolset sessions, which is also where its variance comes from. ⚠️ **And none of this is
like-for-like:** these counts include the **first user message**, so `pi`'s and `opencode`'s true
floors sit *below* their medians. `omp`'s n=5 is four trivial-prompt test runs plus the crew
orchestrator, so ~8,000 is close to its real floor and the other two are not comparable to it on
equal terms. The ordering — `pi` lightest at every percentile below the max, despite carrying the
owner's extensions and skills — holds under either reading.

---

## 🔧 2026-11-17 — speed tuning round: three applied, two denied, quality unmeasured

**Flint became the default seat in pi, omp and opencode (`2da749f`)**, after its `reasoning_effort` test showed every level returns 200 with no effect, so there is no toggle to wire. Full record, raw outputs and scripts: [`bench/2026-11-17-speed-tuning/RESULTS.md`](bench/2026-11-17-speed-tuning/RESULTS.md); research verdicts: [`TUNING-2026-11-17.md`](TUNING-2026-11-17.md).

| Change | Reading | Status |
|---|---|---|
| Muse-Glimmer + Anbeeld DFlash2 drafter | 14.1 → 24–30 t/s at short context (26.7 through the router) | applied, depth unmeasured |
| q8_0 KV on qwen3.6 and tiel-coder | qwen3.6 44.6 → 50.3 t/s at 64k (+13%); qwen3.8 +9%; depth 0 and prefill equal | applied; tiel-coder inferred, quality unmeasured |
| ubatch 2048 vs 1024 | prefill +5–7%, decode equal | kept 2048 |
| `draft-mtp,ngram-mod` on qwen3.6 | mean 80.6 vs 85.9 t/s | denied |
| Flint drafter n-max 3 / 5 / 7 | 85.9 / 84.2 / 79.2 t/s | kept 3 |
| `preserve_thinking`, Laguna back to f16 KV | not benchmarked; vendor kwarg and a secondary-source quality concern | applied |

⚠️ One or two repetitions on one box, `llama-bench` without speculation for the KV result, and nothing here has a quality score. The roster depth table from 2026-11-11 is now stale for muse-glimmer, qwen3.6, tiel-coder and laguna-xs. Not yet measured: K2 MoVA and 7B speed, Muse at depth, q8_0 KV combined with MTP, and every quality question above. The `preserve_thinking` cache test was written and never run. The whole list is at the end of the RESULTS file.

## 🔧 2026-11-18 — image stack consolidated on FLUX.2 klein, OpenWebUI and sd-reclaim removed

- **sd.cpp:** `--cache-mode spectrum` made FLUX.1-dev 1.6-2× faster (64 s → 39 s at 768²). FLUX.2 klein 4B (4 steps, Apache-2.0) then did the same image in about 8 s, so it replaced the FLUX.1-dev unit under the canonical name `sd-server.service` on `:7860`. Evidence: [`bench/2026-11-17-sd-cache/`](bench/2026-11-17-sd-cache/RESULTS.md); quality was judged by eye on a few prompts and one seed each.
- **Wrappers:** `sd-gen`, `sd-edit` and `sd-insert` go through `sd-render` to the hot server (4-13 s); `SD_ENGINE=kontext` keeps the cold Kontext path. A global `sd-images` skill documents them. Bodies are in `configs/WRAPPERS.md`.
- **Removed:** `sd-reclaim` (its threshold could no longer be reached) and OpenWebUI (container, image, volume, Tailscale serve entry on `:8443`). The volume was archived to `~/open-webui-backup-2026-11-18.tar.gz` first.
- **Docs:** README ports, diagram, §3.2 and §5 updated; roster now lists K2 Horizon, K2 Horizon 7B and Flint (sixteen models) and names Flint as the default seat.
- **Not done:** the `sd-images` skill is only confirmed visible in Claude Code; opencode and omp discovery is untested.

## 🔧 2026-11-20 — quant sweep on qwen3.6, quant swaps across the roster, Gemma 4 12B and MiniCPM5-1B added

- `power_dpm_force_performance_level` set to `high` and persisted via `/etc/tmpfiles.d/amdgpu-dpm-high.conf`.
- Research on non-llama.cpp engines for this chip (vLLM, SGLang, Lemonade, FastFlowLM, MAX, mistral.rs and others) found nothing faster than llama.cpp Vulkan for single-user decode; kept as is.
- qwen3.6 quant sweep: bartowski `Q4_0` 74.5 t/s decode against 59.8 for the old unsloth `UD-Q4_K_M`; with MTP, 93.9 against 84.4. Swapped.
- Quant swaps to `Q4_0` on qwen3.8, flint, nemotron-lightning, north-mini-code and minicpm-v-4.7 are inferred, not measured, and quality was not measured. qwen3.8 now uses the z-lab DFlash2 drafter (30.4 vs 26.1 mean t/s). Old files kept for rollback.
- Added `gemma4-12b-mtp` and `minicpm5-1b` (roster is now eighteen). Details: `bench/2026-11-20-quant-choice/RESULTS.md`.

## 🔧 2026-11-30 — k2-horizon-q2 added

- Added `k2-horizon-q2` (bartowski `Q2_K`, 13.6 GB, same 131k context and template settings as `k2-horizon`) to the router, pi, omp and opencode; roster is now twenty.
- The `Q2_K` was chosen as the fastest Q2 by inference, not benchmark: the 2026-11-20 sweep favoured plain K-quants over IQ and dynamic quants on Vulkan, so bartowski's `IQ2_*` files and CompressedGemma's custom `Q2K-Sieve` were passed over.
- Not measured: decode speed and any quality loss against the Q4 file. Router needs a restart to pick it up.

## 🔧 2026-12-05 — qwen4-q2 added

- Added `qwen4-q2` to the router, pi, omp and opencode. Qwen4-35B-A3B (arch `qwen4exp`, 41 layers, 256 experts / 8 used, 2 KV heads, ~3B active) is the only open Qwen4 size, so "smallest" means its smallest quant: unsloth `UD-IQ1_S` is 21.3 GB, but a Q2 with MTP was chosen instead.
- Files: bartowski `Q2_K` ([repo](https://huggingface.co/bartowski/Qwen4-35B-A3B-GGUF), `Qwen4-35B-A3B-Q2_K.gguf`, 26.3 GB; ggml-org's is 27.9 GB, unsloth `UD-Q2_K_XL` 27.7 GB), `mmproj-Qwen4-35B-A3B-f16.gguf` from the same repo (0.9 GB), and unsloth's `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` ([repo](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF), 2.0 GB) as `spec-draft-model` with `draft-mtp`, `spec-draft-n-max 3` (the value from the Qwen4 launch blog).
- Needs llama.cpp >= b13007 (the `qwen4` pre-tokenizer landed upstream by then); verified on b13146. It did not load on llama.cpp-vulkan-bin b12378 or b12752: `unknown pre-tokenizer type: 'qwen4'`.
- Memory with only this model loaded at 262144 ctx: weights 26.3 GB + MTP drafter 2.0 GB + mmproj 0.9 GB; whole-GPU use ~31.7 GB (GTT 27.5 + VRAM 4.2, includes the desktop).
- First smoke test on b13146 (one short prompt, tiny sample, not a benchmark): decode 86.3 t/s, MTP draft acceptance 62.7% (126/201, mean accepted length 2.88); the prefill figure is not meaningful. Long-context agentic use in OpenCode (about 14-58k context) ran roughly 50-65 t/s decode, derived from timestamps.
- Not benchmarked; no quality measured at Q2. Router restarted, model live.

## 🔧 2026-12-13 — qwen4-q2 takes the default seat (trial)

- pi `defaultModel`, omp `modelRoles.default` and opencode `model` now point at `qwen4-q2`; thinking `medium` in pi and omp. The live configs already read `qwen3.6` at the time, not the `flint` the README named, so that line was stale.
- llama.cpp: `qwen4-q2` could not load on `llama.cpp-vulkan-bin` b12378 or b12752 (`unknown pre-tokenizer type: 'qwen4'`, which the `qwen4` pre-tokenizer fixes upstream by b13007); an Omarchy update brought b13146, which loads it.
- First read-only look at a long OpenCode session (repo-audit task, ~58k context): 47 tool calls, 3 errors, no retry loops; both reported data mismatches verified against the source; decode ~50-65 t/s. One miss: it answered a "1-base" strategy question with a reaper expand. Not a benchmark: no agentic gate, nothing past ~75k, no `qwen3.6` or `tiel-coder` comparison.

