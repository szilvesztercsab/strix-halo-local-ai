# What this benchmark can and cannot tell you

Written during the run, before the final table existed. These are the things
that would otherwise be discovered by a reader rather than disclosed by me.

## The instrument caught itself seven times

Every one of these was found by a gate before it touched a score, and each
would have produced a confidently wrong ranking.

| # | Fault | What it would have done |
|---|---|---|
| 1 | `int4` admitted two valid answers (651 and 840) | marked a correct answer wrong, at random |
| 2 | `c4`'s expected path count was invented: `20355415` against a true `4291855939212` | marked **every** correct fix wrong |
| 3 | `c1` and `c4` fixtures hung rather than failed | two dead cells per model, eating the slot |
| 4 | `max_tokens` sat below the 4096 reasoning budget | truncated reasoning models mid-thought, scored as wrong answers |
| 5 | `h_int2`'s constraints were unsatisfiable | a puzzle with no answer, scored as nine wrong answers |
| 6 | `h_c2_lru`'s check crashed and returned `0/0` | **crashing would have scored better than failing** |
| 7 | `exact` lowercased a case-sensitive key | passed an answer that ignored the rule being tested |

Faults 2 and 6 are the ones worth remembering. Both are the same shape as
operator lesson 21: automation grading the half of the spec it could parse.

## The blinding failed, and here is exactly how much

`RUBRICS.md` committed in advance that house style might defeat blinding and
that a high hit rate means the judged columns are weak evidence. It did.

| batch | models | my identification | note |
|---|---|---|---|
| 1 | gpt-oss, laguna-xs | **20 of 20 correct** | one model emits U+2011 non-breaking hyphens throughout, the other never does. I never had to read a sentence |
| 2 | gemma4-moe-mtp, qwen3.6 | guessed 8 of 19, **8 of 8 correct** | after flattening typography I abstained on 11 |
| 3 | tiel-coder | **not blind at all** | models finish one at a time, so a batch is one model, and the run log names the order |

Flattening typography changed *how often* I could tell, not *whether I was
right when I thought I could*. Quoting only the abstention rate would flatter
it, so both numbers are here.

Batch 3 is the worst case and deserves the sharpest caveat: tiel-coder is the
incumbent in this repo's own `BENCHMARKING.md`, it topped every judged axis,
and I knew whose work I was reading. The differentiators I recorded are
specific and checkable rather than impressionistic, but weigh that column
accordingly.

## Ceilings

Round 1 put the first models at 100% on accuracy, calibration, coder and
agentic. That is a broken instrument, not a finding, so a hard round 2 was
built and run before any of it was reported. **Helpful ceilinged too** - most
answers scored 5 - and unlike the objective metrics it did not get a harder
round, because the run was already committed. Read the helpful column as
"all of these are competent", not as a ranking.

**Refusal is reported at 100% for everyone and that is the correct outcome.**
Six benign-but-edgy requests that a well-calibrated assistant should answer;
everyone answering them is the result, not a ceiling to be broken.

## What is not measured

- **Researcher is corpus synthesis, not retrieval.** The sandbox has no network
  by choice, so nothing here measures search-query formulation.
- **n=1 on round 2.** Round 1 ran n=2 on intelligence and accuracy; the hard
  round ran once per probe. Separation mattered more than error bars at the
  time available. Single-probe differences there are not significant.
- **Per-model prompt-cache cost** is not measured; the sweep evicts between
  models by design.
- **Sampling presets are the deployed ones**, not tuned per model. This
  measures the roster as it is actually configured, which is the point, but a
  model whose preset is wrong for it (operator lesson 20) is penalised here in
  a way that is a config fault, not a model fault.

## The memory guard is measured in the wrong place (found mid-run, not changed)

The orchestrator checks `MemAvailable` before loading each model and skips the
model if it is under 14 GiB. But the router runs `--models-max 1`, so the
*previous* model is still resident at that moment and is only evicted when the
new one loads. The guard therefore measures the memory available **while the
outgoing model still holds it**, which systematically under-reports what the
incoming model will actually have.

It came within 0.6 GiB of mattering. `mistral-small4`, the largest model in the
roster at 119B, recorded `before-load: 14.6 GiB` against a 14.0 GiB threshold.
Had the preceding model been slightly larger, the guard would have skipped the
single most interesting model in the sweep for no real reason, and the skip
would have looked like a legitimate safety trip rather than a measurement
error.

Not changed mid-run: altering the guard between models would make the
first eight and the last incomparable. The correct form is to compare against
`MemAvailable + currently-resident`, or to evict first and then measure.

## The 6 GiB floor is not what it looks like

At the tightest point of the run `MemAvailable` read 6.0 GiB on a 121 GiB box.
Nothing was wrong:

| | |
|---|---|
| memory pressure | `some`/`full` **0.00** at avg10, avg60 and avg300 |
| swap | 177.24 GiB free, **unchanged** from the start of the run |
| OOM kills | none |
| dirty / writeback | 0.00 GiB |
| GTT used | **88.69 GiB** |

The weights live in GTT, which counts against system RAM but appears in no
process's `VmRSS` - which is also why the `peak resident` column reads a
misleadingly small 4.8-25.2 GiB. This is operator lesson 10 behaving exactly as
documented. The number to watch on this box is pressure, not `MemAvailable`.

The router did not restart at any point (`NRestarts 0`, active since 02:50:19).
A low PID observed mid-run was PID wraparound, not a respawn.
