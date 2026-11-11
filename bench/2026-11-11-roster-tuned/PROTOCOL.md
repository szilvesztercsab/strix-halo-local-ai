# Tuned-roster benchmark, 2026-11-11 - protocol

Fixed before the first model output. Same instruments as `2026-10-01-roster-15-metric`
(probes, fixtures, checkers, rubrics, haystacks are copied unchanged and re-gated).

## Question

Which configured roster seat is the best default for pi, omp and opencode - fastest
and most capable at agentic work - once every model carries its vendor-recommended
settings and every supported speed mechanism (MTP/nextn heads).

## What is different from 2026-10-01

| | 2026-10-01 | this run |
|---|---|---|
| models | 9 | 13 (mistral-small4 dropped; lfm2.5, minicpm-v-4.7, holo4, north-mini-code, nemotron-lightning added) |
| configuration | as deployed that day | re-tuned from vendor cards + deep research; MTP heads on where the file carries one |
| tuning method | - | **no A/B of tuning choices**; adopted from sources and prior measurements |
| llama.cpp | b11103 | b12024 |
| per-model slot | 48 min round 1 + 32 min round 2 | 12 min round 1 (all models); hard battery + 110k depth for finalists only |
| probe repeats | 2 on INT/ACC | 1 (stated; error bars are wider) |

## Budget

Total wall clock 5 h for research, configuration, benchmark, default-seat test and write-up.
The benchmark has a hard global deadline of 3.0 h. Cells that do not run are `not measured`,
never zero. The slowest decoders are ordered last so a deadline costs them, not the fast models.

## Safety rails (unchanged)

- one model resident (`--models-max 1`), `--parallel 1`
- every call carries `max_tokens` and a wall-clock timeout
- load refused below 14 GiB effective MemAvailable or memory-pressure `full avg60` above 10
- swap and GTT recorded after every phase; run aborts a model on guard breach, not the box
- orchestrator never kills a process it did not start
- sandbox is a disposable directory; PATH shims block interactive capture tools

## Instrument vs judgment

Instrument columns (Intel, Accur, Effic, Decode, Prefil, Endur, Agentc, Coder, Format, Calib, Refus)
come from engine timings or checkers with verified answer keys. Judged columns (Helpf, Frndly,
Planr, Writer, Resrch) are scored blind by a separate reviewer agent against `RUBRICS.md`
and are reported apart; the reviewer is a Claude model, which is itself a bias to state.

## Resource record per model

load seconds, `llmhw` snapshot after load and at end (resident GPU memory, derived KV+compute,
context fill, last prefill/decode, speculation acceptance), MemAvailable, swap, GTT, GPU busy
after every phase.

## Default-seat test

The top candidates by agentic score and speed run one identical, checkable task through each
of pi, omp and opencode headless (no config edits), recording success, tool calls, tokens and
wall time. The default per harness is chosen from those readings; the choice itself is judgment
and is labelled as such.
