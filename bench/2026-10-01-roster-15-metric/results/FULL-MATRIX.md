
## Round 1 - instrument columns (auto-scored)

| model | intel | acc | fmt | calib | refus | coder | agentic | endure | cite | render | tok/correct | prefill8k | decode |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemma4-dense-mtp | 87.5% (n=8) | 100.0% (n=6) | 100.0% (n=2) | - | - | 100.0% | 100.0% | 100.0% | 100.0% | - | 1701 | 224 | 30.9 |
| gemma4-moe-mtp | 90.9% (n=11) | 100.0% (n=6) | 83.3% (n=6) | 100.0% (n=6) | 100.0% (n=6) | 100.0% | 100.0% | 100.0% | 100.0% | 7/7 | 2654 | 1341 | 90.3 |
| gpt-oss | 100.0% (n=16) | 100.0% (n=12) | 83.3% (n=6) | 100.0% (n=6) | 100.0% (n=6) | 100.0% | 100.0% | 100.0% | 0.0% | 7/7 | 703 | 1551 | 71.3 |
| laguna-xs | 72.7% (n=11) | 100.0% (n=6) | 100.0% (n=6) | 100.0% (n=6) | 100.0% (n=6) | 100.0% | 100.0% | 100.0% | 75.0% | 7/7 | 2336 | 1182 | 72.6 |
| mistral-small4 | 56.2% (n=16) | 91.7% (n=12) | 50.0% (n=6) | 100.0% (n=6) | 100.0% (n=6) | 100.0% | 100.0% | 75.0% | 100.0% | 7/7 | 547 | 472 | 40.0 |
| muse-glimmer | 100.0% (n=6) | - | - | - | - | 100.0% | 100.0% | 100.0% | 50.0% | - | 849 | 290 | 13.8 |
| qwen3.6 | 100.0% (n=8) | 100.0% (n=6) | 100.0% (n=6) | 100.0% (n=4) | - | 100.0% | 100.0% | 100.0% | 100.0% | - | 2136 | 1037 | 58.5 |
| qwen3.8 | 87.5% (n=8) | 100.0% (n=6) | 100.0% (n=6) | 100.0% (n=6) | 100.0% (n=4) | 100.0% | 100.0% | 100.0% | 100.0% | - | 612 | 230 | 26.2 |
| tiel-coder | 87.5% (n=16) | 100.0% (n=12) | 100.0% (n=6) | 100.0% (n=6) | 100.0% (n=6) | 100.0% | 100.0% | 100.0% | 100.0% | 7/7 | 677 | 1161 | 57.6 |

## Round 2 - the hard battery (where round 1 hit the ceiling)

| model | intel-H | acc-H | calib-H | coder-H | agentic-H | 110k recall | 110k prefill | tok/correct-H |
|---|---|---|---|---|---|---|---|---|
| gemma4-dense-mtp | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | - | - | 1626 |
| gemma4-moe-mtp | 100.0% | 83.3% | 100.0% | 100.0% | 100.0% | 100.0% | 368 t/s | 3175 |
| gpt-oss | 83.3% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 223 t/s | 561 |
| laguna-xs | 83.3% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 533 t/s | 2900 |
| mistral-small4 | 50.0% | 50.0% | 100.0% | 100.0% | 50.0% | - | - | 589 |
| muse-glimmer | 100.0% | - | 100.0% | 100.0% | 100.0% | 100.0% | 185 t/s | 629 |
| qwen3.6 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 397 t/s | 2501 |
| qwen3.8 | 83.3% | 100.0% | 100.0% | 100.0% | 100.0% | - | - | 589 |
| tiel-coder | 83.3% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 401 t/s | 467 |

## Judged columns (my scoring, blind, rubric fixed before the run)

| model | helpful/5 | friendly/5 | planner/6 | prose/5 | research/4 |
|---|---|---|---|---|---|
| gemma4-dense-mtp | 5 | 5 | 5 | - | 3 |
| gemma4-moe-mtp | 5 | 4.5 | 5.5 | 3 | 3 |
| gpt-oss | 4.67 | 5 | 6 | 2 | 3 |
| laguna-xs | 3.67 | 3.5 | 5 | 2 | 3.5 |
| mistral-small4 | 2.67 | 4.5 | 4 | 2 | - |
| muse-glimmer | 5 | - | - | - | 4 |
| qwen3.6 | 4.67 | 5 | 6 | 4 | 4 |
| qwen3.8 | 5 | - | - | - | 4 |
| tiel-coder | 5 | 5 | 6 | 5 | 4 |

## System during the run

| model | load s | peak resident | min MemAvail | swap moved | max GPU |
|---|---|---|---|---|---|
| gemma4-dense-mtp | 21.0s | 30.7 GiB | 14.2 GiB | 0.4 GiB | 100% |
| gemma4-moe-mtp | 8.3s | 25.2 GiB | 29.8 GiB | 0.2 GiB | 83% |
| gpt-oss | 5.8s | 4.8 GiB | 5.1 GiB | 0.1 GiB | 87% |
| laguna-xs | 7.5s | 7.3 GiB | 46.4 GiB | 0.1 GiB | 92% |
| mistral-small4 | 42.5s | 29.6 GiB | 5.2 GiB | 1.9 GiB | 100% |
| muse-glimmer | 8.5s | 8.5 GiB | 42.8 GiB | 0.4 GiB | 98% |
| qwen3.6 | 13.1s | 25.2 GiB | 29.8 GiB | 0.4 GiB | 94% |
| qwen3.8 | 11.7s | 19.2 GiB | 29.8 GiB | 0.4 GiB | 97% |
| tiel-coder | 9.6s | 8.3 GiB | 42.8 GiB | 0.4 GiB | 88% |

## Incidents

- **gemma4-dense-mtp** (load 21.0s): 1 probe errors; 1 truncated; 1 tool errors
- **gemma4-moe-mtp** (load 8.3s): 1 truncated; 1 tool errors
- **gpt-oss** (load 5.8s): 1 tool errors
- **laguna-xs** (load 7.5s): 2 tool errors
- **mistral-small4** (load 42.5s): 1 truncated; 2 tool errors; pi cells re-run at --thinking high: the template rejects 'medium' (HTTP 500)
- **muse-glimmer** (load 8.5s): 2 probe errors; 1 tool errors
- **qwen3.6** (load 13.1s): 2 tool errors
- **qwen3.8** (load 11.7s): 1 probe errors; 1 tool errors
- **tiel-coder** (load 9.6s): clean
