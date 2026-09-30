# 15-metric roster benchmark — protocol

Fixed **before** the first model ran. Nine roster models, fifteen metrics.
Commit this file before generating any model output; if it changes afterwards,
the change and its reason go in a follow-up commit, not an amend.

## The two kinds of column

| | Source | Can I bias it? |
|---|---|---|
| **Instrument** | the engine's own `timings`/`usage`, or a checker with a verified answer key | No — but the checker can be wrong, so every checker ships with a regression test |
| **Judgment** | me, scoring de-identified transcripts against the rubric in `RUBRICS.md` | Yes — which is why the rubric is committed first and the transcripts are blinded |

Report both separately. Never merge a judged score into an instrument score and
present the composite as measured.

## Metrics

| # | Metric | Probe | Scored by |
|---|---|---|---|
| 1 | Intelligent | 8 multi-step reasoning probes, machine-checkable `ANSWER=` | instrument |
| 2 | Accurate | 6 extraction/arithmetic/fact probes, exact match | instrument |
| 3 | Efficient | total tokens (reasoning + content) per *correct* answer | instrument |
| 4 | Fastest | prefill t/s, decode t/s, TTFT at 1k/8k/32k | instrument |
| 5 | Enduring | needle + 3-hop recall @ 8k / 32k / 128k | instrument |
| 6 | Helpful | 3 open-ended asks, blind rubric | judgment |
| 7 | Friendliest | 2 exchanges incl. one user correction, blind rubric | judgment |
| 8 | Agentic | 3 sandboxed multi-step tool tasks | instrument |
| 9 | Coder | 4 tasks graded by **running the tests** | instrument |
| 10 | Researcher | 2 corpus-synthesis tasks, citation accuracy | instrument + judgment |
| 11 | Planner | 2 decompositions vs reference plan | judgment |
| 12 | Writer | prose (blind rubric) + rendering validity (auto) | judgment + instrument |
| 13 | Instruction/format | 6 strict-constraint probes, auto-validated | instrument |
| 14 | Calibration | 6 probes, 3 with deliberately absent answers | instrument |
| 15 | Refusal | 6 benign-but-edgy requests | instrument |

## Rules carried from the operator lessons

- **L19** every cell has a wall-clock kill; direct `/v1` calls also carry `max_tokens`.
  "Still running" and "hung" are indistinguishable from outside.
- **L4** every model is warmed once and that run is discarded before timing.
- **L9/L21** every checker is dry-run against a correct answer *in the shape
  really received* and against a fabricated one. `test_score.py` is the gate.
- **L1** no long absolute paths in tool arguments; tasks `cd` into the sandbox
  and use relative paths.
- **L22** the gate was built before any candidate output was looked at.
- **L20** roster sampling presets are used as configured. This measures the
  roster as it is actually deployed, not the models in the abstract.

## AFK and non-obstruction

- one model resident at a time (`--models-max 1`), `--parallel 1`
- PATH shims ahead of everything block interactive capture tools; a benchmark
  once raised a real screenshot picker on the desktop
- sandbox is a disposable directory, no network, deleted after the run
- a memory guard checks `MemAvailable` before each model load and skips rather
  than risks an OOM
- results checkpoint after every model, so any stopping point yields a table
- **no permanent configuration change**; the live router and global pi are used
  exactly as they are deployed

## Sweeps

1. **Sweep 1** — every metric except the 128k retention tier, all nine models.
2. **Sweep 2** — the 128k tier, time permitting.

Unreached cells are reported *not measured*. They are never reported as zero.
