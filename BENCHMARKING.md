# Benchmarking local models for agentic use (GMKtec EVO-X2 / Strix Halo)

Hard-won notes on measuring local LLMs for OpenClaw-style agentic work on this box, plus a
worked post-mortem of a benchmark that went wrong. Written for an operator who wants numbers
they can trust, not vibes.

> **⚡ Update 2026-08-31.** OpenClaw was retired (POC concluded → harness is now **`pi` + `pi-web`** on **`llama.cpp`**; lessons → **`OpsBit`**), so "OpenClaw-style agentic work" below reads as the POC context. The llama.cpp perf findings settled to: **keep** dense `-ub 512` + 262K context + Qwen3 sampling (temp 0.6 / top-p 0.95 / top-k 20 / min-p 0); **drop** as net-negative on gfx1151/Vulkan — `-ctk/-ctv q8_0` KV (tanked MoE decode 57→37 t/s), `--poll 0` / `-t 8` / `RADV_PERFTEST`, and speculative decoding (erratic 16.5↔4.74 t/s). **Bench one knob at a time** — a batched change caused a real regression. Measured decode: MoE ~57–62 t/s, dense ~11–12 t/s (bandwidth-bound); dense prefill ~330 t/s at `-ub 512`.

## 📊 Every model benchmarked — ranked by intelligence (2026-09-01)

Every LLM run on this box, ranked by smarts (Artificial Analysis Index v4.1.1 as the spine; `~` = placed by our on-box verdict, not indexed). **Status:** 🟢 active · 🟡 shelved · 🔴 rejected/broke · 🔵 researched-only. **The law:** decode ≈ `212 GB/s ÷ (active × bytes)` → fast = few *active* params (MoE); the `calc` speed overshoots real ~2× on RADV, so trust `real`.

| # | Status · Model · quant | Size | Modes | Smarts — AA · ours | Speed t/s — calc · real | Backend & issues |
|--:|---|---|---|---|---|---|
| 1 | 🔵 **Qwen3.8-Flash-Next** · Q4_K_M (PR #27742) | 180B/6B MoE · 119.6 GB | text·vision·video | **56** · +24 over driver (unrun) | 64 · **~40–50** est | Vulkan · ⚠ >105 GB budget; linear-attn DeviceLost risk |
| 2 | 🟢 **Qwen3.8-27B** · UD-Q4_K_M (:8081 reasoner) | 27B dense · ~16 GB | text·vision·think | **52** · smartest we run; careful & right, over-thinks tools | 14 · **9–12** (→8 deep) · pp 110→217 | Vulkan · ⚠ DeviceLost high-ctx+large-ub → pinned `-ub 512`; slow |
| 3 | 🔵 **Ling 3.0 Flash** · Q4_K_M (BailingMoE3) | 124B/5.1B MoE · 77.8 GB | text | **38** · +6, only clean upgrade that runs on master | 76 · **~50–55** est | Vulkan · ⚠ 77.8 GB blows the 105 GB GTT; text-only |
| 4 | 🟡 **laguna-s-2.1** · q4_K_M | 118B/8B MoE · ~96 GB | text·think | ~35 · "most capable that fits" (unindexed); A8B dense-slow | 48 · **11.7** · pp 195 | Vulkan · 100% GPU @96 GB; dropped (smart-slow) |
| 5 | 🔵 **Qwen3.5-122B-A10B** · Q4_K_M (Reasoning) | 122B/10B MoE · ~70 GB | text·think | **33** · +1 only | 39 · **~22–28** est | Vulkan · fits, but 10B active = ~2× slower for +1 |
| 6 | 🟡 **muse-glimmer:30b** · Q4_K_M +CLIP | 27.9B dense · ~17 GB | text·vision·agentic | ~33 · beat qwen3.6 head-to-head (N=2); smart-slow | 14 · **12–13** · pp 183 | Vulkan · dropped 2026-08-30 |
| 7 | 🟢 **Qwen3.6-35B-A3B** · UD-Q4_K_M (:8090 driver) | 35B/3B MoE · ~21 GB | text·vision·tools·think | **32** · the bar — reliability-gated agentic winner; smartest 3B-active that fits | 128 · **57–62** · pp 372–1125 | Vulkan · **stable**, the Pareto pick |
| 8 | 🟡 **mistral-medium-3.5** · Q4_K_M | dense · — | text | **30** · smart, batch-only | — · **2.8** · pp 24 | Vulkan · too slow interactive; overnight only |
| 9 | 🟡 **gemma4:31b** · Q4_K_M | 31B dense · ~19 GB | text·vision | **29** · smart-slow | 12 · **9.5–10** · pp 148 | Vulkan · retired (muse-glimmer superseded) |
| 10 | 🟡 **laguna-xs-2.1** · q4_K_M | 33B/3B MoE · ~20 GB | text | ~28 · fastest MoE here; intelligence unvetted | 128 · **86** · pp 747 | Vulkan · speed king; not adopted |
| 11 | 🟡 **gemma-4-26B-A4B-it** · UD-Q4_K_M (was gemma4:26b) | 26B/4B MoE · ~17 GB | text·vision | **26** · light+fast; SWA fresh-session penalty | 96 · **46–55** · pp 950–1205 | Vulkan · removed with ollama (was OWUI) |
| 12 | 🔴 **nemotron-3.5-lightning** · Q4_K_M (Mamba) | hybrid SSM · — | text | ~25 · fast pp, dense-slow tg | — · **10** · pp 1024 | Vulkan · **HANGS** ~30 min mid-gen — rejected |
| 13 | 🟡 **gpt-oss:20b** · MXFP4 | 20B/3.6B MoE · ~12 GB | text·tools | **24** · OpenAI-tuned tools; middling smarts | 107 · **~34** | Vulkan · retired for the Qwen roster |
| 14 | 🔵 **gpt-oss-120b** · MXFP4 | 117B/5.1B MoE · 61 GB | text·tools | **24** · lateral (dumber), strong agentic | 76 · **52–55** est | Vulkan · rock-solid on RADV; reliability play |
| 15 | 🔴 **qwen3-next:80b** · Q4_K_M | 80B/3B MoE · ~57 GB | text·think | **17** · verbose/rambly, leaked think-tags, worse instruction-following | 128 · **56.8** · pp 612 (slower than driver) | Vulkan · 100% GPU but **rejected**: 2× RAM, no smarter |
| 16 | 🟡 **Nanbeige4.2-3B** · Q4_K_M | 4.2B dense · ~3 GB | text | ~16 · small dense experiment | 92 · **40.6** | Vulkan · probe only |
| 17 | 🔴 **qwen3-coder:30b / -next** · Q4_K_M | 30B/3B MoE · ~18 GB | text·tools | **14** · coding specialist that *lost* to qwen3.6 | 128 · fast (~80+) | Vulkan · dropped — narrow, weaker general |
| 18 | 🟢 **gemma4-it:e4b** · FLM | 4B · NPU | text·tools | — · low-power RAG sidekick; too weak agentic | — · **~8–12** · pp ~550 | XDNA NPU (FastFlowLM); one model resident at a time |

*Ranked by smarts, descending; `~` values are placed by on-box verdict, not indexed (treat as estimates). tg/pp are Vulkan-RADV ranges across dates (qwen3.6/3.8 = current llama.cpp, no MTP). `calc` = `212 ÷ (active × 0.55)` ceiling, overshoots ~2×. Decode drops ~50–60% at full 262K context. qwen3.8's 52 is the xhigh-thinking figure (lower at medium).*

---

## The operator lessons (start here)

1. **Never make a small local model transcribe a long absolute path into a tool argument.**
   Small models truncate/corrupt long strings — in one run gemma4 and qwen3.6 both emitted
   `read {"path":"/home/…mma4-swa/README.md"}` with a literal ellipsis, and it snowballed into
   a total run failure. Prefer: `cd` into the dir, relative paths, or let the model *discover*
   paths via `ls`/glob. Free-form shell (`find … | wc -l`) survived where the structured `read`
   tool did not.

2. **`LLM request failed` is usually NOT the LLM.** Nine times out of ten it's the harness
   aborting a stuck **tool loop**. Before blaming the model or inference stack, grep the gateway
   log for `generic_repeat`, `tool loop`, `critical loop`. Misreading this sends you debugging
   memory/Vulkan when the real cause is a model that couldn't self-correct a bad tool call.

3. **A single fumble cascades to total failure.** One bad path → the model retried it **16–19×**
   → OpenClaw's loop-protection killed the whole run. Small models have weak error-recovery, so
   design tasks they *can't* easily fumble if you want to measure anything else (speed, quality).

4. **Pre-warm AFTER any config change, and throw away the first run.** Changing `num_ctx`
   triggers a model **reload** on next use (weights + KV realloc). A benchmark that measures that
   reload records garbage — one gemma4 first-round came back at **220 s** purely from a reload we'd
   triggered moments earlier. Always warm up, discard it, then time.

5. **Count non-ollama memory.** `OLLAMA_MAX_LOADED_MODELS` has no idea a Docker `llama-server` is
   holding 30 GB next door. Stacking a container beside two resident ollama models is how you hit
   the ~105 GB GTT ceiling invisibly and start getting evictions/slowdowns mid-benchmark.

6. **A sequential benchmark cannot reproduce a concurrency bug.** The swa-full container's real
   flaw was *interleaved-call cache thrash* under live load (heartbeats + sub-agents evicting a
   single KV slot). A clean, one-request-at-a-time benchmark never generates that concurrency —
   so it would have *exonerated* swa-full falsely. Know what your harness structurally can't see.

7. **The warm KV cache is the real latency budget — protect it (2026-09-02).** In a live ~4 h pi
   session the big stalls were never decode speed — they were **cold re-prefills** that wiped the
   KV: a mid-session `systemctl restart` (92k tokens ≈ ~4 min at ~350 t/s prefill), a **model
   switch** (Ctrl+P sends the whole convo to the *other* server, cold: 68k), and **compaction**
   (38k). Warm turns were ~5 s; these were 1–4 min. Rules: never restart a server mid-session,
   don't hop models mid-session, keep context off the window ceiling (it ran to 114k/131k). Tool
   results inserted mid-context cause *partial* re-prefills (a 22k reprocess ≈ 65 s); `--cache-reuse`
   would soften those **but is disabled by `--mmproj`** (vision), so it's off. New AFK guard:
   **`--reasoning-budget 2048` on qwen3.6** caps runaway thinking (~49 s worst-case) — a server-side
   backstop even when a client sends high reasoning-effort. (Separately: the interactive "Working…"
   lag is just the **default `qwen3.8` decoding at ~9.5 t/s** — a dense 27B is bandwidth-bound;
   switch to the qwen3.6 MoE for ~5× snappier turns.)

8. **When a from-source build exists only for a fix, retire it once the fix ships — but prove it first, on the crash-prone canary (2026-09-03).** The two `llama-server`s were hand-built from git master for one concrete reason: the RADV device-lost crash at ~53–62k context was only fixed in master (PR #24872) before any package had it. Once every current prebuilt carried it, the source build was pure maintenance debt, so both moved to the AUR `llama.cpp-vulkan-bin` (`/usr/bin/llama-server`). The migration discipline is the transferable part: **install additively, then A/B the *new* binary against the recorded baseline — never load a third full model beside two hot ones (memory)**; validate on the model that actually used to fail (dense qwen3.8) with the *real* acceptance test, not a throughput number — a **64,326-token prefill driven clean straight through the old device-lost zone** (decode came back at 9.9 t/s = parity); migrate **one server at a time, never both down**; and only then drop the rollback. Left un-`IgnorePkg`'d on purpose — updates flow via `yay -Syu`, so the same smoke + long-context re-verify applies after each, and the runtime must never regress below the #24872 fix.

## How to benchmark right on this box

- **Use the right instrument for the question.**
  - *Model properties* (decode t/s vs context length, prompt-processing t/s) → measure **directly
    against the ollama API** (or `llama-bench`). This is not "faking an agent" — it's isolating a
    model property, and it's the only way to get clean tg-vs-context curves.
  - *Agentic behaviour* (tool loops, real-world latency, error recovery, task success) → run it
    through **`openclaw agent`** with a fresh isolated `--session-key`, so you exercise the real
    tools/config/prompt surface.
- **Isolate sessions.** Use a unique `--session-key agent:main:bench-<x>` per run so you never
  pollute (or benefit from) a live session's cache/history.
- **Make smarts checks *discriminating*.** Trivial retrieval (both models ace it) tells you
  nothing. Use tasks where at least one model can plausibly fail — a real bug fix with a checkable
  numeric answer, a synthesis across large context, a multi-step constraint problem.
- **Separate the two speeds.** Generation speed (tg) is bandwidth-bound by *active* params; prompt
  processing (pp) is compute-bound. Context-heavy + short-answer tasks are pp-dominated; long-answer
  tasks are tg-dominated. Report which regime you measured, or you'll draw a backwards conclusion.

## Case study: the 3-way run that failed (and why it's instructive)

Task: 4-round accumulating agentic session, `ollama gemma4` vs `swa-full gemma4` vs `ollama qwen3.6`.

- **R1** (model builds its own `find/grep/wc`): worked for all three.
- **R2/R3** (task said *"read `<long-path>`"* via the `read` tool): all three corrupted the path to
  `/home/…/…`, `read` returned *File not found*, they looped ~19× on the identical bad call, and
  OpenClaw killed each run → surfaced as `LLM request failed`.
- **R4** (pure recall, no tool): worked for all three.
- **gemma4 R1 = 220 s**: a reload artifact from restoring `num_ctx=262144` seconds earlier.

Net: the failures were **task design + harness safety + a reload**, none of them a model-speed or
memory signal. The rounds that failed were exactly the ones forcing long-path transcription through
a structured tool. Fixing it = exact commands, pre-warm, no `read`-tool paths (see `scratchpad/clean2way.sh`).

## Results — gemma4:26b vs qwen3.6:35b (re-litigation, 2026-08-30)

### Part A — speed vs context length (raw ollama /api/generate)

| Context | gemma4 pp / tg (t/s) | qwen3.6 pp / tg (t/s) |
| ---: | :---: | :---: |
| ~18k | **1024** / 50.0 | 718 / **56.9** |
| ~65k | **483** / 39.3 | 452 / **43.1** |
| ~75k | **431** / 37.7 | 413 / **41.0** |

gemma wins **prompt-processing** at every size; qwen wins **generation** at every size (consistent
with the pure-speed A/B). Both lose ~24–28% tg as context grows. **CAVEAT / test bug:** the call
didn't pass `num_ctx`, so ollama capped the prompt at ~65k — the intended 145k/217k points were
truncated. **The "does SWA hold gemma's tg better at 100k+" question is therefore still unmeasured.**

### Part B — hard checkable smarts (real `openclaw agent`, fresh sessions)

| Probe | gemma4 | qwen3.6 |
| --- | --- | --- |
| P1 bug-fix (neg. inputs) | ✅ 18.8s (complete answer) | ✅ 7.3s (fix only) |
| P2 latency algebra | ✅ ANSWER=38 · 19.7s | ✅ ANSWER=38 · 6.8s |
| P3 120-word explainer | good · 20.5s (said "quadratic", imprecise) | good · 8.0s (correct "linear KV") |

- **Smarts ≈ tie** — both nailed the checkable probes; qwen marginally more precise, gemma more complete.
- **Speed surprise: qwen 2.5–3× faster on fresh-session wall-time (7–8s vs 18–20s), reproducibly.**
  NOT explained by raw pp/tg (which are close). Same signature as gemma's earlier "R1 = 18.5s"
  outlier → a real **gemma cold/fresh-response penalty**. Leading (unconfirmed) hypothesis: ollama's
  **SWA context-checkpointing** for gemma adds per-fresh-request setup cost qwen's full attention avoids.

### Verdict (honest, regime-dependent)
- **Warm session + short answers on large context** → gemma edges it (pp advantage).
- **Fresh sessions and/or long answers** → qwen wins clearly (fresh-session penalty + tg edge).
- **Smarts** → tie.
→ qwen3.6 is the safer *general* agentic default; gemma's snappiness is real but conditional on a warm session.

### Open threads (not yet closed)
1. Re-run Part A passing `num_ctx` to actually reach 100k+ and settle the SWA-tg question.
2. Instrument the gemma fresh-session penalty (confirm/deny SWA context-checkpoint overhead).
3. Concurrency is unmeasurable sequentially — needs a concurrent-load harness.

## ⚠️ Hard constraint: max-context vs NUM_PARALLEL are mutually exclusive (2026-08-30)

Tried `OLLAMA_NUM_PARALLEL=3` + every model at max context (262144). **Result: any real large-context
request 500-crashes the runner** — `GGML_ASSERT(tensor->data != NULL && "tensor not allocated")`. The
models *load* fine (parallel-slot KV is allocated lazily), but actually *using* big context forces
ollama to reserve KV+compute for **3 slots × big context**, which exceeds the ~105 GB GTT → allocation
crash. It would crash a 267k session.

- `NUM_PARALLEL=1` + 262k context → **works** (one session gets the whole memory budget). ← current live config.
- `NUM_PARALLEL=3` + 262k context → **crashes** on large requests.
- `NUM_PARALLEL=N>1` therefore only works with context **capped** so `N × ctx` fits (~60–80k/slot at N=3).

**You cannot have both "no context cutting" and multi-slot parallelism on this box** — fixed 128 GB /
~105 GB GTT. Pick per priority: 267k no-cut sessions ⇒ `NUM_PARALLEL=1`; concurrent-load protection ⇒
capped context. (swa-full container sidesteps this only because it runs its own single `--parallel 1`
server — measured **tg 22.3 t/s at 188k context**, no crash; gemma-ollama ~43 t/s at 48k for reference.)
