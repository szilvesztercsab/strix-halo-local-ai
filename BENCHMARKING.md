# 📊 Benchmarking local models for agentic use (GMKtec EVO-X2 / Strix Halo)

Hard-won notes on measuring local LLMs for agentic work on this box — numbers you can trust, not vibes. Two parts: **🧰 How-to** (method + operator lessons) and **📈 Reference** (every measured result).

> ⚡ **Context (harness pivot, 2026-08-31).** OpenClaw was retired (POC concluded → the harness is now **`pi` + `pi-web`** on **`llama.cpp`**; lessons → `OpsBit`). Anything below that says "OpenClaw" reads as POC-era context. Pivot + decommission history: [JOURNAL.md](JOURNAL.md) · current ports/roster: [README.md](README.md) (current state).

---

# 🧰 Part 1 — How-to (method + operator lessons)

## 🎯 How to benchmark right on this box

### Use the right instrument for the question

| Question | Instrument | Why |
| --- | --- | --- |
| *Model properties* — decode t/s vs context length, prompt-processing t/s | **Directly against the ollama API** (or `llama-bench`) | Not "faking an agent" — it isolates a model property, and it's the only way to get clean tg-vs-context curves. |
| *Agentic behaviour* — tool loops, real-world latency, error recovery, task success | **The real harness with its real scaffold** (POC era: `openclaw agent`; now: `pi`) | Exercises the real tools/config/prompt surface — the scaffold *is* the test, not a bare model call. |
| *Controlled A/B* (flash attention, KV type, context depth) | **One variable at a time** via a temporary systemd drop-in + restart, same prompt | A batched change caused a real regression — see [🔧 tuning keep/drop](#-llamacpp-tuning--keepdrop-settled-2026-08-31). |

**Three test types used throughout the Reference part:**

1. **Raw throughput (pp / tg)** — a single uncontended `/api/generate` request, timed from its own metrics (`prompt_eval_count ÷ prompt_eval_duration` for pp, `eval_count ÷ eval_duration` for tg). pp on a fixed multi-thousand-token prompt; tg on the reply.
2. **The seven-machine pi test (agentic)** — one identical single-turn prompt per model in the [pi](https://github.com/parsaghaffari/pi) harness: read `~/.ssh/config`, SSH into six managed hosts and inspect localhost (seven systems), report each one's hardware/OS/software. Scored on wall time, tool-call count, hard failures (tool errors), cumulative input tokens (agent-loop waste), and accuracy vs known ground truth. The primary *real-work* comparison.
3. **Controlled A/B** — one variable at a time (above).

### The other rules

- **🔒 Isolate sessions.** Use a unique `--session-key agent:main:bench-<x>` per run so you never pollute (or benefit from) a live session's cache/history.
- **🎯 Make smarts checks *discriminating*.** Trivial retrieval (both models ace it) tells you nothing. Use tasks where at least one model can plausibly fail — a real bug fix with a checkable numeric answer, a synthesis across large context, a multi-step constraint problem.
- **⚡ Separate the two speeds.**

| Speed | Bound by | Dominates when |
| --- | --- | --- |
| Generation (tg) | bandwidth — *active* params | long-answer tasks |
| Prompt processing (pp) | compute | context-heavy + short-answer tasks |

Report which regime you measured, or you'll draw a backwards conclusion. (Why: the [one rule](README.md) — 212 GB/s ÷ active bytes.)

## 🛠️ The operator lessons (start here)

1. **🚫 Never make a small local model transcribe a long absolute path into a tool argument.** Small models truncate/corrupt long strings — in one run gemma4 and qwen3.6 both emitted `read {"path":"/home/…mma4-swa/README.md"}` with a literal ellipsis, and it snowballed into a total run failure. Prefer: `cd` into the dir, relative paths, or let the model *discover* paths via `ls`/glob. Free-form shell (`find … | wc -l`) survived where the structured `read` tool did not.
2. **🔍 `LLM request failed` is usually NOT the LLM.** Nine times out of ten it's the harness aborting a stuck **tool loop**. Before blaming the model or inference stack, grep the gateway log for `generic_repeat`, `tool loop`, `critical loop`. Misreading this sends you debugging memory/Vulkan when the real cause is a model that couldn't self-correct a bad tool call.
3. **🪓 A single fumble cascades to total failure.** One bad path → the model retried it **16–19×** → OpenClaw's loop-protection killed the whole run. Small models have weak error-recovery, so design tasks they *can't* easily fumble if you want to measure anything else (speed, quality).
4. **🔥 Pre-warm AFTER any config change, and throw away the first run.** Changing `num_ctx` triggers a model **reload** on next use (weights + KV realloc). A benchmark that measures that reload records garbage — one gemma4 first-round came back at **220 s** purely from a reload we'd triggered moments earlier. Always warm up, discard it, then time.
5. **🧮 Count non-ollama memory.** `OLLAMA_MAX_LOADED_MODELS` has no idea a Docker `llama-server` is holding 30 GB next door. Stacking a container beside two resident ollama models is how you hit the ~105 GB GTT ceiling invisibly and start getting evictions/slowdowns mid-benchmark.
6. **👁️ A sequential benchmark cannot reproduce a concurrency bug.** The swa-full container's real flaw was *interleaved-call cache thrash* under live load (heartbeats + sub-agents evicting a single KV slot). A clean, one-request-at-a-time benchmark never generates that concurrency — so it would have *exonerated* swa-full falsely. Know what your harness structurally can't see.
7. **🧊 The warm KV cache is the real latency budget — protect it (2026-09-02).** In a live ~4 h pi session the big stalls were never decode speed — they were **cold re-prefills** that wiped the KV. Rules: **never restart a server mid-session, don't hop models mid-session, keep context off the window ceiling.** Measured budget + the `--cache-reuse`/`--reasoning-budget` details: [🧊 Cold re-prefill latency budget](#-cold-re-prefill-latency-budget-2026-09-02).
8. **🏗️ Retire a from-source build once its fix ships — but prove it first, on the crash-prone canary (2026-09-03).** The two `llama-server`s were hand-built from git master only because the RADV device-lost crash at ~53–62k context was fixed in master (PR #24872) before any package had it. Once every prebuilt carried it, the source build was pure maintenance debt → both moved to the AUR `llama.cpp-vulkan-bin`. The transferable discipline (install additively; A/B the new binary vs the recorded baseline on the model that actually used to fail — a **64,326-token prefill clean through the old device-lost zone**, decode 9.9 t/s = parity; one server at a time, never both down; only then drop the rollback; left un-`IgnorePkg`'d so `yay -Syu` re-verify applies): full record in [JOURNAL.md — AUR prebuilt migration (2026-09-03)](JOURNAL.md).

## 🧪 Case study: the 3-way run that failed (and why it's instructive)

Task: 4-round accumulating agentic session, `ollama gemma4` vs `swa-full gemma4` vs `ollama qwen3.6`.

| Round | Task | Result |
| --- | --- | --- |
| R1 | Model builds its own `find/grep/wc` | ✅ worked for all three (gemma4 R1 = **220 s** — a reload artifact from restoring `num_ctx=262144` seconds earlier) |
| R2/R3 | Task said *"read `<long-path>`"* via the `read` tool | ❌ all three corrupted the path to `/home/…/…` → `read` returned *File not found* → looped ~19× on the identical bad call → OpenClaw killed each run → surfaced as `LLM request failed` |
| R4 | Pure recall, no tool | ✅ worked for all three |

**Net:** the failures were **task design + harness safety + a reload** — none of them a model-speed or memory signal. The rounds that failed were exactly the ones forcing long-path transcription through a structured tool (lessons 1–3 in action). Fixing it = exact commands, pre-warm, no `read`-tool paths (see `scratchpad/clean2way.sh`).

---

# 📈 Part 2 — Reference (measured numbers)

## 🔧 llama.cpp tuning — keep/drop (settled 2026-08-31)

> ⚡ **Update 2026-08-31.** OpenClaw retired (POC → `pi` + `pi-web` on `llama.cpp`); the llama.cpp perf findings settled as follows. (ollama-era sampling history — stock `temperature 1`, the reverted `-tuned` Modelfiles — is a separate track: [README.md §2.7](README.md). Both eras labeled.)

| | Flag | Measured effect on gfx1151/Vulkan |
| --- | --- | --- |
| ✅ **KEEP** | dense `-ub 512` | dense prefill ~330 t/s |
| ✅ **KEEP** | 262K context | the whole point of the box |
| ✅ **KEEP** | Qwen3 sampling: temp 0.6 / top-p 0.95 / top-k 20 / min-p 0 | — |
| ❌ **DROP** | `-ctk/-ctv q8_0` KV | tanked MoE decode **57→37 t/s** (dequant overhead) |
| ❌ **DROP** | `--poll 0` / `-t 8` / `RADV_PERFTEST=nogttspill` | net-negative |
| ❌ **DROP** | speculative decoding | erratic **16.5↔4.74 t/s** |

**Measured decode:** MoE ~57–62 t/s, dense ~11–12 t/s (bandwidth-bound); dense prefill ~330 t/s at `-ub 512`. **Bench one knob at a time** — a batched change caused a real regression. Why MoE fast / dense slow: the [one rule](README.md).

## 🏆 Every model benchmarked — ranked by intelligence (2026-09-01)

Every LLM run on this box, ranked by smarts ([Artificial Analysis](https://artificialanalysis.ai/) Index v4.1.1 as the spine; `~` = placed by our on-box verdict, not indexed). **Status:** 🟢 active · 🟡 shelved · 🔴 rejected/broke · 🔵 researched-only. **The law:** decode ≈ 212 GB/s ÷ active bytes — the full version with worked examples is the [one rule in README.md](README.md).

| # | Status · Model · quant | Size | Modes | Smarts — AA · ours | Speed t/s — calc · real | Backend & issues |
|--:|---|---|---|---|---|---|
| 1 | 🔵 **Qwen3.8-Flash-Next** · Q4_K_M (PR #27742) | 180B/6B MoE · 119.6 GB | text·vision·video | **56** · +24 over driver (unrun) | 64 · **~40–50** est | Vulkan · ⚠ >105 GB budget; linear-attn DeviceLost risk |
| 2 | 🟢 **Qwen3.8-27B** · UD-Q4_K_M (dense reasoner) | 27B dense · ~16 GB | text·vision·think | **52** · smartest we run; careful & right, over-thinks tools | 14 · **9–12** (→8 deep) · pp 110→217 | Vulkan · ⚠ DeviceLost high-ctx+large-ub → pinned `-ub 512`; slow |
| 3 | 🔵 **Ling 3.0 Flash** · Q4_K_M (BailingMoE3) | 124B/5.1B MoE · 77.8 GB | text | **38** · +6, only clean upgrade that runs on master | 76 · **~50–55** est | Vulkan · ⚠ 77.8 GB blows the 105 GB GTT; text-only |
| 4 | 🟡 **laguna-s-2.1** · q4_K_M | 118B/8B MoE · ~96 GB | text·think | ~35 · "most capable that fits" (unindexed); A8B dense-slow | 48 · **11.7** · pp 195 | Vulkan · 100% GPU @96 GB; dropped (smart-slow) |
| 5 | 🔵 **Qwen3.5-122B-A10B** · Q4_K_M (Reasoning) | 122B/10B MoE · ~70 GB | text·think | **33** · +1 only | 39 · **~22–28** est | Vulkan · fits, but 10B active = ~2× slower for +1 |
| 6 | 🟡 **muse-glimmer:30b** · Q4_K_M +CLIP | 27.9B dense · ~17 GB | text·vision·agentic | ~33 · beat qwen3.6 head-to-head (N=2); smart-slow | 14 · **12–13** · pp 183 | Vulkan · dropped 2026-08-30 |
| 7 | 🟢 **Qwen3.6-35B-A3B** · UD-Q4_K_M (MoE driver) | 35B/3B MoE · ~21 GB | text·vision·tools·think | **32** · the bar — reliability-gated agentic winner; smartest 3B-active that fits | 128 · **57–62** · pp 372–1125 | Vulkan · **stable**, the Pareto pick |
| 8 | 🟡 **mistral-medium-3.5** · Q4_K_M | dense · — | text | **30** · smart, batch-only | — · **2.8** · pp 24 | Vulkan · too slow interactive; overnight only |
| 9 | 🟡 **gemma4:31b** · Q4_K_M | 31B dense · ~19 GB | text·vision | **29** · smart-slow | 12 · **9.5–10** · pp 148 | Vulkan · retired (muse-glimmer superseded) |
| 10 | 🟡 **laguna-xs-2.1** · q4_K_M | 33B/3B MoE · ~20 GB | text | ~28 · fastest MoE here; intelligence unvetted | 128 · **86** · pp 747 | Vulkan · speed king; not adopted |
| 11 | 🟡 **gemma-4-26B-A4B-it** · UD-Q4_K_M (was gemma4:26b) | 26B/4B MoE · ~17 GB | text·vision | **26** · light+fast; SWA fresh-session penalty | 96 · **46–55** · pp 950–1205 | Vulkan · removed with ollama (was OWUI)¹ |
| 12 | 🔴 **nemotron-3.5-lightning** · Q4_K_M (Mamba) | hybrid SSM · — | text | ~25 · fast pp, dense-slow tg | — · **10** · pp 1024 | Vulkan · **HANGS** ~30 min mid-gen — rejected |
| 13 | 🟡 **gpt-oss:20b** · MXFP4 | 20B/3.6B MoE · ~12 GB | text·tools | **24** · OpenAI-tuned tools; middling smarts | 107 · **~34** | Vulkan · retired for the Qwen roster |
| 14 | 🔵 **gpt-oss-120b** · MXFP4 | 117B/5.1B MoE · 61 GB | text·tools | **24** · lateral (dumber), strong agentic | 76 · **52–55** est | Vulkan · rock-solid on RADV; reliability play |
| 15 | 🔴 **qwen3-next:80b** · Q4_K_M | 80B/3B MoE · ~57 GB | text·think | **17** · verbose/rambly, leaked think-tags, worse instruction-following | 128 · **56.8** · pp 612 (slower than driver) | Vulkan · 100% GPU but **rejected**: 2× RAM, no smarter |
| 16 | 🟡 **Nanbeige4.2-3B** · Q4_K_M | 4.2B dense · ~3 GB | text | ~16 · small dense experiment | 92 · **40.6** | Vulkan · probe only |
| 17 | 🔴 **qwen3-coder:30b / -next** · Q4_K_M | 30B/3B MoE · ~18 GB | text·tools | **14** · coding specialist that *lost* to qwen3.6 | 128 · fast (~80+) | Vulkan · dropped — narrow, weaker general |
| 18 | 🟢 **gemma4-it:e4b** · FLM | 4B · NPU | text·tools | — · low-power RAG sidekick; too weak agentic | — · **~8–12** · pp ~550 | XDNA NPU (FastFlowLM); one model resident at a time² |

**Footnotes:**

- Ranked by smarts, descending; `~` values are placed by on-box verdict, not indexed (treat as estimates). tg/pp are Vulkan-RADV ranges across dates (qwen3.6/3.8 = current llama.cpp, no MTP). `calc` = `212 ÷ (active × 0.55)` ceiling — overshoots real ~2× on RADV, so trust `real`. Decode drops ~50–60% at full 262K context. qwen3.8's 52 is the xhigh-thinking figure (lower at medium).
- ¹ Row 11 was removed with the [ollama decommission (2026-09-02)](JOURNAL.md) — it had been the OpenWebUI model.
- ² Row 18 runs on separate XDNA NPU silicon via FastFlowLM — NPU facts: [README.md §4](README.md).
- **Ports/roles:** this table predates the [port swap (2026-09-04)](README.md) — current topology: qwen3.8 reasoner → `:8090`, qwen3.6 driver → `:8081` ([README current state](README.md)).

## ⚡ Raw throughput + KV/FA findings (ollama 0.32.13, Vulkan, FA auto-on, num_ctx 8192)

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

**Findings:**

- **Laguna-S fit 100% GPU** (87 GiB / 108 GTT) but ran at **~12 t/s despite MoE-A8B** — a 118B model's always-on layers dominated, so "8B active" behaved dense-like. Efficiency needs a low active count **and** a modest total size.
- **Laguna-XS was the raw-throughput winner (~86 t/s)**, ~44% faster than qwen3.6 — yet poor tool discipline turned the task into 54 calls / 11m40s vs qwen3.6's 5 / 2m17s. **Tokens per second is not tasks per second.**
- **⚡ Flash attention is on automatically.** 0.32.13 launches `--flash-attn auto` → *"Flash Attention enabled"* on Vulkan without `OLLAMA_FLASH_ATTENTION` set. An earlier A/B showed FA on-vs-off within **±2%** anyway; nothing to tune.
- **🧾 KV-cache quantization barely moves** (FA held on, varying only `OLLAMA_KV_CACHE_TYPE`, qwen3.6, 32k, ~16k-token prompt):

| KV type | pp / tg (t/s) | KV size |
| --- | --- | --- |
| f16 | **932 / 56.4** | 640 MiB |
| q8_0 | 884 / 55.2 | 340 MiB |
| q4_0 | 876 / 55.6 | 180 MiB |

KV shrinks ½/¼ but costs ~5–6% pp for **no tg**, and the saving is trivial on low-KV MoEs → stays **f16** (the old "~40% pp / 30% slower than Q4" figures were simply wrong). Re-confirmed 2026-08-27 on the **dense** `qwen3.8` (`q8_0` vs `f16`: 30.4→30.5 tg @1k, 25.8→25.3 @16k = **0%**): at usable depth the ~18 GB of *weights* dominate bytes/token, not the ~0.5 GB KV — so KV-quant is a **capacity** lever (more context room), never a speed one. It also *arms* the upstream RADV device-lost combo (`q8_0` KV + MTP + long context, llama.cpp #27076) — a second reason to leave KV at **f16** for long agentic sessions.
- **📉 Context depth decays *gradually*:** qwen3.6 tg 2k→68, 5k→60, 35k→50, 65k→45 t/s (~1.5× to 65k), not the "7–8× collapse" once claimed.
- **🤔 Thinking is a token-volume axis, not a speed axis:** tg *rate* is unchanged think-off vs on (qwen ~61, muse-glimmer ~12.4); thinking just emits more tokens. Lowering it cuts *latency*, not throughput.
- **📏 The dense law holds:** muse-glimmer predicted 212 ÷ (27.9B × 0.6 B) = 12.7, measured 12 ([one rule](README.md)).
- **⚠️ Nemotron caveat:** fast prefill (~1024 pp, Mamba) but dense-slow tg (~10 t/s; unoptimized Vulkan SSM) and ~30-min hangs mid-generation → removed.
- **➕ Roster additions (2026-08-28):** `ornith-1.5:35b` (same 35B-A3B class as qwen3.6 → similar raw tg) and `gpt-oss:latest` (21B-A3.6B, MXFP4 — the fastest raw generator on the box) joined; `gemma4:31b` was dropped. What matters for a *driver* is agentic throughput through the full scaffold — measured in [🛡️ the reliability-gated benchmark](#-the-fair-agentic-benchmark--reliability-gated-2026-08-28), where raw speed and usefulness diverge (gpt-oss is fastest yet the least reliable). Roster history: [README.md](README.md).

## 🤖 Agentic benchmarks

### The pi 8-model benchmark (2026-08-12/13, seven-machine task, `thinking=high`)

"Input" = cumulative tokens reprocessed across turns (agent-loop waste). Hard failures = tool results marked as errors.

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

**Central lesson: native tg measures token production, not autonomous-work efficiency.** Laguna XS generated fastest yet wasted the most time and context; gemma4:26b and qwen3.6 did useful work with an order of magnitude fewer turns. Evaluate agents on task completion, evidence fidelity, recovery, and total wall time — not tokens/sec.

### The harness dimension (muse-glimmer 4-harness comparison, 2026-08-14)

The identical `muse-glimmer` task across four harnesses — **the harness matters as much as the model**:

| Harness | Tool calls / wall time | Character |
| --- | --- | --- |
| `codex` | 16 / 12 min | batched, cleanest |
| `copilot` | 27 / 14 min | — |
| `opencode` | 67 / 22 min | literal |
| `pi` at `thinking=high` | 88 / 39 min | deepest but thrashy |

A 3–5× spread on scaffolding + thinking budget alone. A later retest sharpened it: the same pi + qwen3.6 discovery took **33 tool calls at `thinking=high` but 5–9 at medium/low** — and one high-thinking run once punted entirely before re-running fine. A caution that **a single run can mislead as much as a harness can** (N=1 cells can lie).

**`qwen3.8` shows benchmark rank ≠ agentic reliability in a harness:** a strong raw reasoner, but its pi re-run made 26 tool calls at a **27% hard-error rate** (race conditions launching async probes, lost working dirs), ~35 min, a verbose 6,875-char report. In web-search chat the same trait shows as a long silent "thinking" gap. Mitigation: lower reasoning effort for interactive/RAG.

### 🛡️ The fair agentic benchmark — reliability-gated (2026-08-28)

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

> **↪ What consolidation then did (2026-08-30):** with the fast MoEs interchangeable on competence, the roster was trimmed to one driver — **`qwen3.6`** (it edged ornith on eff-tok/s and needed no second co-driver) — plus `gemma4:26b` (light + fallback) and `qwen3.8` demoted to an **opt-in reasoner**. `ornith`, `gpt-oss`, and `muse-glimmer` were dropped (~50 GB back; recipes in `dropped-modelfiles/`). The benchmark *result* stands; the roster it fed is now three ([the roster](README.md)).

## ⚖️ A/B: gemma4:26b vs qwen3.6:35b (re-litigation, 2026-08-30)

### Part A — speed vs context length (raw ollama `/api/generate`)

| Context | gemma4 pp / tg (t/s) | qwen3.6 pp / tg (t/s) |
| ---: | :---: | :---: |
| ~18k | **1024** / 50.0 | 718 / **56.9** |
| ~65k | **483** / 39.3 | 452 / **43.1** |
| ~75k | **431** / 37.7 | 413 / **41.0** |

gemma wins **prompt-processing** at every size; qwen wins **generation** at every size (consistent with the pure-speed backend A/B — [rocm-experiment/README.md](rocm-experiment/README.md)). Both lose ~24–28% tg as context grows.

> **🐛 CAVEAT / test bug:** the call didn't pass `num_ctx`, so ollama capped the prompt at ~65k — the intended 145k/217k points were truncated. **The "does SWA hold gemma's tg better at 100k+" question is therefore still unmeasured.**

### Part B — hard checkable smarts (real `openclaw agent`, fresh sessions)

| Probe | gemma4 | qwen3.6 |
| --- | --- | --- |
| P1 bug-fix (neg. inputs) | ✅ 18.8 s (complete answer) | ✅ 7.3 s (fix only) |
| P2 latency algebra | ✅ ANSWER=38 · 19.7 s | ✅ ANSWER=38 · 6.8 s |
| P3 120-word explainer | good · 20.5 s (said "quadratic", imprecise) | good · 8.0 s (correct "linear KV") |

- **Smarts ≈ tie** — both nailed the checkable probes; qwen marginally more precise, gemma more complete.
- **Speed surprise: qwen 2.5–3× faster on fresh-session wall-time (7–8 s vs 18–20 s), reproducibly.** NOT explained by raw pp/tg (which are close). Same signature as gemma's earlier "R1 = 18.5 s" outlier → a real **gemma cold/fresh-response penalty**. Leading (unconfirmed) hypothesis: ollama's **SWA context-checkpointing** for gemma adds per-fresh-request setup cost qwen's full attention avoids — the SWA mechanism itself is documented in [gemma4-swa/README.md](gemma4-swa/README.md).

### Verdict (honest, regime-dependent)

| Regime | Winner |
| --- | --- |
| Warm session + short answers on large context | gemma edges it (pp advantage) |
| Fresh sessions and/or long answers | **qwen wins clearly** (fresh-session penalty + tg edge) |
| Smarts | tie |

→ **qwen3.6 is the safer *general* agentic default**; gemma's snappiness is real but conditional on a warm session.

### Open threads (not yet closed)

1. Re-run Part A passing `num_ctx` to actually reach 100k+ and settle the SWA-tg question.
2. Instrument the gemma fresh-session penalty (confirm/deny SWA context-checkpoint overhead).
3. Concurrency is unmeasurable sequentially — needs a concurrent-load harness.

## 🧊 Cold re-prefill latency budget (2026-09-02)

In a ~4 h live pi session, the big stalls were never decode speed — they were **cold re-prefills** that wiped the KV:

| Event | Cost |
| --- | --- |
| Mid-session `systemctl restart` (92k tokens) | ≈ **~4 min** @ ~350 t/s prefill |
| **Model switch** (Ctrl+P sends the whole convo to the *other* server, cold) — 68k | 1–4 min |
| **Compaction** — 38k | 1–4 min |
| Tool results inserted mid-context (partial re-prefill, 22k) | ≈ **65 s** |
| Warm turns | **~5 s** |

The session ran to **114k/131k** of its window. Rules (lesson 7): **never restart a server mid-session, no model hops mid-session, keep context off the window ceiling.**

```mermaid
flowchart LR
  S["Live pi session"] --> R1["systemctl restart mid-session<br/>92k ≈ ~4 min @ ~350 t/s"]
  S --> R2["Model switch (Ctrl+P)<br/>68k → other server, cold"]
  S --> R3["Compaction<br/>38k"]
  S --> R4["Tool result inserted mid-context<br/>22k ≈ 65 s (partial)"]
  R1 & R2 & R3 & R4 --> W["KV wiped / reprocessed"] --> C["1–4 min stall (warm turns: ~5 s)"]
```

Related guards (full record: [JOURNAL.md](JOURNAL.md), Sep 1–2): `--cache-reuse` would soften partial re-prefills **but is disabled by `--mmproj`** (vision), so it's off; the AFK guard **`--reasoning-budget 2048` on qwen3.6** caps runaway thinking (~49 s worst-case) — a server-side backstop even when a client sends high reasoning-effort. (Separately: the interactive "Working…" lag is just the **default `qwen3.8` decoding at ~9.5 t/s** — a dense 27B is bandwidth-bound; switch to the qwen3.6 MoE for ~5× snappier turns.)

## ⚠️ Hard constraint: max-context vs NUM_PARALLEL are mutually exclusive (2026-08-30)

Tried `OLLAMA_NUM_PARALLEL=3` + every model at max context (262144). **Result: any real large-context request 500-crashes the runner** — `GGML_ASSERT(tensor->data != NULL && "tensor not allocated")`. The models *load* fine (parallel-slot KV is allocated lazily), but actually *using* big context forces ollama to reserve KV+compute for **3 slots × big context**, which exceeds the ~105 GB GTT → allocation crash. It would crash a 267k session.

```mermaid
flowchart TD
  A["128 GB unified → ~105 GB GTT"] --> B{"slots × context?"}
  B -->|"NUM_PARALLEL=1 × 262144"| OK["✅ works — one session gets the whole memory budget (current live config)"]
  B -->|"NUM_PARALLEL=3 × 262144"| BAD["❌ 500-crash on real large requests — GGML tensor not allocated (would kill a 267k session)"]
  B -->|"NUM_PARALLEL=3 × ~60–80k/slot"| OK2["✅ works — context capped so N × ctx fits"]
```

- `NUM_PARALLEL=1` + 262k context → **works** (one session gets the whole memory budget). ← current live config.
- `NUM_PARALLEL=3` + 262k context → **crashes** on large requests.
- `NUM_PARALLEL=N>1` therefore only works with context **capped** so `N × ctx` fits (~60–80k/slot at N=3).

**You cannot have both "no context cutting" and multi-slot parallelism on this box** — fixed 128 GB / ~105 GB GTT. Pick per priority: 267k no-cut sessions ⇒ `NUM_PARALLEL=1`; concurrent-load protection ⇒ capped context. (The swa-full container sidestepped this only because it ran its own single `--parallel 1` server — measured **tg 22.3 t/s at 188k context**, no crash; gemma-ollama ~43 t/s at 48k for reference — [gemma4-swa/README.md](gemma4-swa/README.md).)

---

## 🔗 See also

| Doc | What's there |
| --- | --- |
| [README.md](README.md) | the **one rule** (212 GB/s ÷ active bytes), **current state** (ports, topology, AUR prebuilt), **the roster**, DeviceLost fix (§2.6), sampling history (§2.7), NPU (§4) |
| [JOURNAL.md](JOURNAL.md) | harness pivot (2026-08-31), ollama decommission (2026-09-02), AUR prebuilt migration (2026-09-03), postmortem, timeline |
| [gemma4-swa/README.md](gemma4-swa/README.md) | SWA mechanism, the disproven premise, the 28× `--swa-full` numbers, fresh-penalty experiment |
| [rocm-experiment/README.md](rocm-experiment/README.md) | the Vulkan-vs-ROCm backend A/B verdict (2026-08-29) |
| [Artificial Analysis](https://artificialanalysis.ai/) | the intelligence spine for the ranked table |
