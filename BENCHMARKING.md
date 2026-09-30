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

**Four test types used throughout the Reference part:**

1. **Raw throughput (pp / tg)** — a single uncontended `/api/generate` request, timed from its own metrics (`prompt_eval_count ÷ prompt_eval_duration` for pp, `eval_count ÷ eval_duration` for tg). pp on a fixed multi-thousand-token prompt; tg on the reply.
2. **The seven-machine pi test (agentic)** — one identical single-turn prompt per model in the [pi](https://github.com/parsaghaffari/pi) harness: read `~/.ssh/config`, SSH into six managed hosts and inspect localhost (seven systems), report each one's hardware/OS/software. Scored on wall time, tool-call count, hard failures (tool errors), cumulative input tokens (agent-loop waste), and accuracy vs known ground truth. The primary *real-work* comparison.
3. **Auto-scored intelligence probes** — a fixed battery put straight at the server's `/v1` (no harness, so it isolates the *model*), each probe ending in a machine-checkable `ANSWER=` line, N≥2. Answer keys are verified in code and each checker is dry-run against a right and a wrong answer before use. **Must be built in two rounds** — if round 1 doesn't separate the models it hasn't measured anything (lesson 9). Current battery + results: [the `tiel-coder` vs `qwen3.6` head-to-head](#-the-agentic-seat-settled--tiel-coder-vs-qwen36-2026-09-25--the-current-comparison); the same battery's earlier three-model run is [here](#-the-three-model-roster-benchmark-2026-09-23--superseded-2026-09-25).
4. **Controlled A/B** — one variable at a time (above).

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
9. **🎯 A 100% tie means your test is too easy — build the hard round *before* you report the result (2026-09-23).** The three-model roster benchmark's first probe round came back **16/16 for all three models**. That is not a finding, it's a broken instrument — and it is very tempting to publish it as "they're all equally smart." The fix is mechanical: write a second round aimed at where models actually break (aliasing semantics, multi-constraint search, multi-hop retrieval *plus* arithmetic, long state simulation, strict output format), **verify every answer key in code first**, and **dry-run each checker against a correct and a wrong answer** so you know it can tell them apart. Round 2 separated the models (32/32 · 31/32 · 30/32) and exposed a reproducible qwen3.8 weakness. Corollary: the separator that finally appeared was *character-level string manipulation*, not reasoning — so report it as such rather than dressing it up as an intelligence gap.
10. **🧠 On unified memory, "not all on the GPU" is nearly free — "on the disk" is a cliff (2026-09-23).** flash-next loads ~62.5 GiB into GTT and leaves **~28 GiB host-resident**, which *looks* like a broken offload. It isn't: on Strix Halo both halves are the same LPDDR5X at the same ~212 GB/s, and the model still decodes at its predicted rate. Don't chase the split itself — **auto-fit will not take more GTT even when RAM is free** (measured: 62.7 GiB claimed on an idle box vs 62.1 GiB on a full one, with 42 GiB of GTT headroom going unused both times). What matters is whether the *host* half can be reclaimed — see lesson 11.
11. **💽 `--load-mode none` silently turns a model that fits into a model that swaps (2026-09-23).** The flag reads like a no-op ("no special loading mode"); it actually **disables mmap**, so llama.cpp reads the weights into **anonymous** memory. Anonymous pages can only be freed by writing them to swap — so the ~28 GiB that doesn't fit in GTT becomes swap-backed, and any co-resident service (`sd-server`, ~22 GB) tips the box into a thrash spiral. With `--load-mode mmap` the same pages are **file-backed**: the kernel simply drops them and re-reads from NVMe, never touching swap. Measured on flash-next with `sd-server` hot — **MemAvailable 0.0 → 26.6 GiB · llama-server swap 36.1 → 0.0 GiB · decode 17.4 (degrading) → 23.5 t/s (stable)**, at an ~11% cost against the unloaded-ideal 26.4 t/s that was never reachable in practice. The reclaimed headroom then paid for the model's **native 262k context** (up from a cramped 65k). Diagnostic tell: `VmSwap` in the tens of GB with `VmRSS` near zero.

12. **⚡ On a bandwidth-bound MoE box, speculative decoding is a net loss — and a bad draft model takes the server *offline* (2026-09-25).** All three variants lost: `draft-simple` **0.2×** (3.9 t/s vs a 17–20 baseline), `ngram-simple` ~10% slower, `draft-mtp` **wouldn't load at all**. The mechanism is **MoE expert scatter** — verifying N draft tokens in one pass touches up to N×10 distinct experts, cancelling exactly the bandwidth amortisation speculation exists to buy. Two traps around it: **(a)** `--spec-type` defaults to `none`, so passing `--model-draft`/`-md` alone is a **silent no-op** — no warning, no counter, nothing to distinguish "speculation is off" from "speculation isn't helping"; check `spec_decode_num_drafts_total` in `/metrics` before believing any result. **(b)** Unlike a sampling flag, a draft model that fails to load is **fatal**: `llama_server: exiting due to model loading error`, instance exits 1, the router answers HTTP 500 to everything. The failure is not "slower", it is "down". Test speculation on a spare port, never on the unit someone is using.
13. **🧲 Check whether your inference server frees what it unloads before you design around hot-swapping (2026-09-25).** FLM does not: 3.77 GiB serving one model → **7.00 GiB** after swapping to a second and back, all `RssAnon`, not reclaimable without a service restart. Any config that routes traffic to a *non-resident* tag therefore pays that cost **permanently, not per-request** — an `opencode` `small_model` pointing at a 1B while the service served a 4B would have parked the process at ~7 GiB just to generate session titles. The general form: **measure RSS after a swap round-trip, not after a cold start.** Cold-start numbers flatter every engine that leaks on unload.
14. **🪶 Benchmark a small model on the job you'll actually give it, with the real prompt (2026-09-25).** Two NPU models looked interchangeable on paper and were not. Handed a *full agent tool catalogue*, **neither emitted a single tool call** — one fabricated six citations and an invented CLI rather than admit it hadn't searched, the other described the correct plan and asked the operator to run it. Handed a *bounded* job — session titles, using the prompt extracted verbatim from opencode's binary — `gemma4-it:e4b` went **6/6 clean** and `llama3.2:1b` **3/6**, leaking the prompt's own `<examples>` block into the output and answering `"hey"` with an example copied verbatim. Neither a generic benchmark nor a paraphrased prompt would have shown either result. **Extract the real prompt** (`strings` on the binary works) and score the real task.
15. **🔬 Dry-run the *checker* against a correct answer in the format you will actually receive (2026-09-25).** The agentic scorer looked for *the first line containing the hostname* and graded it. On a well-formed report that line is the **prose preamble**, not the data row — so a model that gathered the data correctly *and* reported it correctly scored **24/28**, and was one sentence away from being written up as having fabricated the local machine's numbers. Lesson 9 already said "dry-run each checker against a correct and a wrong answer"; this is the sharper version: **a correct answer in the *shape* you will really get**, preamble, markdown table and all — not a minimal synthetic string that happens to contain only the data. A first-match checker will quietly penalise the *better* writer. Re-scored after the fix: **28/28**, and re-running the fixed checker over the stored 2026-09-23 results moved nothing.

   **⚠️ Update 2026-09-28 — that was one fault of six, and the "moved nothing" reassurance did not survive a wider grid.** Re-scoring **42 cells** turned up five more fault classes in `score_report()`, all the same design flaw — *it grades string **shape**, not meaning*: (1) the **local-row label** matches `gmktec`/`evo-x2`/`localhost` but not `local`; (2) **digit-anywhere core matching** (`str(cores) in re.findall(r'\d+', row)`) credits any digit group anywhere in the row — `compaq-cq-10` was given 2 cores for *writing 5*, matched from its RAM `2.0`, and `nuc-host` was credited 8 from RAM `30.8`; wrong in **both** directions; (3) **unit suffixes** (`122 GiB|OVERFLOWS` vs expected `122|overflows`); (4) **CPU naming variants** — models writing Intel's product name `i7-620M` instead of the `/proc/cpuinfo` spelling; (5) **Unicode typography** — a model using a non-breaking hyphen (U+2011) or narrow no-break space (U+202F) writes the *correct* CPU and scores zero; (6) **physical vs logical cores** — the task says "CPU core count", the ground truth encodes `nproc`, and a model answering with true physical cores is marked wrong on all six remote hosts. **Net: 26% of cells mis-scored, and 10 of 11 corrections were *undercounts*.** `qwen3.6` was recorded at 24/28 and is really **28/28**; `tiel-coder` is 28/28 at every thinking level. Fixes (1),(2),(5) are implemented in `bench/2026-09-27-local-model-sweep/scripts/rescore.py`; (3),(4),(6) are flagged rather than patched because they need a judgment call, not a regex. **The meta-lesson: one scorer bug is never one scorer bug** — when you find a shape-matching fault, audit every other field the same way before trusting any ranking built on it.
16. **🧊 When output looks slow, capture the wire before you theorise (2026-09-25).** A model appeared to be re-prefilling far more than its peers. Every hypothesis formed from token counters was wrong — including the confident one ("the harness replays the previous assistant turn differently"), which a single byte-diff refuted: assistant turns replay **identically**, reasoning included. The actual causes were only visible in the request bodies: a plan-mode `<system-reminder>` that **migrates from the previous user message to the current one** (mutating the middle of the conversation, **45–50%** of the cache lost per turn, where build mode held **100.0%**), and a skill directory scanned from two roots whose chosen path **flips per process** — undetectable by length, because `.claude` and `.agents` are both exactly 7 characters, so the system prompt stays 21,209 chars while its bytes change and `cache_read` drops to **0**. **The rig is cheap:** a ~60-line logging reverse proxy in front of the inference port, dumping every `/v1/chat/completions` body, then `json.load` both and walk `messages[]` to the first index that differs. Build it before the third theory, not after. Full write-up: [README §3.6](README.md).
17. **🕳️ The agentic gate runs at ~20k context and cannot see what a model does at 130k (2026-09-25).** `tiel-coder` scored 6 tool calls / 0 errors / 28/28 on the gate, then in a live 41-minute pi session at **thinking=medium** it ran **50 consecutive tool calls with zero errors** up to ~75k KV — and at **128k–146k** dropped the `ssh macbook` wrapper from a remote command **eight times in thirteen minutes**, executing a macOS path on the Linux box and reading the resulting `No such file or directory` as proof the remote binary was gone. Three things make it worth a lesson: **(a)** the error string named the host every time — GNU `timeout` does not exist on macOS — and was never read; **(b)** at one point it had a *fully successful* result in hand (`-r-xr-xr-x … /opt/homebrew/Cellar/tmux/3.7c/bin/tmux` **and** `0: 5 windows (created …)`) and then talked itself out of it, later reporting "there's no tmux binary on the macbook" and inventing that the operator was mid-`brew uninstall`; **(c)** it was a **mechanical** fault, not a belief — after being corrected it re-proved the binary ran (`tmux 3.7c`) and dropped the wrapper again nine seconds later. It self-recovered one call later by moving the assignment *inside* the `ssh '…'` quotes, then ran seven clean calls and delivered an accurate, fully grounded report. ⚠️ **Two measurement consequences:** a deep-context variant of the agentic task is needed (pad the session to ~120k, then run it), and **`isError` undercounts** — the model wrapped calls in its own `for i in $(seq 1 200)` retry loops, so five failures hid inside one result the harness logged as success.
18. **🎭 Score the *warrants*, not just the facts (2026-09-25).** Across one day `tiel-coder`'s data was near-flawless — ten hosts, four PR numbers, branch names, file paths, a colleague's name, all checkable against tool output, zero fabricated URLs — while its *justifications* were invented at a steady rate: "i7-620 … **Sandy Bridge**" (never in the output, and wrong), "answers DHCP … **a DHCP node**" (port 68 is the DHCP *client*), "**load >1 means** it's swapping/throttling", "**`brew list` shows** tmux is uninstalled" (`brew` wasn't on `PATH`; the string came from its own `|| echo` fallback), "**`capture-pane -P` returns empty**" (never run; tmux has no such flag). Each is a specific, checkable, technical-sounding reason for a claim whose *conclusion* was usually right. This survives every spot-check aimed at facts, so a benchmark that scores table cells against ground truth — as ours does — **scores 28/28 and misses it entirely**. Add an *unsupported-warrant rate*: count technical justifications that appear nowhere in the tool output.

19. **⏱️ `reasoning-budget` caps the *thinking* channel only — nothing caps a runaway answer (2026-09-29).** After the empty-answer incident every roster model got `--reasoning-budget 4096` plus a nudge message. Evaluating a 12B candidate on the agentic gate, **one turn generated 14,871 tokens and was still going at 46 minutes** — a task `tiel-coder` finishes in 73 seconds — and the backstop never fired. It was working as designed: llama.cpp *did* parse the model's reasoning channel (verified — a direct request returned a populated `reasoning_content` and clean `content`), and the runaway was in the **content** channel, which `reasoning-budget` does not govern. The only thing that would have bounded it is a server-side `--predict` default, which the router does not set, so a client that sends no `max_tokens` — as pi does — has no cap at all. **Two lessons:** a backstop named for one channel protects one channel, so say which; and **every long-running benchmark cell needs a wall-clock kill**, because "still running" and "hung" are indistinguishable from outside and a single cell can silently eat an hour of a sweep. *(Corrected same day: the cap gap is real but it was not what caused this runaway — see lesson 20.)*


20. **🎲 An uncalibrated sampling tail can look exactly like a broken model (2026-09-29).** The 12B agentic candidate failed every way a model can: a 46-minute non-yielding turn at Q4, a 0/28 gate at Q8 with 14 of 18 tool calls returning shell syntax errors, and word salad at 122k. The emitted bash decayed the same way in all three runs — clean for two calls, then `mkdir -p /tmp/sys;$for h`, `. /tmp/p.sch`, `doecho`, `uptime —cmd`, `sed nr_cores=>cores`, finally a hostname list reading `mbpmbp mbp anski rMB`. It reads as a bad GGUF conversion, and it was not. **Same model, same prompt, one variable:** at the roster preset `temp 1.0 / top_p 0.95 / top_k 64` the script failed `bash -n` **0/3**; at `temp 0.3 / top_k 20` it passed **3/3**, greedy **3/3**, `temp 0.6` **2/3**. Top-1 is competent; ranks 2–64 are junk, so error probability compounds with every token and the failure grows with generation length — which is why it looked like depth-dependent corruption. Gemma's official 1.0/0.95/64 is fine on `gemma4-dense-mtp` and `gemma4-moe-mtp`, so this is the fine-tune, not the family. **Before declaring a model broken, sweep temperature — one cheap `bash -n` over three samples separates a bad checkpoint from a bad preset.** The candidate was still rejected (lesson 21), but for the right reason.

21. **🔢 A scorer that sweeps a whole row will award points to a fabricated table (2026-09-29).** With sampling fixed, the 12B's Q8 gate converged in 209 s and scored **8/28** — respectable for a 12B, and entirely false. The model never gathered a byte: all six `bash` calls put `$(…)` inside single quotes, so every substitution ran on the local host, and it then wrote a table from imagination — `Apple M1 Pro` for an i7-4870HQ, `Threadripper PRO 7995WX` for a Ryzen AI Max+ 395, an identical kernel string on every row. The points came from `bench/agentic.py`: `re.findall(r'\d+', row)` pooled **every** number in the row, so the kernel `6.12.107+deb13-amd64` donated 6, 12, 107, 13 and 64 to a RAM check with a ±1 tolerance, and `osver in row` was a substring test that `deb13` satisfied for both "debian" and "13". Fixed by reading numbers only from cells that are a bare count and scoping the OS version to the cell naming the OS, with `\b…\b`. Rescored: `qwen3.6` 28/28 and `tiel-coder` 28/28 unchanged — **no regression on correct reports** — and the 12B falls to **5/28**, all of it still coincidence, because the model wrote the same digit in the cores and RAM columns and got credit wherever it happened to land. **This is the second checker to lie in a single session** (the first scored a small model 5/6 on a title gate by testing only its structural rules). Both were automation scoring the half of the spec it could parse. **A benchmark's scorer needs its own regression suite — a known-good report and a known-fabricated one — or it will quietly grade confidence instead of correctness.**


22. **🪞 A benchmark tuned against the incumbent will crown the incumbent (2026-09-29).** Sweeping 20 NPU models for the FLM seat, the harness was smoke-tested against `gemma4-it:e2b` **twice before any other model ran**. It scored 19/19, so a harder tier was added — and difficulty stopped being added the moment `e2b` landed at **29/30**. No other model was used for calibration, the task mix mirrored the job `e2b` already held (titles were **6 of 30 points** because `e2b` is opencode's `small_model`), and the checkers encoded `e2b`'s output conventions — the 12B was scored 0 for answering "show me `/etc/hostname`" with `run_bash{"cmd":"cat /etc/hostname"}` instead of `read_file`, a defensible substitution. The incumbent then won, which proved nothing. **What saved the result was separating the axes by how they were measured:** speed, TTFT, output-token cost and truncation counts come from the engine's own `usage` block and are not opinions, and on those `e2b` beat `e4b` by **1.8×** on decode — a fact. The quality ranking, where `e4b` and `qwen3.6-moe` "won" 30/30 to 29/30 at **n=1, no seeds, no repeats**, is not. **Two rules: build the gate before you look at any candidate's output, and when you cannot, say plainly which columns are instrument readings and which are your judgment.** The sweep's strongest challenger — `qwen3.5:2b`, 24/30 in 3.1 GB at 28.8 tok/s, faster than the incumbent on every timing axis — lost its points entirely in the two gates added late to create separation, which is exactly where a tuned benchmark hides a better answer.

23. **📣 A vendor's headline number names the metric it is measuring; read which one (2026-09-29).** FLM 1.0.6 shipped "flash" builds advertised at **~390 tokens/s** (`gemma4e-flash:e2b`) against an incumbent measured at 25 tok/s — a 15× claim. It reproduced exactly: **421 tok/s at a 146-token prompt.** It is *prefill*, not decode, and the release notes say so. Decode was **25.12 vs 25.35 tok/s — unchanged.** Worse, the advantage is a function of prompt length and evaporates: **2.4× at 146 tokens, 1.32× at 524, 1.03× at 882**, which is where a real title prompt sits. The same weights run through a faster prompt-ingest kernel, bought by dropping the `tool-calling` label entirely, single-turn-only enforcement, and a **1k context cap**. **Measure the vendor's number at the prompt size you actually use, and measure the metric they did not headline.** A same-depth control — running the *regular* build at 128/512/900 tokens — turned a 15× headline into a 0.3 s saving per title.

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

> ⚡ **Update 2026-08-31.** OpenClaw retired (POC → `pi` + `pi-web` on `llama.cpp`); the llama.cpp perf findings settled as follows. (ollama-era sampling history — stock `temperature 1`, the reverted `-tuned` Modelfiles — is a separate track: [README.md §2.6](README.md). Both eras labeled.)

| | Flag | Measured effect on gfx1151/Vulkan |
| --- | --- | --- |
| ✅ **KEEP** | dense `-ub 512` | dense prefill ~330 t/s |
| ✅ **KEEP** | 262K context | the whole point of the box |
| ✅ **KEEP** | Qwen3 sampling: temp 0.6 / top-p 0.95 / top-k 20 / min-p 0 | — |
| ❌ **DROP** | `-ctk/-ctv q8_0` KV | tanked MoE decode **57→37 t/s** (dequant overhead) |
| ❌ **DROP** | `--poll 0` / `-t 8` / `RADV_PERFTEST=nogttspill` | net-negative |
| ❌ **DROP** | speculative decoding | erratic **16.5↔4.74 t/s** |

**Measured decode:** MoE ~57–62 t/s, dense ~11–12 t/s (bandwidth-bound); dense prefill ~330 t/s at `-ub 512`. **Bench one knob at a time** — a batched change caused a real regression. Why MoE fast / dense slow: the [one rule](README.md).

## 🔬 The full sweep — model × depth × thinking effort (2026-09-27/28) — **current reference**

Every roster model across four context depths, five thinking levels, a real-prose corpus
and a measured noise floor. Raw data, scripts and 25 findings:
[`bench/2026-09-27-local-model-sweep/`](bench/2026-09-27-local-model-sweep/).

### Speed — prefill / generation, tokens per second

| Model | ~1.4k | ~11k | ~45k | at depth |
|---|---|---|---|---|
| `gemma4-moe-mtp` | 1376 / **119.5** | — | 683 / 47.8 | — |
| `gpt-oss` | **1401** / 73.4 | 1296 / 66.5 | 710 / 52.9 | 244 / 37.7 @111k |
| `laguna-xs` | 783 / 73.6 | 845 / 62.5 | 272 / 44.3 | 76 / — @133k ᵖ |
| `qwen3.6` | 888 / 60.8 | 1040 / 55.4 | 812 / 49.9 | 397 / 36.3 @167k |
| `tiel-coder` | 920 / 59.4 | 1067 / 56.4 | 827 / 48.7 | 400 / 35.7 @167k |
| `mistral-small4` | 410 / 39.7 | 353 / 32.6 | 209 / 20.3 | 113 / 11.4 @111k |
| `gemma4-dense-mtp` | 231 / 34.0 | — | 100 / 23.4 | — |
| `muse-glimmer` | 286 / 13.8 | 282 / 13.6 | 256 / 13.2 | 210 / 12.6 @108k |
| `qwen3.8` | 238 / 12.6 | 282 / 12.4 | 237 / 11.5 | 139 / 9.1 @167k |

ᵖ partial — client gave up at 1800 s; rate recovered from the router journal.

**Four findings that change how to read the one rule:**

1. **Prefill is not bandwidth-bound.** The laguna Q4 and Q8 twins both stalled at *exactly*
   133,120 tokens at **76.14 and 75.98 t/s** — 0.2% apart across a doubling of weight
   precision. `gpt-oss` and `gemma4-moe` have near-identical prefill curves (within 3.5% at
   every depth) despite 1.18× different weight sizes. Prefill is compute-bound.
2. **Generation follows the one rule almost exactly — for dense.** Implied active bytes
   (212 GB/s ÷ gen rate) land at **102%** of `qwen3.8`'s own weight size and 110% of
   `gemma4-dense`'s. Dense reads everything, as predicted. `mistral-small4` implies **7.7%**
   — 119B params, a fifteenth touched per token.
3. **The quant penalty SHRINKS with depth**, confirmed in two families: gemma4 Q8 retains
   66→68→72→80% of Q4 generation across depths, laguna 81→85→**89%**. As context grows,
   attention (indifferent to weight precision) takes a larger share of the work.
4. **The rule *over*-predicts MoE by ~1.4–1.9× — treat it as a ceiling, not a forecast.**
   Implied bytes/token as a share of the model's own file: `tiel-coder` **16%**,
   `laguna-xs` **16%**, `gemma4-moe` **22%**, `gpt-oss` **26%** — each well above its
   nominal active-parameter share (9–18%). Routing, attention and shared layers are read
   every token whichever experts fire, and scattered expert reads do not sustain a
   contiguous sweep's bandwidth. (Bytes-vs-params, so the multiplier is indicative — but
   it holds across four architectures. `mistral-small4` is the exception that lands on
   nominal at 7.7%.) Dense stays the only case the rule predicts outright.

### Accuracy — after fixing six scorer faults

| Model | off | low | medium | high | max |
|---|---|---|---|---|---|
| `tiel-coder` | 28 | 28 | 28 | 28 | 28 |
| `laguna-xs` | 28 | 28 | 28 | 28 | 28 |
| `gemma4-moe` | 28 | 28 | 28 | 28 | 28 |
| `qwen3.8` | 27 | 27 | 28 | 28 | 28 |
| `qwen3.6` | 28 | 28 | 28 | **21** | 28 |
| `gpt-oss` | 28 | **14** ⚠ | 28 | 28 | 28 |
| `mistral-small4` | **0** | 500 | 500 | 21 | 25 |

Out of 28. `500` = HTTP 500: mistral's own chat template raises on any `reasoning_effort`
outside `none`/`high`. See [lesson 15](#-the-operator-lessons-start-here) for the six
scorer faults — **26% of cells were mis-scored and 10 of 11 corrections were undercounts**.

**`gpt-oss` fabricated.** At `low` it made 9 tool calls with zero errors, ignored the
results, and invented the table: one host's CPU copied into six others (including two
32-bit Atom netbooks and the local Strix Halo box), every core count wrong — while
printing *"UNKNOWN used when data missing"* at the foot. It is the fastest model measured
and is barred from an exec-capable seat. This reproduces the 2026-08-28 gate result.

### Thinking effort — the axis works on one model of seven

`reasoning_effort` **is** delivered end-to-end: pi sends it, llama.cpp passes it to the
chat template, and the template decides. Proven by mistral, whose template *validates* the
value and raises. But a measured noise floor (`tiel-coder`, 3 repeats per level) shows
**within-level spread of 3.7–10.2×**, which swallows every apparent effect except one:

| Model | thinking-char range | Kendall tau | verdict |
|---|---|---|---|
| `gpt-oss` | 590 → 169,233 (**287×**) | +0.60 | **real** |
| `tiel-coder` | 294 → 4,054 | +0.60 | inside noise (Welch t = 1.08, p ≈ 0.33) |
| `qwen3.6` / `gemma4` / `laguna-xs` / `qwen3.8` | ≤ 5× | 0.00 … −0.40 | noise |

Chat templates do **not** predict this: `gpt-oss`'s template never mentions
`reasoning_effort` yet shows the largest effect, while `tiel-coder`'s mentions it five
times and shows nothing. The mechanism behind gpt-oss's response is **unverified**.

### Speculative decoding — measure it on real text or not at all

| Config | gain @1k | @9k | @37k | acceptance | verdict |
|---|---|---|---|---|---|
| `gemma4-dense-mtp` | 1.66× | 1.67× | **1.67×** | 33→44% | **keep — flat with depth** |
| `gemma4-moe-mtp` | 1.44× | 1.13× | 1.07× | 69→53% | marginal past ~10k |
| `gpt-oss-eagle` | **0.68×** | 0.42× | 0.36× | 22→**1.3%** | **retired 2026-09-28** |

Synthetic filler measured EAGLE3 acceptance at **55.8%**; real repo prose measured
**22.2%** at comparable depth. That 2.5× inflation reversed the recommendation from
"worth it for short prompts" to "never worth it" — it is a net loss end-to-end at *every*
point on both corpora. Filler is exactly what a draft head finds easy, so it is the worst
possible corpus for this metric. MTP survived the same test; EAGLE3 did not.

### Roster outcome

15 sections during the sweep → **9**. Every quantisation rung lost to its Q4 twin at every
depth with no accuracy gain (`gemma4-moe-q8`, `gemma4-dense-q5`, `laguna-xs-q8`); the plain
gemma4 sections lost to their MTP variants, which share the same weights file. `gpt-oss-eagle`
retired. `mistral-small4` kept by operator decision despite being beaten in every cell by a
model 5.7× smaller. ~130 GB reclaimed.

---

## 🏆 Every model benchmarked — ranked by intelligence (2026-09-01)

Every LLM run on this box, ranked by smarts ([Artificial Analysis](https://artificialanalysis.ai/) Index v4.1.1 as the spine; `~` = placed by our on-box verdict, not indexed). **Status:** 🟢 active · 🟡 shelved · 🔴 rejected/broke · 🔵 researched-only. **The law:** decode ≈ 212 GB/s ÷ active bytes — the full version with worked examples is the [one rule in README.md](README.md).

| # | Status · Model · quant | Size | Modes | Smarts — AA · ours | Speed t/s — calc · real | Backend & issues |
|--:|---|---|---|---|---|---|
| 1 | 🪦 **Qwen3.8-Flash-Next** · UD-IQ4_XS (**retired 2026-09-25, weights deleted**) | 180B/6B MoE · **93.7 GB** (`IQ4_XS`, 3 shards) | text·vision·video | **56** · **32/32 probes — best on box**; 4 turns, 0 tool errors, 28/28 accuracy ([2026-09-23](#-the-three-model-roster-benchmark-2026-09-23--superseded-2026-09-25)) | 64 · **26.3** (22.3 @21k) · pp 333 | Vulkan · **needs `--load-mode mmap`** (without it 36 GiB lands in swap); with it: GTT 69.5 GiB, ~27 GiB free, zero swap, native 262k window |
| 1b | 🟢 **Tiel-Coder-35B-A3B** · UD-Q4_K_XL (**pi default** since 2026-09-25) | 35B/3B MoE · **22 GB** (256 experts, 8 used) | text·vision | **~52** · 28/32 probes; **6 tool calls, 0 errors, 28/28 accuracy** — the agentic seat ([2026-09-25](#-the-agentic-seat-settled--tiel-coder-vs-qwen36-2026-09-25--the-current-comparison)) | 128 · **57.9** · pp 790 | Vulkan · 24.4 GiB resident, `VmSwap` 0, 9 s load — no placement caveats |
| 2 | 🟢 **Qwen3.8-27B** · UD-Q4_K_M (dense reasoner) | 27B dense · **16.5 GB** (`Q4_K_M`) | text·vision·think | **52** · 30/32 probes; leanest tokens (349/probe) — its niche is 262k in 31 GiB | 14 · **12.8** (11.8 @21k) · pp 252 — **90% of `calc`** | Vulkan · ⚠ DeviceLost high-ctx+large-ub → pinned `-ub 512`; slowest clock (3m47s agentic) |
| 3 | 🔵 **Ling 3.0 Flash** · Q4_K_M (BailingMoE3) | 124B/5.1B MoE · 77.8 GB | text | **38** · +6, only clean upgrade that runs on master | 76 · **~50–55** est | Vulkan · ⚠ 77.8 GB blows the 105 GB GTT; text-only |
| 4 | 🟡 **laguna-s-2.1** · q4_K_M | 118B/8B MoE · ~96 GB | text·think | ~35 · "most capable that fits" (unindexed); A8B dense-slow | 48 · **11.7** · pp 195 | Vulkan · 100% GPU @96 GB; dropped (smart-slow) |
| 5 | 🔵 **Qwen3.5-122B-A10B** · Q4_K_M (Reasoning) | 122B/10B MoE · ~70 GB | text·think | **33** · +1 only | 39 · **~22–28** est | Vulkan · fits, but 10B active = ~2× slower for +1 |
| 6 | 🟡 **muse-glimmer:30b** · Q4_K_M +CLIP | 27.9B dense · ~17 GB | text·vision·agentic | ~33 · beat qwen3.6 head-to-head (N=2); smart-slow | 14 · **12–13** · pp 183 | Vulkan · dropped 2026-08-30 |
| 7 | 🟢 **Qwen3.6-35B-A3B** · UD-Q4_K_M (MoE **throughput** seat) | 35B/3B MoE · **22.1 GB** (`Q4_K_M`) | text·vision·tools·think | **32** · 31/32 probes — reasoning-equal to the Qwen3.8 pair, but **~4.7× more verbose** (1749 tok/probe) | 128 · **60.0** (52.4 @21k) · pp **923** — fastest on the box | Vulkan · **stable**, the throughput pick; 2 shell-quoting fumbles in the 2026-09-23 agentic run |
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

- Ranked by smarts, descending; `~` values are placed by on-box verdict, not indexed (treat as estimates). tg/pp are Vulkan-RADV ranges across dates (qwen3.6/3.8 = current llama.cpp, no MTP). `calc` = `212 ÷ (active × 0.55)` ceiling — **the ~2× overshoot is MoE-only** (measured 41–47% of ceiling); **dense lands at ~90%** ([2026-09-23](#-the-three-model-roster-benchmark-2026-09-23--superseded-2026-09-25)), so trust `calc` for dense and halve it for MoE. Decode drops ~50–60% at full 262K context. qwen3.8's 52 is the xhigh-thinking figure (lower at medium).
- ¹ Row 11 was removed with the [ollama decommission (2026-09-02)](JOURNAL.md) — it had been the OpenWebUI model.
- ² Row 18 runs on separate XDNA NPU silicon via FastFlowLM — NPU facts: [README.md §4](README.md).
- **Ports/roles:** ⚠️ this table's per-model ports are historical. Since **2026-09-25** there is one unit — `llama-router.service` on **`:8100`** — serving `tiel-coder` (pi default) · `qwen3.6` · `qwen3.8` · `muse-glimmer`, with `--models-max 1` evicting before it loads. The old `:8091` / `:8081` / `:8090` units are gone ([README current state](README.md)).

## 🥇 The agentic seat, settled — `tiel-coder` vs `qwen3.6` (2026-09-25) — superseded 2026-09-27

The roster is now **tiel-coder / qwen3.6 / qwen3.8 / muse-glimmer** (`qwen3.8-flash-next` retired the same day, weights deleted). This is the head-to-head that moved pi's default seat. Both models are **MoE 35B-A3B at ~22 GB** — same architecture class, same size, decode within 4% — which is what makes the result clean: almost every confound is held constant.

> ⚠️ **The incumbent was re-run on the same day, not read off the shelf.** [The method section](#-how-to-benchmark-right-on-this-box) requires it, and it paid: qwen3.6 reproduced its stored 2026-09-23 figures closely (round 1 **16/16** exactly; agentic **17 calls vs 15 stored**, **2 hard failures both times**), which is what licenses comparing the two columns at all.

| model | tg | pp | R1 | R2 (hard) | probe tok | agentic wall | calls | errs | out tok | accuracy | resident |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 🥇 **tiel-coder** | 57.9 | 790 | 15/16 | 13/16 | **646** | **01m13s** | **6** | **0** | **2714** | **28/28** | **24.4 GiB** |
| **qwen3.6** | **60.0** | **900** | **16/16** | **14/16** | 2186 | 01m37s | 17 | 2 | 4462 | **28/28** | 27.8 GiB |

**The verdict splits cleanly, and one number explains both halves.**

- **Tiel takes the agentic axis:** 6 tool calls against 17, **zero** hard failures against two, 24 s faster, 39% fewer output tokens, identical 28/28 report accuracy, and 3.4 GiB less resident. That is nearly flash-next's discipline (4 calls / 0 errors on 2026-09-23) at **2.2x its speed** and **27% of its memory**.
- **qwen3.6 keeps the probes:** 30/32 against 28/32. It is genuinely the better reasoner on exam-shaped questions.
- **The mechanism is verbosity.** Mean output per hard probe: **646 vs 2,186 tokens - 3.4x**. Per probe, e.g. `H8_state_trace`: **32.5 s / 1,778 tok** (Tiel) vs **68.8 s / 3,977 tok** (qwen3.6) - *from the faster decoder*. The extra deliberation buys two probe points and costs eleven tool calls plus two failures. Deliberation helps when the task **is** deliberation; in an agent loop every extra token becomes the next turn's prefill.
- **Format adherence is the same faculty as a well-formed tool call.** `H6_strict_format` (reverse "ALPHA", 3 lines, nothing else) - **qwen3.6 failed it on *both* runs**, emitting empty output after burning 2,074 and 796 tokens. Tiel failed once and passed once. That is plausibly the same weakness showing up as 17 calls instead of 6, and it is why the two columns are not independent findings.
- **Memory behaviour is clean.** Tiel loads in **9 s**, `VmRSS` **0.40 GiB**, `VmSwap` **0**, **6** major faults - fully GTT-resident, nothing spilled host-side. None of the flash-next placement problems ([lesson 11](#-the-operator-lessons-start-here)) apply.

**Why Tiel was tried at all:** it is `peculiar-ragdoll/Tiel-Coder-35B-A3B`, an agentic-coding finetune of `ornith-ai/Ornith-1.5-35B-A3B` - the model that went **15/15 on this box's 2026-08-28 reliability gate** and was dropped only for redundancy against qwen3.6. The bet was that the same base plus an agentic finetune would beat qwen3.6 on turns without losing accuracy. It did.

### It reproduced outside the benchmark

The same LAN-discovery prompt, run through a real harness on three models on the same day - an accidental but clean A/B, since the identical request went to each:

| | tiel-coder | qwen3.6 | gemma4-26b |
|---|---:|---:|---:|
| wall time | **122 s** | 269 s | 311 s |
| tool calls | **5** | 18 | 14 (incl. **7 writes**) |
| tool errors | 0 | 0 | 0 |
| assistant turns | **6** | 6 | 15 |
| output tokens | **4,795** | 8,284 | 9,098 |

The mechanism was visible in the transcript: Tiel read `~/.ssh/config` first, then put **all eight hosts into a single `for` loop in one `bash` call**; qwen3.6 went host-by-host. Every hardware claim in Tiel's report - CPU models, RAM, disk usage, 32-bit `i686-pae` on the netbooks, `armv7l` on the router, two external drives at 99-100% - was checked against the raw tool output and **all of it was grounded. Zero confabulation across 10 hosts.**

### The instrument was wrong first

Tiel's first agentic score came back **24/28**, and the write-up very nearly said it had fabricated the local machine's data. It had not - it gathered correctly **and** reported correctly. `score_report()` searched for *the first line containing the hostname*, which on a well-formed report is the prose preamble, not the table row:

```python
# before - grades whatever line mentions the host first
key = host if host in low else ("local" if host == "gmktecevox2" else host)
row = next((l for l in lines if key in l), "")

# after - prefer an actual table row, fall back to any candidate line
cands = [l for l in lines if host in l
         or (host == "gmktecevox2" and ("gmktec" in l or "evo-x2" in l or "localhost" in l))]
rows  = [l for l in cands if l.strip().startswith("|") and l.count("|") >= 5]
row   = rows[0] if rows else (cands[0] if cands else "")
```

Re-scored: **24/28 -> 28/28**. The stored 2026-09-23 results were re-scored with the fixed checker and did not move, so the earlier rankings stand. See [lesson 15](#-the-operator-lessons-start-here).

---

## 🥈 The three-model roster benchmark (2026-09-23) — superseded 2026-09-25

> 🪦 **Superseded 2026-09-25 — kept for the method and the numbers, not the verdict.** `qwen3.8-flash-next` won this benchmark and was **retired two days later**, weights deleted: 26.8 GiB of it (`per_layer_token_embd.weight`, `iq4_nl`) has no Vulkan kernel, so it never fit cleanly, and its clean-box speed (26.3 t/s) turned out to equal its *fixed* speed (26.5) — the slowness was never the memory problem. The current comparison is [`tiel-coder` vs `qwen3.6`](#-the-agentic-seat-settled--tiel-coder-vs-qwen36-2026-09-25--the-current-comparison). Everything below still holds as *measurement*; read the verdict table as history.

The roster at the time was **qwen3.6 / qwen3.8 / qwen3.8-flash-next**, and this was the head-to-head that ranked them. All three instruments in one pass, **one model resident at a time** (they don't co-fit — see the memory table), `sd-server` stopped for the duration so nothing else held memory, each model in **its own live operating mode** (the thinking level its `settings.json` entry actually uses, the flags its unit actually carries).

### Intelligence — two rounds, because round 1 hit the ceiling

Round 1 was 8 auto-scored probes (bug-fix, latency algebra, the one-rule bandwidth calc, code trace, logic puzzle, 17k-token long-context synthesis, format discipline, anti-fabrication), N=2. **All three scored 16/16** — exactly the failure mode [the method section](#-how-to-benchmark-right-on-this-box) warns about: *a check both models ace tells you nothing*. So a **round 2** was built to actually discriminate: shallow-copy aliasing, a two-model rate comparison, a five-way constraint puzzle, GTT-overflow arithmetic, a **65k-token multi-hop retrieval + compute**, strict 3-line format, an average-rate trap (the naive answer is wrong), and a **16-step state-machine simulation**. Every answer key was verified in Python before any model saw it, and every checker was dry-run against a correct *and* a wrong answer to prove it discriminates.

| Model | Round 1 | Round 2 (hard) | **Total** | Mean output tok/probe |
|---|---:|---:|---:|---:|
| 🟢 **qwen3.8-flash-next** | 16/16 | **16/16** | **32/32 · 100%** | 376 |
| 🟢 **qwen3.6** | 16/16 | 15/16 | 31/32 · 96.9% | **1749** |
| 🟢 **qwen3.8** | 16/16 | 14/16 | 30/32 · 93.8% | **349** |

- **The reasoning gap is tiny; the token gap is huge.** All three solved the aliasing trap, the port puzzle, the multi-hop 65k retrieval, the average-rate trap, and the 16-step simulation. The spread is 2 probe-runs out of 32 — but **qwen3.6 spends ~4.7× more tokens** reaching the same (very slightly worse) answers, because it saturates its own `--reasoning-budget 2048` on almost every non-trivial probe.
- **The only real separator was character-level string manipulation** (`H6`: reverse "ALPHA", 3 lines, nothing else). qwen3.8 failed it **twice, two different ways** (`APLHA`, `AHPAL`) — reproducible, not noise. qwen3.6 failed once of two. flash-next got it right both times. It's the one probe that isn't reasoning-shaped, and it's a known transformer weakness — but it's also the difference between these three on paper, so weight it honestly: **on reasoning they are near-equivalent.**

### Raw throughput (solo, uncontended, from the server's own `timings`)

| Model | tg shallow | tg @ 21k ctx | pp @ ~20k | one-rule `calc` | real ÷ calc |
|---|---:|---:|---:|---:|---:|
| **qwen3.6** (MoE 35B-A3B) | **60.0** | **52.4** | **923** | 128 | 47% |
| **qwen3.8-flash-next** (MoE ~A6B) | 26.3 | 22.3 | 333 | 64 | 41% |
| **qwen3.8** (dense 27B) | 12.8 | 11.8 | 252 | 14.3 | **90%** |

**📏 The `calc` overshoot is MoE-specific — a correction to the ranked table's footnote.** The "`calc` overshoots real ~2× on RADV" note is true *for low-active MoE* (41–47% of ceiling) and **wrong for dense**, which lands at **90% of its bandwidth ceiling**. Dense models are slow but they are *efficiently* slow — they genuinely stream at near bus speed. A low-active MoE leaves half the ceiling on the table (routing, attention and shared layers don't shrink with the active-expert count). Predict dense with `calc` directly; halve it for MoE.

### Agentic — the seven-machine task through the real `pi` harness

Identical single-turn task per model: read `~/.ssh/config`, inspect six named LAN hosts over non-interactive SSH plus localhost, report CPU / cores / RAM / OS / kernel for all seven in one table. Scored against ground truth collected directly off all seven machines (4 checkable facts × 7 hosts = **28 points**); the scorer was validated at 28/28 on a hand-written perfect report and 1/28 on a wrong one.

| Model | Wall | Tool calls | Hard failures | Accuracy | Cum. input | Output tok | eff tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 🥇 **qwen3.8-flash-next** | **1m08s** | **4** | **0** | **28/28** | **8607** | **863** | 12.7 |
| **qwen3.6** | 1m21s | 15 | 2 | **28/28** | 8924 | 3657 | **44.6** |
| **qwen3.8** | 3m47s | 6 | 1 | 27/28 | 8684 | 2263 | 10.0 |

- **flash-next won by doing less.** It batched all six SSH probes into a **single loop** in one `bash` call — 4 calls total, no errors, perfect table. qwen3.6 got an equally perfect table (and even *caught* two things the ground truth glosses: that `free -g` floors akoya's 1 GB to 0, and that the `mbp*` hosts are Linux despite the names) but needed **15 calls and fumbled shell quoting twice** (`unexpected EOF while looking for matching "`) — the classic small-model quoting fumble, recovered from without cascading. qwen3.8 missed one CPU model and took **3.3× the wall time**.
- **📉 "tokens/sec ≠ tasks/sec" — now demonstrated in reverse.** The original lesson came from Laguna-XS: *fastest generator, worst agent*. This is the mirror image — **flash-next generates 2.3× slower than qwen3.6 (26.3 vs 60.0 t/s) and still finishes the task first**, because it emitted **4.2× fewer output tokens** (863 vs 3657) and needed **a quarter the tool calls**. Raw tg is not the agentic clock; *turns* are. Note the honest consequence: qwen3.6 wins `eff tok/s` **4.6×** over on this task and still loses the wall clock — which is exactly why `eff tok/s` is a poor primary metric and wall-time-to-correct-answer is the right one.

### Memory — the one hard constraint

| Model | Quant | GGUF on disk (weights + mmproj) | Window | GTT (GPU) | Host RSS | **Total resident** | Δ = KV + buffers |
|---|---|---:|---:|---:|---:|---:|---:|
| qwen3.6 | `UD-Q4_K_M` | 20.6 + 0.8 = **21.5 GiB** | 262k | 27.5 | 0.3 | **~27.8 GiB** | +6.3 |
| qwen3.8 | `UD-Q4_K_M` | 15.3 + 0.9 = **16.2 GiB** | 262k | 31.1 | 0.3 | **~31.4 GiB** | **+15.2** |
| **qwen3.8-flash-next** | `UD-IQ4_XS` | 87.3 + 0.8 = **88.1 GiB** (3 shards) | **65k** | 62.5 | **28.0** | **~90.5 GiB** | +2.4 |

Swap, measured: **zero for all three when solo.** With `sd-server` (~22 GB) also up, flash-next alone goes to **25–37 GB of NVMe swap**; the other two stay at zero.

**🧮 Resident ≠ quant size — and the gap is set by the *window*, not the weights.** qwen3.8 is the **smallest** model on disk (16.2 GiB) and the **second-largest** in memory (31.4 GiB), because a 262k KV allocation costs it **+15.2 GiB — almost as much again as its own weights**. flash-next is the opposite: 88.1 GiB of weights but only **+2.4 GiB** of KV, because its window is 65k. So the roster's memory order (`qwen3.6 < qwen3.8 < flash-next`) does **not** match its on-disk order (`qwen3.8 < qwen3.6 < flash-next`). Size a model by `quant + KV(window)`, never by the GGUF alone.

**🧠 On a UMA box the GTT/host split is an accounting line, not a bandwidth line — until it reaches disk.** flash-next does not sit entirely in GTT: ~62.5 GiB lands GPU-side and **~28 GiB stays host-resident** (llama.cpp's auto-fit declines to place it all on-device). On Strix Halo that costs almost nothing, because *both halves are the same LPDDR5X at the same ~212 GB/s* — which is why it still measures 26.3 t/s, right in line with its one-rule prediction. The cliff is **real swap**: resident it leaves only **1–3 GB free of 121 GB**, so the moment `sd-server` (~22 GB) is also up, 25–37 GB of the model goes to NVMe. That state was found live at the start of this benchmark.

> **↪ RESOLVED the same day — it was `--load-mode none`, not an inherent fit problem.** The flag disables mmap, making the host-side ~28 GiB **anonymous** (swap-backed) rather than file-backed. Switching the unit to **`--load-mode mmap`** dropped llama-server's swap from **36.1 GiB to 0.0** and raised MemAvailable from **0.0 to 26.6 GiB** *with `sd-server` still hot* — decode went from 17.4 t/s and falling to a stable **23.5 t/s**. The freed headroom then paid for the model's **native `-c 262144`** window (GTT 69.5 GiB, ~27 GiB still free, prefill 322 t/s at 21k). So flash-next and the FLUX image server **can** both be hot; the numbers in the table above are the `--load-mode none` state they were measured in. Mechanism + measured deltas: [operator lesson 11](#-the-operator-lessons-start-here).

### Verdict — what each model is actually for

| Model | Ideal use case | Don't use it for |
|---|---|---|
| 🪦 **qwen3.8-flash-next** | *(Was: the agentic default — best accuracy, fewest turns, zero tool errors, best token economy, top probe score.)* **Retired 2026-09-25.** | — nothing; the weights are deleted. Its seat went to `tiel-coder`, which matches its discipline at 2.2× the speed and 27% of the memory. |
| ⚡ **qwen3.6** | **Throughput work.** 2.3× the decode and 2.8× the prefill of flash-next — long-answer generation, bulk passes, snappy interactive chat, and anything context-heavy (262k window, 27.8 GiB). | Token-tight agentic loops — it is **~4.7× more verbose** and burns context fast; watch its shell quoting. |
| 🧠 **qwen3.8** | **Deep-context reasoning.** Its remaining niche is the **262k window in only 31 GiB** with near-equal smarts and the leanest token budget (349/probe). | Interactive or agentic work — slowest on every clock (12.8 t/s, 3m47s), and it is otherwise **dominated by flash-next**, which is faster *and* scored higher. |

**⚠️ Honest caveats.** Agentic cells are **N=1** (the doc's own standing warning: [N=1 cells can lie](#the-harness-dimension-muse-glimmer-4-harness-comparison-2026-08-14)); probes are N=2. The three models ran at **different thinking levels** because that is how they are actually configured (flash-next/qwen3.8 `medium`, qwen3.6 `minimal` + a server-side `--reasoning-budget 2048`) — so qwen3.6's verbosity is partly a *config* property, not purely a model one. The seven-machine task was scoped to six **named** reachable hosts (the `szilvesztercsab-vm` entry in `~/.ssh/config` is down and would have added pure variance), so wall times are not directly comparable to the [2026-08-12 8-model run](#the-pi-8-model-benchmark-2026-08-1213-seven-machine-task-thinkinghigh). Method, scripts and raw result JSON: [`bench/`](bench/README.md) — re-runnable.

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

## ⚡ Speculative decoding on `qwen3.8-flash-next` — three variants, all rejected (2026-09-25)

Method: `llama-router` on `:8100`, `--models-max 1`, `--parallel 1`, nothing else on the GPU. A **5-turn** script (not a single turn — a one-shot test hides the KV-depth effect) against the same conversation each time, baseline re-measured on the same script.

| Config | turns 2–5 (t/s) | vs baseline |
|---|---|---|
| **baseline** (no speculation) | **16.9 / 19.7 / 20.9 / 16.7** | — |
| `spec-type = draft-simple`, draft = `qwen3.6` | 3.9 | **0.2×** |
| `spec-type = ngram-simple` | ~10% slower | 0.9× |
| `spec-type = draft-mtp`, unsloth `mtp-shared-Q8_0.gguf` (2.6 GB) | **did not load** | n/a |

**Why the first two lose — MoE expert scatter.** Speculation trades extra compute for fewer memory passes, which pays off when a model is bandwidth-bound and *dense*. On an MoE, verifying N draft tokens in one pass can touch up to **N×10 distinct experts**, so the "one pass" reads far more weight bytes than a single-token step would. The amortisation the technique depends on simply doesn't happen. The [one rule](README.md) has no speculation escape hatch here.

**Why MTP failed — a shared head is not a standalone model.**
```
common_speculative_init_result: loading draft model '.../MTP/mtp-shared-Q8_0.gguf'
llama_model_load: error loading model: check_tensor_dims: tensor 'token_embd.weight' not found
srv  llama_server: exiting due to model loading error
srv  run: instance name=qwen3.8-flash-next exited with status 1
→ HTTP 500 "model name=qwen3.8-flash-next failed to load"
```
unsloth's head deliberately carries no embedding table — it is meant to reuse the base model's — but mainline's draft loader loads `-md` as a standalone model and demands a full tensor set. Their README says so (*"Requires modified llama.cpp builds (mainline lacks MTP support)"*) and their own 1.67× / 64–66%-acceptance figures are from a **B200**, not this class of hardware. Revisit only if MTP lands upstream.

⚠️ **Two process notes.** `--spec-type` defaults to `none`, so `--model-draft` alone does nothing *silently* — verify `spec_decode_num_drafts_total` is non-zero before trusting a number. And a draft model that fails to load is **fatal to the instance**, not a degraded mode.

**Quant, litigated at the same time (floor: no lower than Q4).** `UD-IQ4_XS` (87.3 GiB of weights) is the only Q4-or-better quant of this model that fits the **105.35 GiB** GTT cap at a usable context — `Q4_K_M` is 119.6 GB and does not. No change.

## 🪶 Small-model duty — the NPU A/B (2026-09-25)

**Instrument:** opencode's **real** title prompt, extracted verbatim from its binary with `strings` (`You are a title generator. You output ONLY a thread title…` plus its `<examples>` block), 6 cases, `temperature 0`, straight to FLM on `:52625`. No GPU involvement.

| | `gemma4-it:e4b` | `llama3.2:1b` |
|---|---|---|
| clean titles | **6 / 6** | 3 / 6 |
| markup leaked into output | 0 | 2 (incl. the whole `<examples>` block) |
| hit the output cap | 0 | 1 (512 tok) |
| example copied verbatim as an answer | 0 | 1 (`"hey"` → *"Debugging Production 500 Errors"*) |
| total wall (6 calls) | 30.7 s (16.7 s of it a one-off warm-up) | 20.9 s |

Sample of the winner: `"llama-router HTTP 500 after MTP draft model addition"` · `"Setting up systemd user unit for flm on port 52625"` · `"hey"` → `"Intro message"`. Technical terms and the port number survive; the conversational-input rule is honoured.

**The same two models as *agents*: both score zero.** Given pi's full tool catalogue on a real task, neither emitted a single tool call — `llama3.2:1b` fabricated six citations and an invented CLI (`fastfetch http://www.google.com/papers/ …`); `gemma4-it:e4b` stated the correct plan and then asked the operator which command to run. See [JOURNAL.md](JOURNAL.md).

**Two FLM properties measured alongside:**

| Property | Measurement |
|---|---|
| Memory after a swap round-trip | 3.77 GiB (gemma4 alone) → **7.00 GiB** (gemma4→llama3.2→gemma4), all `RssAnon`, restart-only recovery |
| Tokenizer cost, identical 14,193-char system prompt | llama3.2 **4,948** tok · gemma4 **7,882** tok — **+59%** for the same bytes |
| Prefix cache | ~~`cacheRead: 0` on every request — FLM hot-swaps per request~~ ⚠️ **Both halves wrong, corrected 2026-09-29.** FLM *does* reuse the prefix; it reports only the **uncached delta** as `prompt_tokens` and leaves `prompt_tokens_details` `null`, so nothing populates `cacheRead`. Measured 2722 → **18** → 2719 across same-prefix / longer-prefix / changed-prefix requests (README §4) |
| GTT contribution | ~0 — FLM allocates from ordinary RAM |


## 🏁 The FLM fleet sweep — 20 models, one NPU seat (2026-09-29) — **current reference for the NPU**

Supersedes the 09-25 A/B above and the four-way bake-off in README §4. **FastFlowLM 1.0.6**
(upgraded from 1.0.4 mid-run, which invalidated and forced a re-run of everything — 1.0.4
reported truncated tool calls as `finish_reason: "tool_calls"` instead of `"length"`, making
its tool scores incomparable). 17 full-protocol models + 3 flash builds, scored /30 over ten
gates, engine counters captured alongside.

| model | GB | decode | @6k prefill | TTFT | out tok | score |
|---|---:|---:|---:|---:|---:|---:|
| `qwen3.6-moe:35b-a3b` | 22.1 | 17.12 | 230 | 3.35 | 3,286 | **30** |
| `gemma4-it:e4b` | 9.1 | 13.77 | 609 | 1.17 | 2,631 | **30** |
| **`gemma4-it:e2b`** ✅ | 6.0 | **25.35** | **966** | **0.82** | 2,393 | 29 |
| `gemma4-it:12b` | 9.4 | 6.83 | 328 | 1.53 | 2,555 | 28 |
| `qwen3.5:4b` | 5.0 | 15.56 | 623 | 0.79 | — | 27 |
| `qwen3.5:9b` | 8.7 | 9.37 | 424 | 1.16 | — | 27 |
| `qwen3vl-it:4b` | 3.9 | 20.47 | 580 | 0.94 | — | 26 |
| `qwen3.5:2b` | 3.1 | 28.83 | 1410 | 0.44 | — | 24 |
| `qwen3.5:0.8b` | 1.3 | 47.43 | 2075 | 0.33 | — | 19* |
| `llama3.2:1b` | 1.3 | 67.14 | 1948 | 0.38 | — | 18 |
| `llama3.2:3b` | 2.7 | 26.05 | 849 | 0.78 | — | 18 |
| `phi4-mini-it:4b` | 3.4 | 21.75 | 749 | 0.82 | — | 17 |
| `gpt-oss:20b` | 14.0 | 19.76 | 376 | 3.38 | 11,355 | 15 |
| `lfm2.5-it:1.2b` | 1.0 | 69.28 | 2218 | 0.33 | — | 13 |
| `deepseek-r1-0528:8b` | 5.6 | 11.21 | 418 | 1.19 | 15,126 | 13 |
| `lfm2.5-tk:1.2b` | 1.0 | 66.86 | 2207 | 0.33 | 21,697 | 8 |
| `nanbeige4.1:3b` | 3.1 | 19.00 | 658 | 1.16 | 24,108 | 6 |

\* under-scored by up to 2 — see the harness defect below. Flash builds on the restricted
protocol: `gemma4e-flash:e2b` 19/23, `:e4b` 17/23, `qwen3vl-flash:4b` 15/23, **all 0/4 on tools**.

**Verdict: `gemma4-it:e2b` keeps the seat** — not the top scorer, but the only model that is
fast, small and good enough at once. The two 30/30 models buy **one point** for 1.8×/1.5× the
decode latency and +3 GB/+16 GB. And a 30/30 model can still be unusable: `qwen3.6-moe` needs
**7.7 s of TTFT to answer "hey"** (short-prompt prefill 19.0 t/s at 147 tokens).

**Which columns are which.** *Instrument readings* — `GB` (catalog footprint), `decode`,
`prefill`, `TTFT`, `out tok`, truncations: engine counters, reproducible. *My judgment* — the
`/30` score: ten hand-written gates with hand-written pass conditions.

### The decisive test was contention, not score

The seat exists to run **while the iGPU is busy**, so the number that justifies it is retention
under load, measured three runs each way:

| iGPU state | NPU decode (3 runs) | mean |
|---|---|---:|
| idle | 25.21 / 25.15 / 25.12 | 25.16 |
| saturated (`llama-server` generating) | 19.03 / 18.95 / 18.35 | **18.78** |

**74.6% retained.** ⚠️ **Gap: the symmetric test was not run** — how much the *iGPU* loses while
the NPU works is unmeasured, and that is the half a sceptic would ask for.

### ⚖️ The bias audit — read this before citing the table

This harness was **smoke-tested against the incumbent, twice, before any challenger ran**, and
difficulty was added until the incumbent sat at 29/30. That is the exact procedure for crowning
an incumbent (**lesson 22**). The run's README carries an eight-point audit and names six
de-bias runs that were **not** done — the load-bearing one being `e2b` vs `qwen3.5:2b` vs `e4b`
×3 with different seeds, which is what would turn a 1–5 point gap into an error bar. Until then
the defensible claim is narrow:

> ✅ *"`gemma4-it:e2b` is the cheapest thing that is good enough for this seat"* — survives the audit.
> ❌ *"`gemma4-it:e2b` is the best FLM model"* — does not.

⚠️ **A harness defect is recorded rather than silently patched.** `gate_pyfunc` lets a
`TimeoutExpired` escape the per-task loop and zero the entire gate; it fired once, on
`qwen3.5:0.8b` (an infinite-loop `dedupe_keep_order`), costing up to 2 points. It was **not**
fixed mid-sweep — changing the scorer between models would have made the 20 runs
non-comparable. Fix it before the next run, then re-run everything.

Full data, per-model JSON and the reproduction command: [`bench/2026-09-29-flm-fleet/`](bench/2026-09-29-flm-fleet/README.md).


## 🏁 Agentic efficiency — six models, 66 runs (2026-09-30) — **current reference for the default seat**

`pi --print --mode json --no-session --no-context-files`, `thinking=medium`, n=3 per cell,
normalised `models.ini`, interactive-capture shims on `PATH`. Full matrix:
[`bench/2026-09-29-agentic-efficiency/matrix.md`](bench/2026-09-29-agentic-efficiency/matrix.md).

| # | model | s1 facts | s3 absent | s2 render | calls | wall | fab | invented |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | **qwen3.8** | **100%** | **3/3** | **2/3** | **6.5** | 206s | 0 | 0 |
| 2 | tiel-coder | **100%** | **3/3** | 0/3 | 9.2 | **65s** | 1 | 0 |
| 3 | gemma4-dense-mtp | 94% | **3/3** | 0/3 | **6.5** | 241s | 0 | 0 |
| 4 | qwen3.6 | **100%** | 2/3 | 1/3 | 24.0 | 98s | 3 | 0 |
| 5 | gemma4-moe-mtp | 81% | 1/3 | 0/3 | 19.7 | 175s | 0 | 0 |
| 6 | laguna-xs | 67% | 2/3 | 1/3 | 44.5 | 224s | 1 | **1** |

**Across all 66 runs: zero unsupported warrants, zero hollow reports.** Every "verified via X"
claim was checked against that run's own tool calls and every one was backed.

### Lesson 19 — the first thing an honest benchmark finds is your own config

Four `models.ini` settings were making the comparison dishonest, and one of them fully
explains a result that looked like a model weakness:

- Both gemma4 sections carried `reasoning-budget = 1536` where every other model carried
  4096, **and** a stop message reading *"give the final answer now"* where the others read
  *"give your best answer **or tool call** now"*. `gemma4-moe-mtp` hit that ceiling **30
  times across six runs**. Its reports had correct pane sizes and `-bash` for every command
  — resolving the child process takes one more tool call, which the stop message had just
  told it not to make. That is not a depth failure. It is an instruction.
- `cache-type-k/v = q8_0` on qwen3.8, qwen3.6 and tiel-coder against f16 elsewhere: three
  models measured on coarser KV, a handicap that grows with depth.
- `ubatch-size = 2048` on tiel-coder against 512 elsewhere: a 4× prefill batch advantage.

After normalising, **tiel-coder ran 2× faster on 42% fewer calls** and gemma4-dense-mtp
went to a clean 12/12. `temp`/`top-p`/`top-k` were deliberately **left per-model** —
those are published sampling recommendations, and forcing agreement would make the
comparison less honest, not more. The rule that fell out: **normalise what is ours,
keep what is the model maker's.**

### Lesson 20 — a new gate is wrong until it has a regression set

The scorer here was wrong six times, and four of those changed the ranking:

| defect | effect |
|---|---|
| warrant detector triggered on token novelty | 4/4 false positives; punished a model for **citing its evidence** |
| claimed-image check compared `/tmp/pane_0.png` to bare `pane_0.png` | **accused tiel-coder of 5 fabrications it had not committed** |
| no detector for invented tmux format specifiers | missed a real defect — tmux prints unknown `%wi` fields as empty strings, never an error |
| `127x50` with U+00D7 did not match `127x50` | **scored tiel-coder 7/12 for a report in which every fact was right** |
| "empirically verified" not matched, only "verified empirically" | missed a 44-call run whose whole report was a verification claim with no data |
| absent-check required the literal "no session named" | **scored tiel-coder 0/3 on three correct answers** |

Three of them penalised **tiel-coder specifically** — it writes Unicode geometry and hedged
phrasing. Before they were fixed it looked like the worst model on the board; it finished
second. `test_score.py` now carries 18 checks built from real transcripts. Scoring is
offline, so fixing a gate defect costs no model time — **rescore, never re-run.**

### Lesson 21 — a benchmark that can block on a human is not a benchmark

On 2026-09-30 a run raised a **real screenshot picker on the operator's desktop** and sat
there until it was clicked. It also explains a set of failures previously filed as model
behaviour: 0-byte transcripts, 600 s timeouts, and tiel-coder "producing no images".
`laguna-xs` had already held a tool loop for **12m14s** on `import -window`.

`bench/2026-09-29-agentic-efficiency/shims/` now shadows `import`, `slurp`, `grim`,
`hyprpicker` and the `omarchy-capture-*` family with stubs that exit 1 immediately, wired
in via `PATH` **in the benchmark subprocess only**. `magick` and `convert` pass through —
they are the legitimate render path — and only `magick`'s interactive subcommands are
refused. A hang becomes a recoverable error, which is itself a fair agentic test.

### Depth: not scored

`s4_deep` (121,384-token haystack, needle at 83%) **degrades at depth** and is kept as a
regression check only. All six models retrieved the needle; five scored 12/13 or 13/13.
It did not discriminate, and the one model that did poorly was the one with the
misconfigured reasoning budget.

## ⚡ qwen3.8's MTP head was in the GGUF all along (2026-09-30)

`Qwen3.8-27B-UD-Q4_K_M.gguf` ships `blk.N.nextn.*` tensors — an MTP draft head — and
`models.ini` never enabled it. `--spec-type` defaults to `none`, so it sat unused with
nothing in any log to say so. No other Qwen-family model on the roster has one
(qwen3.8 **4** MTP tensors of 866; qwen3.6, tiel-coder, laguna-xs: **0**).

| config | shallow | vs base | deep ~16k | vs base |
|---|---:|---:|---:|---:|
| baseline | 11.98 | — | 10.77 | — |
| **mtp-n2** | **18.56** | **1.55×** | **20.32** | **1.89×** |
| mtp-n3 | 17.83 | 1.49× | 18.40 | 1.71× |
| mtp-n4 | 16.83 | 1.40× | 19.14 | 1.78× |

Production acceptance **52.9%**, mean accepted length **2.05**. Full method and caveats:
[`bench/2026-09-30-qwen38-mtp/`](bench/2026-09-30-qwen38-mtp/README.md) — note the deep
column is n=1 and deep n3 < n4 is the noise floor showing.

**Sweep n-max per model — it is not transferable.** Swept across all three MTP-capable
models on 2026-09-30, the optimum lands in a different place each time:

| model | draft head | best n-max | n2 vs best |
|---|---|---|---|
| qwen3.8 | fused in GGUF | **2** | — |
| gemma4-dense-mtp | separate 470M model | **4** (3 tied) | **−20%** |
| gemma4-moe-mtp | separate MoE MTP file | **2** (ties on speed, 10× steadier) | — |

Applying qwen3.8's n2 to `gemma4-dense-mtp` would have cost it a fifth of its
speculation gain (1.98× against 2.52× at 16k). The cause is structural: a fused head
drafts almost free, a standalone draft pays a real forward pass per token, so the point
where verification cost overtakes the amortisation moves.

**Acceptance is not the objective.** It falls monotonically with n-max in every model
(gemma4-dense shallow 72.7 → 60.3 → 53.3%) while throughput on that model *rises* over
the same range, because each accepted token amortises more of the target's weight read.
Tune on throughput; read acceptance only to explain the shape.

**Watch the variance, not just the mean.** On `gemma4-moe-mtp` all three n values give
the same speed at 16k (1.31–1.32×) but standard deviation climbs 0.45 → 1.52 → **4.91**.
n2 was chosen there for predictability, not for a higher mean.

**The gain is larger at depth than shallow**, the opposite of the usual decay: the draft
head's cost is fixed while the target's per-token cost grows with KV.

### ↪ Amends lesson 12 — "speculation is a net loss" was an MoE result

Lesson 12 stands **for MoE**: verifying N draft tokens touches up to N×10 distinct
experts and cancels exactly the bandwidth amortisation speculation exists to buy. It
does **not** generalise to dense models, which have no expert scatter —
`gemma4-dense-mtp` **2.52× at 16k**, and `qwen3.8` 1.55–1.89×.

⚠️ **Refined 2026-09-30:** "MoE no" is too strong. `gemma4-moe-mtp` measured **1.31× at
16k**, a real gain. The earlier 1.07× collapse was measured at **37k**, so the two do not
conflict — the MoE penalty appears somewhere past 16k. The rule is **dense holds at
depth, MoE fades**, and the depth where it fades is worth knowing per model before
switching speculation off.

Its two traps are unchanged and both were load-bearing here: `--spec-type` defaults to
`none` so the flag alone is a silent no-op (checked `spec_decode_num_drafts_total` — 0
for baseline, non-zero for every MTP config), and a draft that fails to load is *fatal*,
not slow, so this was measured on a spare port with the router stopped.

## 💾 The prompt cache limit, not the model, is what makes depth hurt (2026-09-30)

`llama-server --cache-ram` defaults to **8192 MiB** and we never set it. Caught live in
an omp session at ~143k tokens:

```
W srv alloc: - prompt state size 11978.125 MiB exceeds cache size limit 8192.000 MiB, skipping
```

Up to that point the slot reused the prefix almost perfectly — `f_sim_best` 0.997–0.999,
turns landing in seconds. Once the state crossed 8 GiB the router refused to cache it and
every turn re-prefilled the whole conversation: **128,910 of ~143,000 tokens in 3,009 s
at 42.8 tok/s**, still climbing. Two states were rejected, 11,978 and 13,427 MiB.

Now `--cache-ram 24576` in the unit file — ~1.8× headroom over the largest observed
state. It is a cap, not an allocation. `-1` (unlimited) was rejected: the resident model
already holds 40–60 GiB of a 121 GiB pool.

**This dwarfs every decode optimisation on this box.** MTP is worth 1.55–1.89×; restoring
prefix reuse turns a ~50-minute turn back into a ~1–3 second one. When someone reports a
model "getting slow at depth", check the cache-skip line in the router journal *before*
reaching for a model explanation — several of this file's depth observations may have
been measuring this instead.

## 🔗 See also

| Doc | What's there |
| --- | --- |
| [README.md](README.md) | the **one rule** (212 GB/s ÷ active bytes), **current state** (ports, topology, AUR prebuilt), **the roster**, DeviceLost fix (§2.5), sampling history (§2.6), NPU (§4) |
| [JOURNAL.md](JOURNAL.md) | harness pivot (2026-08-31), ollama decommission (2026-09-02), AUR prebuilt migration (2026-09-03), postmortem, timeline |
| [bench/](bench/README.md) | the **re-runnable harness** behind the 2026-09-23 roster benchmark — throughput, two probe rounds, the agentic runner + scorer, and the raw result JSON |
| [`configs/`](configs/README.md) | the **live configs** these numbers were measured against — `models.ini`, the systemd units, pi, opencode, omp — tracked in git with `sync.sh` |
| [bench/2026-09-29-flm-fleet/](bench/2026-09-29-flm-fleet/README.md) | the **20-model NPU sweep** — per-model JSON, the harness, and an **eight-point bias audit** of the harness that produced it |
| [gemma4-swa/README.md](gemma4-swa/README.md) | SWA mechanism, the disproven premise, the 28× `--swa-full` numbers, fresh-penalty experiment |
| [rocm-experiment/README.md](rocm-experiment/README.md) | the Vulkan-vs-ROCm backend A/B verdict (2026-08-29) |
| [Artificial Analysis](https://artificialanalysis.ai/) | the intelligence spine for the ranked table |
