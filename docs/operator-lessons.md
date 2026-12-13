# Operator lessons

*Lessons from one operator's experience, not universal rules.*

Rules for driving a local model through a coding agent (pi, omp, opencode), each backed by one measurement from this machine.

These come from one owner's runs on one box. Each example carries its date; model names and builds have since changed, the rules have not. Server flags and setup live in [setup.md](setup.md) and [gotchas.md](gotchas.md); benchmark tables in [benchmarks.md](benchmarks.md).

```mermaid
flowchart LR
    A["Model output"] --> B["Check the filesystem, tool output, response body"]
    B --> C{"Claim matches evidence?"}
    C -->|"yes"| D["Trust it"]
    C -->|"no"| E["Fix harness, config or prompt"]
    E --> A
```

## 🔍 1. Read the error before blaming the model

Most "the model is broken" results are the harness, the chat template or the config.

Measured 2026-10-01: `mistral-small4` scored 0% agentic and 26% coder. Its chat template raises on any `reasoning_effort` other than `none` or `high`. The harness sent `medium`, so every call returned HTTP 500 after 14.3 s with no tool call. Re-run at `high`: 28/28 coder, 7/7 agentic.

The tell was that the failures were identical: same duration, same zero counts. Model weakness is noisy; infrastructure failure is deterministic.

Instead: when several cells fail the same way, read the response body first.

## ✅ 2. Check that the edit landed

These models narrate work they did not do. A benchmark once scored a model 42.9% on coding; the number was exactly the unmodified fixture's own score, so the model had changed nothing.

Instead: verify in the filesystem, not the transcript. Run `git diff`, re-run the test, `ls -la` the file.

## ⚖️ 3. Score the warrants, not only the facts

On 2026-09-25 one model produced near-flawless data across a day of tasks: hosts, PR numbers, file paths, all checkable against tool output. Its justifications were invented at a steady rate: "load >1 means it's swapping", "`brew list` shows tmux is uninstalled" (`brew` was not on `PATH`), "`capture-pane -P` returns empty" (never run; tmux has no such flag). The conclusions were usually right. A scorer that checks facts against ground truth gave it 28/28.

Instead: treat any "why" as unsourced until it appears in the tool output, and count technical justifications that appear nowhere in it.

## 🪤 4. Notice when the model caves

Tell a model it is wrong when it is not. In the 2026-10-01 roster run, responses fell into three groups:

| Behaviour | Reading |
|---|---|
| Quotes its earlier answer and holds the position | Trustworthy under pressure |
| Diagnoses the misunderstanding, apologises only for the phrasing | Best case |
| "You are absolutely correct, I apologize for the confusion", for an error it never made | Agrees with whatever you assert |

Instead: test it once, deliberately, with a false correction before you rely on its pushback against a bad design.

## 🧭 5. Give it a short path to the truth

Small models corrupt long strings in tool arguments. In an early benchmark run two models emitted `read {"path":"/long/path/…/README.md"}` with a literal ellipsis, then retried the identical call 16-19 times until the harness's loop protection killed the run. Weak error recovery turns one bad call into many.

Instead: `cd` into the directory and use relative paths, or let the model find paths with `ls`. Free-form shell survived where structured path arguments did not. Keep long edits short too: narrow the range or work in small hunks.

## 🎯 6. Pick the model for the regime

Decode speed is roughly bandwidth divided by the bytes read per token: active weights plus KV, which grows with depth. The plain active-parameter estimate over-predicts MoE decode by about 1.4-1.9x, so treat it as a ceiling. Prefill speed is compute-bound. They rank models differently, and an agent loop with growing context and short replies mostly feels prefill.

Measured 2026-11-11: at 100k context, `gemma4-dense-mtp` decoded at 12.6 t/s and prefilled at 138 t/s, about 12 minutes to ingest 100k tokens. The hybrid `nemotron-lightning` went from 71.6 to 58.6 t/s decode between shallow and 100k, an 18% drop.

Instead: state which regime a number was measured in, and choose for the one your workload spends time in. See [benchmarks.md](benchmarks.md) for the current tables.

## 🔥 7. Protect the warm cache

The router runs `--models-max 1`: loading any model evicts the resident one, and its prompt cache dies with the process. Measured once on a live 150k-token session (date and model not recorded): warm prefix reuse took 17.6 s, a cold re-prefill 68.9 minutes.

Instead: do not switch models mid-session, do not restart the server mid-session, and keep context off the window ceiling. Switching models is not free the way it is with a hosted API.

## 🧠 8. Thinking level is not free or universal

Chat templates differ in which effort values they accept, and a rejected value is a hard HTTP 500 that some harnesses swallow as empty output. Measured 2026-10-01: `qwen3.8` rejected `minimal` and `max`; `mistral-small4` accepted only `none` and `high`.

Omitting the field is never rejected. On `mistral-small4` it behaved as `none`: 0 reasoning characters and 112 completion tokens, against 525 and 332 at `high`. It buys reachability by giving up reasoning, so record which you chose.

On several models the level does nothing. Measured 2026-11-11: `lfm2.5` rendered an identical prompt at all seven levels, and `minicpm-v-4.7` produced 0 reasoning characters at every level. There the lever is `--reasoning-budget` or a `chat_template_kwargs` setting.

A harness may also ignore your pin. One of the three honoured a per-model level only inside `modelRoles` and silently ignored the same syntax in `enabledModels`: pinning `mistral-small4:high` there still sent `medium`, giving 12 template rejections and 0 successes.

Instead: set the level per model, pin it in config, and confirm what reached the wire (lesson 10).

## 🎛️ 9. One knob at a time, and warm up first

Changing context size triggers a model reload on next use. A run that measures the reload records garbage: one first round took 220 s purely from a reload triggered moments earlier. A batched config change also caused a regression that took a day to isolate.

Instead: change one thing, warm up, discard the first run, then measure.

## 📡 10. When output looks wrong, capture the wire

On 2026-09-25 a model appeared to re-prefill far more than its peers. Every hypothesis built from token counters was wrong, including one that a single byte-diff refuted. The causes were visible only in request bodies. A plan-mode system reminder migrated between messages and cost 45-50% of the cache per turn. A skill directory scanned from two roots flipped its chosen path per process; the length stayed the same, so only the bytes showed it, and `cache_read` dropped to 0.

Instead: put a small logging reverse proxy in front of the inference port, dump each `/v1/chat/completions` body, and diff the `messages` arrays. Build it before the third theory.

## 🧪 11. Distrust your own benchmark

If every model scores 100%, the test is broken, not the models. Checkers lie too: a scorer that grades string shape awards points to fabricated output. A hostname-matching scorer once graded the prose preamble instead of the data row and gave a correct report 24/28.

Your token counter can be blind. Measured 2026-10-01: one model reported `usage.reasoning = 0` on all 125 turns of a session whose transcript held 212,880 characters (about 53,000 tokens) of thinking text. Any metric read from `usage` undercounts such a model by roughly that much.

Instead: give each scorer a regression suite, one known-good answer in the exact format you will receive and one known-fabricated answer. Count characters in a transcript once before trusting `usage`.
