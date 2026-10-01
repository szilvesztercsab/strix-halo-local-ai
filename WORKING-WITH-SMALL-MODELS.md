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
