# Qwen4 35B-A3B: Q2_K to UD-Q4_K_XL

*Point-in-time, 2026-12-31. Ryzen AI Max+ 395, 128 GB, llama.cpp b13732, Vulkan.*

`qwen4-35b` moved from bartowski Q2_K to unsloth UD-Q4_K_XL with the built-in MTP head at `spec-draft-n-max = 2`. Speed is about the same. **Quality was not measured here.**

## Same sweep as the roster

Q4 rows come from [`sweep.jsonl`](sweep.jsonl), produced by [roster-depth `sweep.py`](../2026-12-30-roster-depth/sweep.py) through the router. Q2 rows are the [2026-12-30 sweep](../2026-12-30-roster-depth/RESULTS.md).

| depth | decode Q2 | decode Q4 | prefill Q2 | prefill Q4 | accepted Q2 | accepted Q4 |
|---|---:|---:|---:|---:|---:|---:|
| first | 62.4 | 60.9 | 775 | 873 | 38% | 69% |
| shallow | 66.8 | 65.4 | – | – | 41% | 61% |
| 2k | 64.8 | 63.1 | 1210 | 1240 | 44% | 60% |
| 28k | 59.8 | 65.1 | 1108 | 1127 | 42% | 68% |
| 100k | 55.5 | 57.3 | 1036 | 1038 | 41% | 60% |

Speeds are tokens/s. The two runs differ in more than the quant: Q2 ran with an external MTP drafter at n-max 3, Q4 with the built-in head at n-max 2, and the filler text is drawn at random. Read gaps of a few tokens/s as noise.

No Q4 cell grew swap.

## Tuning

[`tune.py`](tune.py) on a direct `llama-server`: decode is the mean of four fixed prompts, 400 tokens each. These numbers are not comparable with the sweep above. The drafter files it names, and the Q2 weights, have since been deleted.

| config | decode | prefill 28k | accepted | peak GTT, GiB |
|---|---:|---:|---:|---:|
| q4-none | 51.5 | 1266 | – | 26.9 |
| q4-mtp1 | 62.0 | 1135 | 76% | 28.4 |
| q4-mtp2 | 67.2 | 1126 | 67% | 28.6 |
| q4-mtp3 | 65.8 | 1123 | 55% | 28.5 |
| q4-mtp4 | 58.6 | 1120 | 48% | 28.5 |
| q4-mtp2-pmin0.5 | 61.2 | 1125 | 74% | 28.5 |
| q4-mtp4-pmin0.5 | 56.0 | 1131 | 58% | 28.5 |
| q4-mtp4-pmin0.75 | 58.5 | 1134 | 82% | 28.4 |
| q4-dflash4 (invalid: wrong drafter type) | 57.2 | 1181 | 30% | 28.7 |
| q4-dflash8 (invalid: wrong drafter type) | 47.3 | 1187 | 19% | 28.8 |
| q4-dflash16 (invalid: wrong drafter type) | 50.0 | 1176 | 19% | 28.8 |
| q4-mtp2-ub1024 | 67.3 | 1045 | 65% | 27.2 |
| q4-mtp2-ub512 | 67.6 | 935 | 67% | 26.8 |
| q2-mtp3 | 63.4 | 1100 | 41% | 20.5 |
| q2-mtp2 | 70.7 | 1097 | 55% | 20.5 |
| q4-mtp2-engramcpu | 64.2 | 1081 | 67% | 27.8 |
| q4-mtp2-mmap | 63.7 | 1081 | 67% | 27.8 |
| q4-mtp2-f16kv | 67.1 | 1126 | 65% | 31.2 |
| q4-mtp2 | 67.8 | 1119 | 67% | 28.4 |
| q2-mtp2 | 70.2 | 1100 | 55% | 20.6 |
| q4-mtp2 | 67.3 | 1111 | 67% | 28.3 |
| q2-mtp2 | 70.1 | 1100 | 55% | 20.5 |
| q4-mtp2 | 66.8 | 1121 | 67% | 28.4 |
| q4-df2-3 | 59.0 | 1178 | 34% | 28.7 |
| q4-df2-5 | 55.5 | 1176 | 26% | 28.7 |
| q4-df2-7 | 50.1 | 1173 | 19% | 28.8 |
| q4-df2-12 | 50.1 | 1187 | 19% | 29.0 |
| q4-df2unsloth-5 | 56.2 | 1176 | 26% | 28.7 |
| q2-mtp2 | 70.5 | 1102 | 55% | 20.6 |
| q2-df2-3 | 68.0 | 1148 | 34% | 19.3 |
| q2-df2-5 | 61.5 | 1152 | 25% | 19.3 |
| q2-df2-7 | 52.6 | 1151 | 17% | 19.3 |

MTP at n-max 2 was the best Q4 setting. DFlash2 lost to it on both quants with these two drafter files on llama.cpp.
