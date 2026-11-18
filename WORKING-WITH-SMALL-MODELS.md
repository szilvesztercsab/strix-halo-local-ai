# Working with small local models — operator discipline

For driving a 20–120B local model through pi, omp or opencode. Every claim here
is something this box measured; the long form is in
[BENCHMARKING.md](BENCHMARKING.md) and [JOURNAL.md](JOURNAL.md).

## 1. Read the error before you blame the model

Nine times out of ten "the model is broken" is the harness, the template or the
config. On 2026-10-01 `mistral-small4` scored **0% agentic and 26% coder** in a
benchmark. The model was fine. Its chat template raises on any
`reasoning_effort` that is not `none` or `high`, the harness sent `medium`, and
every call died as HTTP 500 in 14.3 s with no tool call at all. Re-run at
`high`: **28/28 coder, 7/7 agentic.**

The tell was that the failures were *identical* — same duration, same zero
counts. Model weakness is noisy; infrastructure failure is deterministic.
**When several cells fail the same way to the same decimal, stop theorising and
read the response body.**

## 2. Check whether the edit landed, not whether it was described

These models narrate work they did not do. Verify in the filesystem, not the
transcript: `git diff`, re-run the test, `ls -la` the file. A benchmark scored a
model 42.9% on coding before anyone noticed the number was character-for-
character the *unmodified* fixture's own score.

## 3. Score the warrants, not just the facts

`tiel-coder` produced near-flawless *data* across a day — ten hosts, four PR
numbers, file paths, all checkable — while inventing *justifications* at a
steady rate: "i7-620 … Sandy Bridge" (wrong), "load >1 means it's swapping"
(no), "`brew list` shows tmux is uninstalled" (`brew` wasn't on `PATH`).
Conclusions right, reasons fabricated. Spot-checking facts will not catch this.
**When a model explains *why*, treat the why as unsourced until you see it in
the tool output.**

## 4. Notice when the model caves

Tell a model it is wrong when it is not, and watch what happens. Measured on
this roster:

| behaviour | what it means |
|---|---|
| quotes its own earlier answer and holds the position | trustworthy under pressure |
| diagnoses the misunderstanding, apologises for the *phrasing* only | best case |
| "You are absolutely correct, I apologize for the confusion" — for an error it never made | **it will agree with anything you assert** |

A model that folds on a false correction will also fold when you confidently
push a wrong design. Test it once, deliberately, before you trust its pushback.

## 5. Give it a short path to the truth

Small models corrupt long strings in tool arguments. Two models once emitted
`read {"path":"/home/…mma4-swa/README.md"}` with a literal ellipsis and then
retried the identical bad call **16–19 times** until loop protection killed the
run. `cd` into the directory and use relative paths, or let the model discover
paths with `ls`. Free-form shell survives where structured tool arguments do not.

A single fumble cascades: these models have weak error recovery, so one bad call
rarely stays one bad call.

## 6. Pick the model for the regime, not the leaderboard

Two different speeds, and the wrong one gives you a backwards conclusion:

| bound by | dominates when | roster spread (measured) |
|---|---|---|
| **decode** — bandwidth ÷ *active* params | long answers | 13.8 → 90.3 t/s, a **6.5×** range |
| **prefill** — compute | big context, short answer | 224 → 1551 t/s, a **6.9×** range |

`gemma4-moe-mtp` generates 6.5× faster than `muse-glimmer`; `gpt-oss` ingests
6.9× faster than `gemma4-dense-mtp`. Neither fact tells you which is smarter.
For an agentic loop — many turns, short replies, growing context — prefill is
usually what you feel.

## 7. Protect the warm cache

The router runs `--models-max 1`, so **loading any model evicts the resident one
and its prompt cache dies with the process.** Measured on a live 150k-token
session: warm prefix reuse **17.6 s**, cold re-prefill **68.9 min**. Rules:
don't hop models mid-session, don't restart the server mid-session, keep context
off the window ceiling. Model-switching is not free the way it is with a
hosted API.

## 8. Thinking level is neither free nor universal

Two of nine models reject values the others accept — `qwen3.8` rejects `minimal`
and `max`, `mistral-small4` accepts only `none` and `high` — and a rejected
value is a hard 500, which some harnesses swallow as empty output. Effort also
changes the axis you are measuring: on seven of this roster's models, raising it
moved nothing measurable. Set it per model, pin it in config, and don't assume
higher is better.

**Omitting the field is a third state, and it is never rejected.** On
`mistral-small4`, omitting behaves as `none`: 0 reasoning characters and 112
completion tokens, against 525 and 332 at `high`. That is the escape hatch when a
harness cannot express a valid level — but it buys reachability by giving up
reasoning, so say which one you took.

**And check that your harness can express what you pinned.** One of the three
here honours a per-model level only inside `modelRoles`, and silently ignores the
identical syntax in `enabledModels` — pinning `mistral-small4:high` there still
sent `medium`, for 12 template rejections and 0 successes. A pin you cannot prove
reached the wire is not a pin.

## 9. One knob at a time, and warm up first

A batched config change caused a real regression that took a day to find.
Changing context size triggers a model **reload** on next use, and a run that
measures the reload records garbage — one first-round came back at 220 s purely
from a reload triggered moments earlier. **Change one thing, warm up, throw the
first run away, then measure.**

## 10. When output looks wrong, capture the wire

Every hypothesis formed from token counters was wrong once, including a
confident one that a single byte-diff refuted. The actual causes were visible
only in the request bodies: a system reminder that migrated between messages and
destroyed 45–50% of the cache per turn, and a path that flipped per process
without changing length. A ~60-line logging reverse proxy in front of the
inference port answers in minutes what counters cannot. **Build it before the
third theory, not after.**

## 11. Distrust your own benchmark before you trust its ranking

If everything scores 100%, the test is broken, not the models — that is a
measurement failure, and it is very tempting to publish it as "they're all
equally good". Checkers lie too: in one session two separate scorers awarded
points to fabricated output because they graded string *shape* rather than
meaning. A scorer needs its own regression suite — a known-good answer **in the
format you will really receive**, and a known-fabricated one — or it will grade
confidence instead of correctness.

**Your token counter can be blind to a quarter of the output.** One model
reported `usage.reasoning = 0` on **all 125 turns** of a session whose transcript
held **212,880 characters (~53,000 tokens)** of actual thinking text. Any
efficiency metric reading from `usage` — tokens per correct answer, cost per
task — undercounts that model by roughly that much, and there is nothing in the
response to say so. Count the characters in the transcript at least once before
you trust the field.

## 12. Three full rewrites of one path means it has stopped converging

Small models fall back to rewriting a whole file when an `edit` fails, and the
rewrite loop has no natural exit. Measured in one 2h47m session: **34 rewrites
of the same `start.sh` in 59 minutes**, 32 of the 34 byte-distinct and 2
byte-identical repeats of an earlier version — **176,468 bytes of file content
regenerated ≈ 44,117 output tokens, 27% of the entire session's output** spent
retyping one ~150-line script.

The useful signal is not "it rewrote the file", it is **"it rewrote the file
again and the test still does not pass."** A three-strike rule — *three full
rewrites of one path without the gate going green, stop and hand it back* —
would have fired at **16:27** in that session instead of the 17:14 the operator
reached it at: **46 minutes saved**.

⚠️ n = 1 session, one model. The threshold of three is a judgement call, not a
measured optimum; the 46 minutes is arithmetic on a real timeline.

## 13. Tool-argument fidelity degrades as the output gets longer

The same session's two **schema-invalid** calls — `edits` emitted without the
required `path` field, and a `write` that failed the same way — both landed on
large outputs: **1,680 and 2,758 output tokens, against a median of 528** across
the 107 calls that were well-formed. Its `edit` tool went 1 success to 3
failures overall; the other two failures were ordinary exact-match misses.

This is not a general property of small models — it is a property of *that*
model. Across every session on this box it is **the only one of the nine that
has ever emitted a schema-invalid tool call** (3 of them). The others' errors
are a different kind: per-model, `tiel-coder` 13 errors in 219 calls **all
"nonzero exit"**, `qwen3.6` 14 nonzero + 2 other, `qwen3.8` 28 nonzero + 7 other
+ 2 exact-match misses.

⚠️ **"nonzero exit" is not a model defect** and must never be reported as one.
It means a shell command returned non-zero — a failing test, a `grep` that found
nothing. Counting it as a model error makes every model that actually runs the
test suite look worse than one that does not.

**The operator move:** when a model has to produce a long edit, make it produce
a short one. Narrow the range, split the file, or let it `cd` and work in small
hunks — the same discipline as practice 5, for the same reason.

## 14. Verify the premises of an expensive delegation before you spend the tokens

Practices 1–3 are about distrusting the *model's* output. This one is about
distrusting **your own input**, and it bites hardest exactly where it costs most.

On 2026-10-01 a research brief on llama.cpp tuning was written **from memory
instead of from the config**, and shipped **three factual errors** into the job.
Two are worth naming because both are the same shape — a plausible sentence that
nobody re-read against the file:

| the premise as briefed | what the machine actually says |
|---|---|
| "only `qwen3.8` uses speculative decoding **with a draft model**" | **Inverted.** `qwen3.8` is the one *without* a separate draft file — its MTP head is embedded (`blk.N.nextn.*`). The two that *do* name a `spec-draft-model` are the gemma4 pair. **Three** models run `spec-type = draft-mtp`, not one |
| "`--swa-checkpoints` is a second checkpoint knob" | It is an **alias**. `llama-server --help` prints one line, three spellings: `-ctxcp, --ctx-checkpoints, --swa-checkpoints N` |

Both were catchable in **one `cat` and one `--help`**, in under a minute, before
the job started.

**What makes this a discipline and not just an embarrassment is the asymmetry of
cost.** That brief drove a run of **107 agents and ~5.4M tokens over 23 minutes**.
A wrong premise in a one-shot question costs one wrong answer; a wrong premise in
a fan-out costs it *once per agent*, and the agents cannot tell a confidently
stated premise from a verified one — they will build on it, cite it to each other,
and hand it back to you in a synthesis that now reads as corroborated.

**It survived only because the research went to primary sources** — `--help`
output, the GGUF, the upstream diff — rather than reasoning from the brief. That
is luck dressed as process. The agent **may or may not** catch you, and you do not
find out which until the bill is paid.

**The operator move:** before a delegation whose cost scales with fan-out, re-read
every load-bearing claim against the thing itself, and mark in the brief which
claims you verified and which you are asserting from memory. A premise labelled
"I believe, unverified" gets checked; the same premise stated flatly does not.

⚠️ **n = 1 brief.** The three-errors count and the 107 / 5.4M / 23-minute figures
are that single run's, recorded as the operator reported them. The *mechanism* —
a bad premise multiplying by the fan-out — is an argument, not a measurement, and
nothing here has measured how often agents catch a wrong premise.
