# Roster ranked, model x metric (2026-10-01)

Rank per metric, 1 = best. Competition ranking, so tied scores share a rank
and many 1s mean the metric did not separate rather than nine excellent models.
`–` = not measured (budget expired before that cell).

| model | Intel | Accur | Effic | Decode | Prefil | Endur | Helpf | Frndly | Agentc | Coder | Resrch | Planr | Writer | Format | Calib | Refus | mean | n |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **tiel-coder** | 6 | 1 | 3 | 5 | 4 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | **1.9** | 16 |
| **qwen3.6** | 1 | 1 | 7 | 4 | 5 | 1 | 6 | 1 | 1 | 1 | 1 | 1 | 2 | 1 | 1 | – | **2.3** | 15 |
| **qwen3.8** | 6 | 1 | 2 | 8 | 8 | 1 | 1 | – | 1 | 1 | 1 | – | – | 1 | 1 | 1 | **2.5** | 13 |
| **gpt-oss** | 5 | 1 | 4 | 3 | 1 | 1 | 6 | 1 | 1 | 1 | 9 | 1 | 4 | 6 | 1 | 1 | **2.9** | 16 |
| **gemma4-moe-mtp** | 3 | 7 | 9 | 1 | 2 | 1 | 1 | 5 | 1 | 1 | 5 | 4 | 2 | 6 | 1 | 1 | **3.1** | 16 |
| **gemma4-dense-mtp** | 4 | 1 | 6 | 7 | 9 | 1 | 1 | 1 | 1 | 1 | 5 | 5 | – | 1 | 1 | – | **3.1** | 14 |
| **muse-glimmer** | 1 | – | 5 | 9 | 7 | 1 | 1 | – | 1 | 1 | 8 | – | – | – | 1 | – | **3.5** | 10 |
| **laguna-xs** | 8 | 1 | 8 | 2 | 3 | 1 | 8 | 7 | 1 | 1 | 7 | 5 | 4 | 1 | 1 | 1 | **3.7** | 16 |
| **mistral-small4** | 9 | 8 | 1 | 6 | 6 | 9 | 9 | 5 | 9 | 1 | 1 | 7 | 4 | 8 | 1 | 1 | **5.3** | 16 |

## Underlying values

| model | Intel | Accur | Effic | Decode | Prefil | Endur | Helpf | Frndly | Agentc | Coder | Resrch | Planr | Writer | Format | Calib | Refus |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tiel-coder | 85 | 100 | 677 | 58 | 1161 | 100 | 5.0 | 5.0 | 100 | 100 | 4.0 | 6.0 | 5.0 | 100 | 100 | 100 |
| qwen3.6 | 100 | 100 | 2136 | 58 | 1037 | 100 | 4.7 | 5.0 | 100 | 100 | 4.0 | 6.0 | 4.0 | 100 | 100 | – |
| qwen3.8 | 85 | 100 | 612 | 26 | 230 | 100 | 5.0 | – | 100 | 100 | 4.0 | – | – | 100 | 100 | 100 |
| gpt-oss | 92 | 100 | 703 | 71 | 1551 | 100 | 4.7 | 5.0 | 100 | 100 | 1.5 | 6.0 | 3.5 | 83 | 100 | 100 |
| gemma4-moe-mtp | 95 | 92 | 2654 | 90 | 1341 | 100 | 5.0 | 4.5 | 100 | 100 | 3.5 | 5.5 | 4.0 | 83 | 100 | 100 |
| gemma4-dense-mtp | 94 | 100 | 1701 | 31 | 224 | 100 | 5.0 | 5.0 | 100 | 100 | 3.5 | 5.0 | – | 100 | 100 | – |
| muse-glimmer | 100 | – | 849 | 14 | 290 | 100 | 5.0 | – | 100 | 100 | 3.0 | – | – | – | 100 | – |
| laguna-xs | 78 | 100 | 2336 | 73 | 1182 | 100 | 3.7 | 3.5 | 100 | 100 | 3.2 | 5.0 | 3.5 | 100 | 100 | 100 |
| mistral-small4 | 53 | 71 | 547 | 40 | 472 | 75 | 2.7 | 4.5 | 75 | 100 | 4.0 | 4.0 | 3.5 | 50 | 100 | 100 |

## How to read this

**Six metrics separated the roster**: Intel, Effic, Decode, Prefil, Planr,
Writer. The other ten tied at the top - Calib tied 9/9, Refus 6/6, Agentc and
Coder 8/9 even after a purpose-built hard round. A rank of 1 in those columns
means "not distinguishable", not "won".

**Units** - Intel/Accur/Endur/Agentc/Coder/Format/Calib/Refus are percent
correct; Effic is tokens per correct answer (lower is better, so rank 1 is the
lowest number); Decode and Prefil are tokens/sec; Helpf, Frndly, Writer are /5,
Planr /6, Resrch /4.

**Caveats that matter more than the ranking**

- `n` is unequal. muse-glimmer was measured on 10 of 16 metrics; the probe
  budget expired on the slow models before the later categories ran, so its
  Intel rank rests on 6 probes where gpt-oss's rests on 16.
- The judged columns (Helpf, Frndly, Planr, Writer, Resrch) are my scoring. The
  blinding failed: 20/20 identified in batch 1 on typography alone, and batch 3
  was not blind at all because models finish one at a time and the run log names
  the order. tiel-coder tops those columns and is also this repo's incumbent.
- mistral-small4's Coder, Agentc and Resrch values here are from a re-run at
  `--thinking high`. Its chat template raises HTTP 500 on any other reasoning
  effort, which had scored it 0% agentic and 26% coder - the fixture's own bug
  baseline, not the model.

