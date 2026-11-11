# Tuned roster, 2026-11-11 - results

Instrument readings only; judgment is in the last section and labelled. `-` = not measured (never zero).

## Speed leaderboard (decode t/s, mean of 4 long-timeout runs; shallow ~0.7k prompt)

| rank | model | decode shallow | decode @28k | decode @100k | prefill @6k | prefill @28k | prefill @100k | load s |
|---|---|---|---|---|---|---|---|---|
| 1 | **lfm2.5** | 100.9 | 78.2 | 51.4 | 2600 | 2041 | 1218 | 5.1 |
| 2 | **gemma4-moe-mtp** | 89.9 | 66.7 | 44.2 | 1638 | 1139 | 598 | 8.6 |
| 3 | **qwen3.6** | 80.3 | 67.6 | 50.4 | 1293 | 974 | 561 | 9.0 |
| 4 | **gpt-oss** | 72.5 | 57.9 | 39.9 | 2044 | 1382 | 693 | 5.1 |
| 5 | **nemotron-lightning** | 71.6 | 60.4 | 58.6 | 1813 | 1442 | 912 | 7.0 |
| 6 | **holo4** | 70.4 | 57.8 | 41.4 | 1325 | 1047 | 617 | 8.7 |
| 7 | **north-mini-code** | 64.6 | 49.9 | 35.4 | 1316 | 974 | 579 | 7.3 |
| 8 | **tiel-coder** | 64.5 | 55.3 | 44.3 | 1258 | 958 | 558 | 9.6 |
| 9 | **laguna-xs** | 63.8 | 50.3 | 36.3 | 1284 | 938 | 515 | 12.1 |
| 10 | **minicpm-v-4.7** | 62.4 | 50.0 | 37.4 | 1342 | 1053 | 618 | 8.1 |
| 11 | **gemma4-dense-mtp** | 32.8 | 22.5 | 12.6 | 311 | 244 | 138 | 12.6 |
| 12 | **qwen3.8** | 24.8 | 21.2 | 16.4 | 321 | 277 | 187 | 8.2 |
| 13 | **muse-glimmer** | 13.8 | 13.5 | 12.7 | 364 | 337 | 271 | 10.0 |

Tokens are the engine's own `prompt_tokens`: the '28k' column is ~27-29k real tokens, '100k' is ~93-99k.

## Capability (round 1: all 13 models; hard battery: 4 finalists)

| model | Intel | Accur | coder | agentic | retention | hard Intel | hard Accur | hard coder | hard agentic | 110k recall | tok/correct (hard) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| tiel-coder | 90% (n=10) | 100% | 100% | 100% | 100% | 83% | 100% | 100% | 100% | 100% | 450 |
| qwen3.6 | 100% (n=8) | - | 100% | 100% | 100% | 83% | 100% | 100% | 100% | 100% | 2867 |
| gemma4-moe-mtp | 88% (n=8) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 3240 |
| laguna-xs | 100% (n=7) | - | 100% | 100% | 100% | 80% | 60% | 100% | 100% | 100% | 3451 |
| holo4 | 100% (n=8) | 100% | 100% | 100% | 75% | - | - | - | - | - | - |
| minicpm-v-4.7 | 100% (n=14) | 100% | 100% | 100% | 100% | - | - | - | - | - | - |
| nemotron-lightning | 88% (n=8) | 100% | 100% | 86% | 100% | - | - | - | - | - | - |
| north-mini-code | 100% (n=8) | 100% | 100% | 86% | 50% | - | - | - | - | - | - |
| lfm2.5 | 100% (n=8) | 100% | 100% | 100% | 100% | - | - | - | - | - | - |
| gpt-oss | 100% (n=11) | 100% | 100% | 100% | 100% | - | - | - | - | - | - |
| qwen3.8 | 88% (n=8) | 100% | 100% | - | 100% | - | - | - | - | - | - |
| gemma4-dense-mtp | 100% (n=6) | - | 100% | - | 100% | - | - | - | - | - | - |
| muse-glimmer | 100% (n=6) | - | 100% | - | 100% | - | - | - | - | - | - |

## Default-seat test: same two checkable coder tasks through each harness (no config edited)

| model | harness | passed | wall s | output tokens | tool events |
|---|---|---|---|---|---|
| tiel-coder | pi | 2/2 | 29 | 3940 | 30 |
| tiel-coder | omp | 2/2 | 59 | 3142 | 46 |
| tiel-coder | opencode | 2/2 | 31 | 917 | 8 |
| qwen3.6 | pi | 2/2 | 27 | 4974 | 38 |
| qwen3.6 | omp | 2/2 | 42 | 3952 | 58 |
| qwen3.6 | opencode | 2/2 | 31 | 1174 | 9 |
| gemma4-moe-mtp | pi | 2/2 | 64 | 18073 | 42 |
| gemma4-moe-mtp | omp | 2/2 | 72 | 8158 | 54 |
| gemma4-moe-mtp | opencode | 2/2 | 62 | 3433 | 10 |

Opencode's token and tool counts come from a different event shape that the parser reads only partly; compare pass and wall time across harnesses, not those two columns.


## Resource record (llmhw after the shallow decode runs; derived KV + compute = GPU memory minus weights files)

| model | weights GiB | GPU memory GiB | KV + compute GiB | speculation acceptance |
|---|---|---|---|---|
| tiel-coder | 22.0 | 32.5 | 10.5 | 1461 / 1738 drafted tokens accepted (84%) |
| qwen3.6 | 21.9 | 32.5 | 10.5 | 7410 / 9179 drafted tokens accepted (81%) |
| gemma4-moe-mtp | 14.8 | 26.0 | 11.2 | 5932 / 7384 drafted tokens accepted (80%) |
| laguna-xs | 18.2 | 26.1 | 7.9 | - |
| holo4 | 20.7 | 28.4 | 7.7 | - |
| minicpm-v-4.7 | 20.8 | 28.2 | 7.5 | - |
| nemotron-lightning | 23.8 | 30.2 | 6.4 | 5550 / 6449 drafted tokens accepted (86%) |
| north-mini-code | 17.9 | 27.9 | 9.9 | - |
| lfm2.5 | 12.6 | 16.8 | 4.1 | - |
| gpt-oss | 11.3 | 15.9 | 4.6 | - |
| qwen3.8 | 16.3 | 31.2 | 14.9 | 7276 / 9449 drafted tokens accepted (77%) |
| gemma4-dense-mtp | 17.7 | 36.1 | 18.4 | 4047 / 5825 drafted tokens accepted (69%) |
| muse-glimmer | 18.4 | 21.6 | 3.2 | - |
