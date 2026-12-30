# Roster sweep: first request, shallow, 2k, 28k and 100k

Decode and prefill of all 24 router presets, measured 2026-12-30/31 on llama.cpp b13732, Vulkan RADV, through the router (`--models-max 1`) with each preset as configured (drafters, KV type, sampling). Speed only. Script: [sweep.py](sweep.py); raw rows: [results.jsonl](results.jsonl).

## Decode, t/s

| model | first | shallow | 2k | 28k | 100k | draft accepted (100k) |
|---|---:|---:|---:|---:|---:|---:|
| qwen3.6 | 126.7 | 98.6 | 107.7 | 93.2 | 78.9 | 68% |
| nemotron-lightning | 93.2 | 92.5 | 88.0 | 83.9 | 73.6 | 83% |
| qwen3.6-q3kxl | 125.2 | 95.5 | 105.2 | 86.4 | 73.4 | 64% |
| minicpm5-1b | 193.7 | 201.3 | 187.5 | 118.9 | 61.7 | none |
| qwen4-heretic-dangerous | 58.7 | 69.8 | 66.8 | 70.7 | 61.6 | 64% |
| tiel-coder | 66.4 | 76.2 | 78.2 | 71.6 | 59.3 | 85% |
| qwen4-q2 | 62.4 | 66.8 | 64.8 | 59.8 | 55.5 | 41% |
| lfm2.5 | 114.0 | 108.9 | 106.2 | 90.0 | 55.2 | none |
| gemma4-moe-mtp | 88.2 | 96.6 | 93.4 | 75.5 | 52.8 | 74% |
| flint-v1.1 | 84.1 | 75.9 | 78.5 | 66.9 | 47.2 | 33% |
| holo4 | 66.3 | 80.5 | 78.0 | 64.9 | 45.1 | none |
| minicpm-v-4.7 | 75.4 | 72.3 | 71.6 | 60.5 | 43.7 | none |
| gpt-oss | 70.5 | 80.3 | 78.5 | 63.7 | 42.6 | none |
| north-mini-code | 79.8 | 82.9 | 76.2 | 58.1 | 38.7 | none |
| gemma4-12b-mtp | 63.1 | 63.2 | 63.7 | 58.0 | 37.2 | 51% |
| inkling-2-mini | 33.7 | 31.8 | 37.8 | 35.4 | 33.4 | 51% |
| laguna-xs | 70.0 | 76.5 | 72.5 | 53.4 | 31.9 | none |
| qwen3.8-9b-heretic-dangerous | 36.8 | 39.8 | 39.5 | 35.9 | 29.7 | none |
| qwen3.8-iq2xxs | 27.0 | 36.2 | 38.0 | 37.4 | 27.2 | 74% |
| muse-glimmer-1.5 | 40.8 | 24.7 | 37.7 | 26.1 | 23.4 | 49% |
| gemma4-dense-mtp | 32.6 | 30.9 | 29.7 | 25.1 | 15.8 | 54% |
| k2-horizon-q2 | 55.5 | 61.3 | 56.8 | 31.9 | 14.9 | none |
| k2-horizon | 47.3 | 51.2 | 48.3 | 29.0 | 14.4 | none |
| k2-horizon-7b | 37.8 | 42.0 | 39.9 | 23.7 | 11.6 | none |

## Prefill, t/s

| model | first | 2k | 28k | 100k | first prompt, s | 100k prompt, s |
|---|---:|---:|---:|---:|---:|---:|
| qwen3.6 | 601 | 1836 | 1533 | 989 | 3.4 | 98 |
| nemotron-lightning | 819 | 1926 | 1700 | 1164 | 2.5 | 83 |
| qwen3.6-q3kxl | 1040 | 1612 | 1372 | 928 | 2.0 | 104 |
| minicpm5-1b | 7521 | 10255 | 3861 | 1473 | 0.3 | 65 |
| qwen4-heretic-dangerous | 811 | 1174 | 1131 | 1038 | 2.5 | 93 |
| tiel-coder | 877 | 1617 | 1340 | 865 | 2.5 | 111 |
| qwen4-q2 | 775 | 1210 | 1108 | 1036 | 2.6 | 93 |
| lfm2.5 | 2309 | 3050 | 2710 | 1784 | 0.9 | 54 |
| gemma4-moe-mtp | 1039 | 1852 | 1393 | 779 | 2.0 | 125 |
| flint-v1.1 | 1451 | 1912 | 1448 | 862 | 1.4 | 112 |
| holo4 | 526 | 1810 | 1531 | 993 | 3.9 | 97 |
| minicpm-v-4.7 | 1382 | 2057 | 1668 | 1046 | 1.5 | 92 |
| gpt-oss | 1068 | 2174 | 1663 | 978 | 1.9 | 99 |
| north-mini-code | 1225 | 1834 | 1299 | 832 | 1.8 | 115 |
| gemma4-12b-mtp | 845 | 836 | 681 | 435 | 2.4 | 220 |
| inkling-2-mini | 532 | 754 | 698 | 586 | 3.8 | 164 |
| laguna-xs | 1252 | 1621 | 1358 | 802 | 1.6 | 119 |
| qwen3.8-9b-heretic-dangerous | 927 | 1110 | 1073 | 826 | 2.2 | 116 |
| qwen3.8-iq2xxs | 143 | 310 | 284 | 227 | 14.6 | 424 |
| muse-glimmer-1.5 | 353 | 362 | 351 | 304 | 6.2 | 317 |
| gemma4-dense-mtp | 340 | 328 | 268 | 172 | 6.0 | 559 |
| k2-horizon-q2 | 1056 | 1110 | 668 | 326 | 1.9 | 295 |
| k2-horizon | 1263 | 1344 | 724 | 335 | 1.6 | 287 |
| k2-horizon-7b | 1259 | 1221 | 787 | 405 | 1.6 | 238 |

## Cells

| cell | prompt | runs | decode | prefill |
|---|---|---|---|---|
| first | about 2k tokens, very first request after a fresh load, no warm-up | 1 | that run | that run |
| shallow | about 50 to 200 tokens (one code, one prose), after a warm-up | 4 | mean | not reported (prompt too short) |
| 2k | about 2k tokens, new prompt each run | 4 | mean | mean |
| 28k, 100k | 28k and 96-97k real tokens (lfm2.5 reached 23k at "28k"); runs 2 to 4 reuse the cached prefix | 4 | mean | cold first run only (n=1) |

Up to 256 generated tokens per run. Prompts are random slices of Python standard library source (repeated filler flatters drafters), so slices differ between models and drafter acceptance moves with the content. A random nonce starts every new prompt.

## Conditions and limits

- Other resident servers (FLM on the NPU, sd-server, whisper-server) were left running and idle. No other client was connected to the router when a cell finished.
- Peak GPU temperature 93 C. Lowest available memory 46.6 GB.
- A watchdog killed the model process on more than 64 MB of swap growth, under 8 GB available, or over 100 C. It fired four times, on qwen4-q2 and qwen3.6, while the page cache was full of model files; about 750 MB of zram swap was in use afterwards. The script now drops model files from the page cache around each load, and no cell after that change grew swap. The aborted cells were rerun.
- qwen4-q2 shallow and 28k grew swap by 40 MB. Those two and muse-glimmer-1.5 shallow, 28k and 100k were measured before the page-cache change.
- One session, one machine; not comparable with [roster-tuned](../2026-11-11-roster-tuned/RESULTS.md) (different prompts, build and files).
