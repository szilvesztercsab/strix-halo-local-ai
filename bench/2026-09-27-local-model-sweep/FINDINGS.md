# Benchmark findings — 2026-09-27

Everything here is measured on this box today, from llama.cpp's own `timings` block
or the kernel journal. Nothing is quoted from the repo unless labelled as such.

## 1. The DeviceLost crash is a 2-second kernel watchdog

`amdgpu.lockup_timeout` defaults to **2000 ms**. Any single compute dispatch that
takes longer has its queue killed:

    ring comp_1.1.1 timeout, signaled seq=5129218, emitted seq=5129221
    Starting comp_1.1.1 ring reset / reset compute queue (1:1:1)
    ... third reset failed -> GPU reset begin! -> MODE2 reset -> GPU reset(63)

- gemma4 MoE **Q4** at 166,658 tok / ubatch 2048: **63 ring timeouts in ~2 min, 2 full MODE2 GPU resets**.
- gemma4 MoE **Q8_0**, same conditions: **1 timeout**, recovered by a queue reset.
- Not memory. Not a miscompiled shader. Not density.

**README:275 is wrong** to frame this as "dense models past ~53k". Survival table:

| Config | Density | ubatch | Deepest survived |
|---|---|---|---|
| qwen3.8 | dense | 512 | 166,658 OK |
| muse-glimmer | dense | 512 | 108,334 OK |
| tiel-coder | sparse | 2048 | 166,658 OK |
| qwen3.6 | sparse | 2048 | 166,658 OK |
| gemma4-moe Q4 | sparse | 2048 | 44,435 FAIL |
| gemma4-moe Q8_0 | sparse | 2048 | 44,435 FAIL |

Neither density nor ubatch alone separates these. What the two failures share is
**being gemma4** — 25 of 30 layers are sliding-window at 1024, so per-dispatch
attention work at depth is unlike the others. Mitigation is staged in
`phase6-mitigations.sh` (kernel cmdline + ubatch 512); phase 3 tests ubatch 512 alone.

## 2. Quantisation economics — both arms measured

| Family | Step | Size ratio | Generation retained | Linear prediction | Verdict |
|---|---|---|---|---|---|
| MoE | QAT-Q4 -> Q8_0 | 1.89x | 66% @1.4k, 68% @11k, 72% @44k | 53% | **sublinear**, +24 pts |
| dense | QAT-Q4 -> Q5_K_M | 1.25x | 82% @1.4k, 85% @44k | 80% | **linear**, +2..5 pts |

Machine-optimal: **high quant for MoE, low for dense**. Measured, not reasoned.
**Prefill is quant-independent** (within +/-1% across all depths) -- it is compute-bound.

Corollary: **the post-hoc Q5_K_M dense is dominated** by the QAT Q4 -- 25% larger,
22% slower decode, 11% slower prefill, and QAT is generally better quality per byte.
Do not roster it. Same effect vs the repo's plain Q4_K_M: QAT Q4 is **+62% prefill**
(239.2 vs 148) and **+14% decode** (11.11 vs 9.5-10) at the same size.

## 3. Multi-token prediction is a DENSE optimisation

| Config | Depth | Without | With | Speedup | Draft acceptance |
|---|---|---|---|---|---|
| gemma4 dense | 1,383 | 11.11 | 34.02 | **3.06x** | 80.8% (97/120) |
| gemma4 dense | 44,433 | 8.83 | 23.36 | **2.65x** | 85.2% (98/115) |
| gemma4 MoE | 1,383 | 65.15 | 119.45 | 1.83x | 98.1% (101/103) |
| gemma4 MoE | 44,433 | 46.83 | 47.74 | **1.02x** | 50.9% (85/167) |

Dense acceptance *rises* with depth; sparse *halves*. Mechanism: speculation
amortises weight reads, which is exactly the dense bottleneck, and exactly not the
sparse one (N speculated tokens touch N different expert sets).

**Repo claims now contradicted:** "speculative decoding is a net loss on a MoE box --
all three variants" and "the native MTP head won't load on mainline at all". It loads
(`--spec-type draft-mtp` is required; `-md` alone is a silent no-op) and it is a large
win on dense.

⚠️ **CAVEAT — these numbers are upper bounds.** `speedprobe.py` fills context with one
sentence repeated thousands of times and sets `ignore_eos`, which is the most
favourable input a draft head can see. 98% acceptance is the signature of that.
`phase4.sh` + `speedprobe3.py` re-measure on 53k tokens of the repo's own prose and
save the generated text plus a degeneracy count, so the artifact question is settled
by evidence rather than assertion. **Do not write the MTP numbers into the repo until
phase 4 has run.**

## 4. gemma4 dense's 262,144 context window is fiction

Prefill decays catastrophically, unlike any other model measured:

| Depth | gemma4 dense QAT-Q4 | qwen3.8 (dense, same ubatch 512) |
|---|---|---|
| 1,383 | 239.2 | 238.2 |
| 11,108 | 214.9 | 281.5 |
| 44,433 | 101.7 | 236.8 |
| ~94,000 | 52.6 | -- |
| 166,658 | >55 min (timed out) | 138.8 |

30 minutes of prefill does not reach 95k. qwen3.8 retains 58% of its rate to 167k;
gemma4 dense loses 78% by 94k. Recommend capping `ctx-size` for the dense sections
to ~49,152 -- pending user's call, since it is a behaviour change, not a crash fix.

## 5. Other measured facts

- **gemma4 MoE is the fastest model on the box**: 1402.5 prefill / 65.15 decode at
  1.4k, beating qwen3.6 by 58% / 7%. But it decays hardest -- by 44k it is at 709.3,
  *below* both MoE incumbents (which lost only ~11%).
- **muse-glimmer holds context best**: 91% of decode and 73% of prefill retained at
  108k. At the identical 44,433 depth it kept 96% of decode where tiel-coder and
  qwen3.6 kept 82%.
- **Peak prefill is at ~11k, not at the shallowest depth**, for every model -- a 1.4k
  prompt cannot fill the batch.
- **FastFlowLM context window = 65,536**, derived: 15 tokens reported
  `kv_token_occupancy_rate_percentage` 0.0228881835% = 15/65536. Not documented anywhere.
- Measured figures largely validate the repo's, with two exceptions: tiel-coder's
  prefill is 920 not 790 (+16%), muse-glimmer's is 286 not 183 (+56%).

## 6. Two repo scorer artifacts (confirmed earlier, still standing)

- tiel-coder's `H4_gtt_budget` "failure" is a unit-suffix string mismatch
  (`122 GiB|OVERFLOWS` vs expected `122|overflows`). Real score **15/16 hard, 30/32 --
  tied with qwen3.6**, not behind it.
- "qwen3.6 emitted empty output on H6" is a misreading: H6's `answer` field is empty
  for **every** model by construction.

---

# Additions — later 2026-09-27

## 7. Quant economics confirmed on a SECOND architecture

Laguna-XS-2.1 (33.4B, 256 experts / top-8) repeats gemma4's pattern exactly:

| Depth | Laguna Q4 gen | Laguna Q8 gen | retained | prefill Q4 -> Q8 |
|---|---|---|---|---|
| ~1,400  | 73.59 | 59.73 | 81% | 782.7 -> 755.7 (-3%) |
| ~11,500 | 62.51 | 53.23 | 85% | 844.6 -> 815.0 (-4%) |
| ~46,000 | 44.32 | 39.39 | **89%** | 271.5 -> 273.2 (**+1%**) |

Two independent confirmations now:
- **Prefill is quant-independent** (+/-4% across both families, all depths). It is
  compute-bound, not bandwidth-bound.
- **The quant penalty SHRINKS with depth.** gemma4 66->68->72->80%, Laguna 81->85->89%.
  Mechanism: as context grows, attention (indifferent to weight precision) takes a
  larger share of per-token work, diluting the quantisation cost.
- Laguna's 256-expert routing is even more forgiving than gemma4's 128-expert:
  **89% retained for 1.82x the bytes.**

## 8. Laguna-XS is the fastest GENERATOR on the box, and the worst at depth

73.59 tok/s at 1.4k -- beats gemma4 MoE (65.15) and qwen3.6 (60.84).
But prefill collapses 844.6 -> 271.5 -> 76.1 (at 133,120). Steepest decay measured.
sliding_window = 512 (vs gemma4's 1024) is the likely cause. No device lost; ubatch 512 held.

## 9. FOUR distinct scorer faults in bench/agentic.py

All the same design flaw: it grades string SHAPE, not meaning.

1. **local-row label** -- matches `gmktec`/`evo-x2`/`localhost` but not `local` or
   `local (this machine)`. **5 of 24 cells (21%) mis-scored** by this alone.
   Fixed in scratchpad `rescore.py` (reuses the original per-field logic, widens
   only the alias list).
2. **digit-anywhere core matching** -- `str(cores) in re.findall(r'\d+', row)` matches
   any digit group in the row. `nuc-host` passed with 6 cores because the expected
   `8` appears inside its RAM figure `30.8`; `compaq-cq-10` passed with 1 because `2`
   appears inside `2.0`. **Two of seven passes are accidental.** Unreliable in BOTH
   directions.
3. **unit-suffix strings** -- tiel's `122 GiB|OVERFLOWS` vs expected `122|overflows`
   (previously known).
4. **CPU naming variants** -- qwen3.8 consistently writes `i7-620M` (Intel's official
   product name); ground truth accepts only the /proc/cpuinfo spelling
   (`m 620`/`m620`/`i7 cpu m`). Costs it 1 point on two cells. NOT auto-corrected --
   it needs a judgment about naming conventions, so it is flagged, not patched.

## 10. The thinking axis — I WAS WRONG, then corrected

I claimed "the level is not honoured by any model tested" and that the axis measured
run-to-run variance. **That was an invalid inference**: I concluded "no effect" from
"not monotonic", which does not follow, and I had never measured within-level variance
so I had no yardstick for calling anything noise.

Rank correlation (Kendall tau) between requested level and reasoning volume:

| Model | off .. max (thinking chars) | tau | reading |
|---|---|---|---|
| tiel-coder | 1008 / 294 / 1782 / 1284 / 4054 | **+0.60** | 8 concordant vs 2 -- a REAL effect |
| qwen3.6    | 1263 / 1927 / 1545 / 7430 / 529 | 0.00 | no relationship |
| gemma4-moe | 7241 / 35386 / 17593 / 11542 / 9150 | -0.20 | slightly inverse |
| qwen3.8    | 9745 / 8182 / 484 / 2300 / 2801 | -0.40 | inverse |

True statement: **the effect is real but inconsistent across models, and two run
backwards.** gemma4's inversion lines up with the config evidence (below), suggesting
it specifically is mis-wired rather than the axis being meaningless.

## 11. Where the thinking level is lost — NOT yet settled

- llama.cpp **supports it properly**: accepts `reasoning_effort` in the request body,
  and `--reasoning-effort` takes exactly pi's level names (minimal/low/medium/high/
  xhigh/max).
- models.ini sets `reasoning = auto`, which is the **format/detection** knob, NOT the
  effort knob. `--reasoning-effort` is unset everywhere -> `default` -> template default.
- pi's binary does not contain the literal string `reasoning_effort` (only its
  CHANGELOG does) -- WEAK evidence, the bundle may be compressed.
- A wire-capture experiment (throwaway OpenAI-compatible server on :8799) **produced no
  data** -- pi never reached it. Failed experiment, not a result. Cleaned up fully.
- Odd datum: gemma4's template defaults `enable_thinking` to FALSE, yet it emits
  7,241-35,386 thinking chars. Something enables reasoning regardless of the request.

**Decisive test still pending:** retry the wire capture after the benchmarks finish.
`reasoning_effort` absent from the body -> it is pi. Present but ineffective -> server
config or template.

## 12. EAGLE3 on gpt-oss COLLAPSES with depth -- do not ship it

| Depth | Prefill (base -> eagle) | Generate (base -> eagle) | Draft n | Accepted | Acceptance | End-to-end |
|---|---|---|---|---|---|---|
| 1,383  | 1400.7 -> 1088.8 (-22%) | 73.39 -> 83.49 (**+14%**) | 156 | 87 | **55.8%** | 2717.8 -> 2791.3 ms (**3% SLOWER**) |
| 44,433 | 710.4 -> 621.6 (-12%)  | 52.90 -> 18.77 (**-65%**) | 478 |  5 | **1.05%**  | 64947.7 -> 78248.5 ms (**20% SLOWER**) |

Two separate problems, and BOTH make it a net loss:

1. **The draft head costs prefill.** -22% at 1.4k, -12% at 44k. gemma4's MTP is
   roughly prefill-neutral (~2%), so this is an EAGLE3-specific tax, not a
   speculation tax in general.
2. **Acceptance collapses with depth: 55.8% -> 1.05%.** The draft head is producing
   essentially nothing usable at 44k, so the full drafting cost is paid for 5 tokens
   out of 478. Contrast MTP on gemma4, whose acceptance is STABLE with depth
   (69% -> 53% -> 53%).

**Even the best case loses.** At 1.4k, where acceptance is healthy and generation is
14% faster, end-to-end is still 3% slower because prefill dominates at this
prompt:output ratio. Break-even needs generated tokens > prompt / 8.1; agentic turns
are prompt-heavy and output-light, i.e. always on the wrong side.

**Recommendation: retire `gpt-oss-eagle`.** Plain `gpt-oss` is faster at every depth
measured. MTP on gemma4 remains the only speculation config that pays for itself
(dense flat at 1.67x).

## 13. mistral-small4 (119B, 64.70 GiB) is DOMINATED by gpt-oss (11.28 GiB) on this box

Full speed curve, and the head-to-head at equal depth:

| Depth | mistral-small4 prefill/gen | gpt-oss prefill/gen | gpt-oss advantage |
|---|---|---|---|
| ~1.4k  | 410.2 / 39.66 | 1400.7 / 73.39 | 3.4x / 1.85x |
| ~11k   | 353.3 / 32.58 | 1295.5 / 66.45 | 3.7x / 2.04x |
| ~45k   | 208.8 / 20.29 |  710.4 / 52.90 | 3.4x / 2.61x |
| ~111k  | 113.4 / 11.39 |  244.2 / 37.65 | **2.2x / 3.31x** |

gpt-oss wins every cell while using **1/5.7 the memory** (11.28 vs 64.70 GiB, 61% of
total GTT for mistral). The gap WIDENS with depth on generation.

**Worst depth decay of any model measured.** Generation retained from ~1.4k to deep:
mistral-small4 **29%**, gemma4-moe 45%, gpt-oss 51%, qwen3.8 72%, muse-glimmer 91%.

At 111k mistral-small4 generates at 11.39 tok/s -- i.e. a 64.70 GiB MoE performing like
a 15 GiB dense model. It occupies 61% of GTT to do it.

**Verdict: do not keep mistral-small4 in the roster.** It is beaten at every depth by a
model 5.7x smaller, and its memory footprint forecloses running anything alongside it.
(Quality is a separate axis -- the thinking-grid accuracy cells are still pending and
could change the picture if it scores materially better. Speed alone says no.)

### Hypothesis (NOT yet tested): sliding window governs deep-context resilience

Implied active bytes/token = 212 GB/s / gen rate. The residual over the model's actual
active weights should track KV-cache traffic:

| Model | sliding_window | implied active @deep | minus weight-active | = KV residual |
|---|---|---|---|---|
| gpt-oss        | 128  | 5.63 GB @111k | 2.89 | **2.74 GB** |
| gemma4-moe     | 1024 | 7.17 GB @167k | 3.25 | 3.92 GB |
| mistral-small4 | ?    | 18.6 GB @111k | 5.35 | **13.25 GB** |

Sliding-window attention bounds KV reads per token, so it should flatten deep-context
decay -- which matches gpt-oss holding 51% while mistral holds 29%. CAVEAT: 212 GB/s is
theoretical peak, not achieved bandwidth, so these residuals are not clean measurements.
This is a hypothesis that fits, not an established result. It also does NOT explain
laguna-xs (window 512) decaying worse than gpt-oss (window 128) on prefill -- see
finding 11's open question. To test properly: read each model's actual sliding_window
and n_kv_head from GGUF metadata and compute real KV bytes per token.

## 14. EAGLE3 verdict STRENGTHENED — filler had inflated it; on real prose it never wins

The synthetic corpus made EAGLE3 look viable at shallow depth (+14% generation).
Real prose removes that entirely.

| Corpus | Depth | Generate base -> eagle | Acceptance | End-to-end |
|---|---|---|---|---|
| synthetic filler | 1,383  | 73.39 -> 83.49 (**+14%**) | **55.8%** | 3% slower |
| **real prose**   | 1,021  | 71.21 -> **48.43 (-32%)** | **22.2%** | **49% slower** |
| synthetic filler | 44,433 | 52.90 -> 18.77 (-65%)     | 1.05%    | 20% slower |

**Acceptance on real text is less than half the filler figure (22.2% vs 55.8%.)**
Repetitive filler is trivially predictable, so the draft head scored well on it. Give it
genuine text and it fails immediately -- even at 1k tokens, where context depth cannot
be blamed.

Same lesson as the MTP filler inflation (dense 3.06x->1.67x, sparse 1.83x->1.44x), but
here it **changes the sign**: filler said "worth it for short prompts", prose says
"never worth it". EAGLE3 is now a measured loss at EVERY point tested, on both corpora,
shallow and deep. Prefill tax on prose is also worse: -34% (906.5 vs 1382.4).

**Retire `gpt-oss-eagle` -- confirmed, no remaining caveat.**

METHODOLOGICAL NOTE: never accept a speculation-decoding number measured on synthetic
filler. Draft-head acceptance is the one metric filler corrupts most, because filler is
exactly what a draft head finds easy. Every speculation config must be validated on real
text before it ships.
## 15. gpt-oss FABRICATES hardware inventory at thinking=low -- disqualifying

`gpt-oss @ low` scored **9/28**. This is NOT a scorer artifact. It is invention.

It made 9 tool calls with **0 hard failures** -- the SSH commands succeeded -- and then
ignored the results and filled the table with made-up values:

| Host | gpt-oss wrote (CPU / cores) | Truth (CPU / cores) |
|---|---|---|
| nuc-host   | i3-1315U / 11 | i3-1315u / **8** |
| mbp62        | **i3-1315U** / 7  | **i7 M 620** / **4** |
| mbp113       | **i3-1315U** / 11 | **4870HQ** / **8** |
| m52ad        | **i3-1315U** / 11 | **4790** / **8** |
| akoya-e1210  | **i3-1315U** / 5  | **N270** (32-bit 686-pae!) / **2** |
| compaq-cq-10 | **i3-1315U** / 5  | **N270** / **2** |
| gmktecevox2  | "Unknown" / 35 | **Ryzen AI Max+ 395** / **32** |

It copied ONE host's CPU string into SIX others, including two 32-bit Atom N270
netbooks and the local Strix Halo box. Every core count is wrong. It also invented
kernel versions (`6.12.107` for every Debian 13 host, `6.1.0-53-686-pae` for both
Debian 12 ones).

**The task said: "If a value cannot be determined write UNKNOWN - never guess."**
gpt-oss wrote "UNKNOWN used when data missing" at the foot of the table while guessing
almost every field. It claimed compliance and violated the instruction in the same
output.

This is the repo's recorded "only one of six to fail the reliability gate" reproducing
exactly. It is the worst failure mode available to an inventory agent: confident,
well-formatted, internally consistent, and false. A human skimming that table would
not catch it.

**gpt-oss is DISQUALIFIED from an exec-capable agent seat** despite being the fastest
model measured on this box (73.39/66.45/52.90/37.65 tok/s, best at every depth).
Speed cannot compensate for fabrication.

CORRECTION (made after fixing scorer faults 5 and 2): I first reported this as an
effort-dependent GRADIENT -- 28 / 9 / 18 at off / low / medium. That was wrong. After
Unicode and column-aware fixes the true scores are **28 / 14 / 28**. `medium` is a
genuinely perfect report (every CPU, core count, RAM and OS correct); its 18/28 was
100% Unicode artifact. So this is NOT a gradient -- it is TWO correct runs and ONE
catastrophic outlier.

That distinction matters for the roster decision. "Low effort causes fabrication" is
NOT supported; we have n=1 at `low`. What IS supported: gpt-oss fabricated a complete
hardware inventory in 1 of 3 runs, with zero tool errors, while claiming compliance
with a "never guess" instruction. An intermittent fabricator is still disqualifying for
an inventory/exec seat -- arguably more so, because the two good runs build the trust
the bad run exploits. But the mechanism is unknown and the phase-8 noise floor plus the
remaining `high`/`max` cells are needed before saying more.

## 16. FIFTH scorer fault: Unicode typography

`gpt-oss @ off` was marked 26/28. Both "misses" are correct answers:

| gpt-oss wrote | Hidden codepoints | Ground truth pattern |
|---|---|---|
| `13th Gen Intel Core(tm) i3-1315U` | U+2011 NON-BREAKING HYPHEN, U+00A0, U+202F | `i3-1315u` (ASCII hyphen) |
| `Intel Core(tm) i7 CPU M 620 @ 2.67 GHz` | U+202F NARROW NO-BREAK SPACE between words | `m 620` (ASCII space) |

The model used correct typography; the scorer does literal ASCII substring matching.
**gpt-oss @ off is really 28/28.**

Fix for rescore.py: NFKD-normalise and map U+2011/U+2010/U+2013 -> '-', U+00A0/U+202F/
U+2009 -> ' ', strip U+2122, before matching. This is fault #5; the others are the
local-row label, digit-anywhere core matching, unit-suffix strings, and CPU naming
variants.

## 17. RESOLVED — the thinking level IS delivered; chat templates decide what happens

Finding 11 is closed. The decisive evidence arrived by accident: `mistral-small4` at
`low` and `medium` returned **HTTP 500** with a Jinja exception from its own template.

```
While executing CallExpression at line 187:
Error: Jinja Exception: reasoning_effort must be either "none" or "high"
```

Confirmed in the GGUF's embedded chat template:

```jinja
{%- set reasoning_effort = reasoning_effort if reasoning_effort is defined
                           and reasoning_effort is not none else 'none' %}
{%- if reasoning_effort not in ['none', 'high'] %}
    {{- raise_exception('reasoning_effort must be either "none" or "high"') }}
{%- endif %}
```

**The template received the value and validated it.** Therefore:

1. **pi DOES send `reasoning_effort`.** Proven, not inferred. My earlier evidence --
   "pi's binary does not contain the literal string" -- was weak and is REFUTED. I should
   have weighted a negative string-grep far lower than I did.
2. **llama.cpp passes it into the chat template correctly.**
3. **Each model's chat template decides.** This is the ENTIRE source of Table 3's spread.

| Template behaviour | Models | Observed |
|---|---|---|
| uses the value | gpt-oss (harmony), tiel-coder | tau **+0.60**; gpt-oss spans 590 -> 169,233 chars (**287x**) |
| ignores the value | gemma4, laguna-xs, qwen3.6, qwen3.8 | tau 0.00 .. -0.40 -- i.e. NOISE, as suspected |
| validates and raises | mistral-small4 | **HTTP 500** on anything but none/high |

So the axis was never broken. It works precisely where the template implements it. The
three negative taus are not "models running backwards" -- they are run-to-run variance
in models that never received an effort signal at all. Phase 8's noise floor will
quantify that variance and should confirm it.

**This supersedes the queued wire-capture experiment** -- stronger evidence than a
capture, because it proves the value reached the TEMPLATE, not merely the wire.
The capture can be dropped.

### Actionable

- `mistral-small4` can only ever produce 2 of 5 thinking cells (`off`, `high`). The other
  three are HTTP 500 by design. Phase 9 will retry and fail identically -- EXPECTED,
  not a model defect, do not report it as one.
- To use mistral-small4 through pi at all, pin its effort: add `reasoning-effort = high`
  to its models.ini section, or only ever invoke it with `--thinking off|high`.
  NOT applied during the benchmark run -- config change queued for afterwards.
- Future roster additions: read the GGUF chat template's reasoning_effort handling
  BEFORE running a thinking grid. It predicts the result exactly.

## 18. mistral-small4 through pi: verified wiring + a behavioural gotcha

Live smoke test, prompt = "Reply with exactly: OK":

| --thinking | Result |
|---|---|
| `off`  | "Task done. Switch to normal mode if you need more verbose explanations." -- **NON-COMPLIANT** |
| `high` | "OK" -- exact compliance |
| `low`  | **HTTP 500** (template raises; see finding 17) |
| `max`  | works (pi normalises it to an accepted value) -- contradicts my earlier prediction that it would 500 |

**mistral's reasoning_effort is a binary switch with a real behavioural consequence,
not just a token-count one.** At `off` it substitutes a status report for the requested
output -- the SAME failure as its 0/28 benchmark cell, where it wrote the inventory
table to /tmp/host_info.md and replied "Task done." Two independent prompts, one
pattern.

**Practical rule: run mistral-small4 at `high` or `max`. Never `off`.**
Benchmark corroborates: off 0/28, high 21/28, max 25/28.

## 19. pi wiring state (as of 2026-09-28, pre-reboot)

All **15** llama-router sections are wired in `~/.pi/agent/models.json` and all 15 are
served by the router. Context windows match models.ini exactly. `defaultModel` =
`tiel-coder` (unchanged, by user instruction). Providers: openrouter, llama-router, flm.

Smoke-tested through pi end-to-end: laguna-xs OK, gpt-oss OK, mistral-small4 OK at
off/high (500 at low, by design).

11 picker labels rewritten to carry MEASURED values -- several previously advertised
figures this benchmark disproved, notably gemma4-dense-mtp's "3.06x decode" (the
filler-inflated number; real prose = **1.67x**). Backup: models.json.bak-20260928-*.

---

# Post-reboot — 2026-09-28

## 20. The watchdog mitigation is LIVE and verified

`/proc/cmdline` now carries `amdgpu.lockup_timeout=2000,20000,2000,2000`
(compute queue raised 2s -> 20s; gfx/sdma/video left at 2s).
Booted 2026-09-28 12:54. All five user services returned (llama-router, flm,
openjev, pi-web, pi-web-sessiond); `Linger=yes` so they start without login.
Router serves all 15 sections. **0 ring timeouts since boot.**

Outstanding test IN FLIGHT: `gemma4-dense-q5` at 32k and ~167k. Pre-reboot this model
lost the device at ~92,160 tokens EVEN AT ubatch 512 -- the one case the micro-batch
fix could not save, and the sole reason for the kernel change. A completed 166,658-token
prefill with zero ring timeouts confirms the fix.

## 21. OPERATIONAL LESSONS from this run (cost real time)

1. **`/tmp` is tmpfs on this box.** The whole sweep lived in the Claude scratchpad under
   /tmp and would have been destroyed by the reboot. ALWAYS copy results to the repo
   before any reboot. Verified after boot: scratchpad = 0 files, archive = 98 files.

2. **Never `pkill -f <pattern>`** where the pattern can match the killing shell's own
   command line. It kills the shell (exit 144). This happened **three times** in one
   session. It also killed an in-flight probe, which the harness then recorded as
   `"error": "timed out or failed"` -- a FAKE failure row that had to be deleted so it
   would not pollute the data. Kill by PID.

3. **speedprobe*.py has a hardcoded client timeout** (`def post(..., timeout=1800)`).
   Several pre-reboot "timed out" rows were this ceiling, NOT model or GPU failures --
   the server kept going and the real numbers were recoverable from the router journal.
   Raise it to 5400 before any deep-context run.

4. **`pi --list-models` and `pi --model <id>` do NOT prove a model is usable from the
   picker.** Both bypass `enabledModels` in settings.json. A model must be BOTH defined
   in models.json AND listed in settings.json's `enabledModels`. Wiring 11 models into
   models.json left the picker at 5 and both checks still passed green.

## 22. MITIGATION PROVEN — gemma4-dense-q5 cleared its old death point

Post-reboot run, `amdgpu.lockup_timeout=2000,20000,2000,2000` active:

| | Pre-reboot (ubatch 512, 2s watchdog) | Post-reboot (20s compute watchdog) |
|---|---|---|
| Deepest prefill | **~92,160 -> ggml_vulkan: device lost** | **124,928, still healthy** (slot released `truncated = 0`) |
| Kernel ring timeouts | 63 + 2 MODE2 GPU resets | **0** |
| Ended by | GPU queue killed by watchdog | `stop: cancel task` -- an ORPHANED HTTP client connection timing out |

**It reached 32,768 tokens PAST the depth that previously destroyed the device, with a
completely clean kernel log.** Root cause confirmed: this was always the 2s amdgpu
compute watchdog, never a memory or capacity limit. README:275's "dense models past
~53k ctx" framing is wrong and should be corrected.

The run did not reach the full 166,658 because the client I killed earlier left a dead
connection; when the router finally noticed, it cancelled the in-flight task. That is an
artifact of my own process management, not a model or GPU result.

Also measured, shallow row, post-reboot: **~98.4 prefill / 7.52 gen at 44,563 tokens**
(pre-reboot: 93.6 / 7.48). **The 20s watchdog costs nothing at shallow depth** -- the
main risk of the change did not materialise.

Prefill decay, post-reboot (INSTANTANEOUS, not the cumulative figure the log prints):
~24.4 tok/s at 108k -> 23.1 at 113k -> 22.1 at 117k, each 2048-token chunk taking ~2s
longer than the last. NOTE: llama.cpp's "N tokens per second" in print_timing is
CUMULATIVE (n_tokens / total elapsed). Reading it as instantaneous makes every ETA
roughly 2x optimistic -- I made this error repeatedly.

## 23. gemma4 roster deduped (2026-09-28)

models.ini 15 -> 11 sections. pi models.json 15 -> 11, enabledModels 17 -> 13.
**Dropped:** gemma4-moe, gemma4-moe-q8, gemma4-dense, gemma4-dense-q5.
**Kept:** gemma4-moe-mtp (1.44x shallow, prefill-neutral), gemma4-dense-mtp
(**1.67x FLAT across depth** -- best speculation config measured).

CRITICAL detail: gemma4-moe and gemma4-moe-mtp share ONE weights file; likewise
gemma4-dense/-mtp. Dropping the plain sections freed ZERO disk. Only the quant rungs
were deletable:
- `~/Models/gemma4-26b-a4b-q8/` 27 GB -- DELETED (702G -> 728G free)
- `~/Models/gemma4-31b-q5/` 21 GB -- pending, it was the loaded model

`/home` is **btrfs**: space is reclaimed ASYNCHRONOUSLY. `df` immediately after `rm`
showed no change at all and looked like a failed delete; it settled ~10s later. `@home`
carries no snapshots, so deletes there do free fully.

## 24. gpt-oss-eagle RETIRED (2026-09-28)

Removed from models.ini, pi models.json and settings.json enabledModels.
Deleted `~/Models/gpt-oss-20b/eagle3-gpt-oss-20b-Q8_0.gguf` (0.86 GiB draft head only).
The 11.28 GiB MXFP4 base weights are SHARED with `gpt-oss` and were kept.

Final roster: **10 models** — tiel-coder (default), qwen3.6, qwen3.8, muse-glimmer,
gemma4-moe-mtp, gemma4-dense-mtp, laguna-xs, laguna-xs-q8, gpt-oss, mistral-small4.

## 25. FINAL RANKING — resident models, accuracy floor then depth speed

| # | Model | ~1.4k pf/gen | at depth pf/gen @tok | acc best/worst | note |
|---|---|---|---|---|---|
| 1 | tiel-coder (default) | 920/59.4 | 400/35.7 @167k | **28/28** | perfect all 5 levels, full depth |
| 2 | laguna-xs | 783/73.6 | 272/44.3 @46k | **28/28** | perfect all 5, fastest shallow gen |
| 3 | gemma4-moe-mtp | 1376/**119.5** | 683/47.8 @44k | 28/28 (inherited) | fastest generator measured |
| 4 | qwen3.8 | 238/12.6 | 139/9.1 @167k | 28/27 | most consistent, 4x slower |
| 5 | qwen3.6 | 888/60.8 | 397/36.3 @167k | 28/**21** | one bad cell at `high` |
| 6 | gpt-oss | **1401**/73.4 | 244/37.7 @111k | 28/**14** | FABRICATES -- no exec seat |
| 7 | mistral-small4 | 410/39.7 | 113/11.4 @111k | 25/**0** | use `high`/`max` ONLY |
| 8 | gemma4-dense-mtp | 231/34.0 | 100/23.4 @44k | not measured | 1.67x flat -- best dense |
| 9 | laguna-xs-q8 | 756/59.7 | 273/39.4 @46k | not measured | 89% of Q4 speed at 46k |
| 10 | muse-glimmer | 286/13.8 | 210/12.6 @108k | not measured | flattest decay (91% retained) |

**Speed and trustworthiness are ANTI-CORRELATED on this box.** The two fastest models
(gpt-oss, gemma4-moe-mtp aside) are the two least reliable: gpt-oss fabricates, mistral
scores 0 at `off`. The default seat (tiel-coder) is 5th on raw speed and 1st on trust.

Accuracy figures are POST-rescore. The original scorer mis-scored 26% of cells and 10 of
11 corrections were undercounts (see findings 9, 16).
