# Muse Glimmer 1.5 30B: drafter tuning for speed (2026-12-31)

llama.cpp b13732, Vulkan, Ryzen AI Max+ 395. Speed only: **no quality test**. The model file (UD-Q4_K_XL) is unchanged, and a drafter only proposes tokens that the model then checks.

## Applied

```ini
spec-draft-model = .../dflash/dflash-Muse-Glimmer-1.5-30B-Q4_K_M.gguf   # was Q8_0
spec-draft-n-max = 7                                                    # was unset (default 3)
spec-draft-p-min = 0.5                                                  # was unset
```

## Standard depth sweep, through the router

Same script and method as [roster-depth](../2026-12-30-roster-depth/RESULTS.md) (default effort, random code filler, 4 runs of 256 tokens). Raw: [sweep.jsonl](sweep.jsonl).

| decode t/s | shallow | 2k | 28k | 100k |
|---|---:|---:|---:|---:|
| previous (2026-12-30) | 24.7 | 37.7 | 26.1 | 23.4 |
| applied | 26.5 | 39.3 | 28.4 | 21.6 |

The differences are about as large as the spread between runs (100k runs: 20.0 to 24.0; shallow: 23.2 to 29.9). On these prompts the gain is small. Prefill is unchanged (355 / 341 / 297 t/s at 2k / 28k / 100k).

## Fixed-prompt comparison, direct server

[tune.py](tune.py), same seeded prompts for every setting, reasoning effort low (`think`: xhigh), 400 tokens, one run per cell. `edit` repeats a code block with a rename, which speculation favours. Raw: [tune.jsonl](tune.jsonl). Treat differences of 1-2 t/s as noise.

| setting | code | prose | think | edit | 2k | 28k | 100k | mean of first six |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| previous preset | 28.4 | 25.4 | 24.3 | 36.3 | 28.6 | 27.9 | 23.4 | 28.5 |
| length 7, p-min 0.5 (**applied**) | 33.9 | 23.9 | 27.6 | 66.8 | 33.8 | 31.4 | 24.9 | 36.2 |
| length 7, p-min 0.5, ubatch 512 | 31.8 | 23.4 | 29.0 | 67.6 | 33.5 | 30.3 | 22.5 | 35.9 |
| length 5, ubatch 512 | 33.5 | 26.7 | 28.9 | 58.0 | 35.6 | 33.6 | 25.1 | 36.1 |

All settings tried:

| setting | code | prose | think | edit | 2k | 28k | mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| previous preset (Q8 drafter, length 3) | 29.2 | 24.4 | 26.1 | 35.9 | 28.5 | 28.0 | 28.7 |
| no drafter | 14.4 | 14.4 | 14.4 | 14.3 | 14.2 | 13.9 | 14.3 |
| Q8 drafter, length 7 | 34.9 | 22.7 | 26.1 | 60.4 | 29.4 | 29.3 | 33.8 |
| Q8, 11 | 25.5 | 14.5 | 16.3 | 49.1 | 23.1 | 17.6 | 24.3 |
| Q8, 15 | 23.1 | 14.6 | 17.3 | 58.5 | 21.1 | 18.2 | 25.5 |
| Q4_K_M drafter, length 3 | 30.5 | 26.2 | 27.4 | 38.2 | 28.8 | 28.8 | 30.0 |
| Q4_K_M drafter, length 4 | 32.3 | 25.4 | 27.0 | 42.6 | 30.5 | 31.6 | 31.6 |
| Q4_K_M drafter, length 5 | 35.0 | 25.7 | 29.2 | 58.0 | 31.2 | 30.8 | 35.0 |
| Q4_K_M drafter, length 7 | 33.0 | 26.1 | 25.9 | 63.5 | 36.4 | 26.3 | 35.2 |
| Q4_K_M drafter, length 11 | 20.8 | 15.4 | 18.4 | 53.0 | 18.4 | 17.4 | 23.9 |
| Q4_K_M drafter, length 15 | 26.0 | 14.2 | 18.3 | 63.1 | 24.0 | 20.3 | 27.7 |
| Q4, 7, p-min 0.5 (**applied**) | 33.7 | 23.8 | 26.1 | 66.8 | 33.9 | 31.2 | 35.9 |
| Q4, 7, p-min 0.75 | 33.6 | 23.7 | 22.2 | 59.0 | 30.2 | 25.5 | 32.4 |
| Q4, 15, p-min 0.75 | 27.0 | 19.6 | 19.9 | 57.8 | 21.9 | 25.7 | 28.7 |
| Q4, 7, `ngram-mod` added | 38.5 | 26.7 | 27.3 | 57.0 | 43.6 | 25.8 | 36.5 |
| Q4, 5, `draft-dflash` | 37.6 | 27.3 | 29.8 | 58.7 | 31.5 | 31.4 | 36.1 |
| Q4, 7, p-min 0.5, `draft-dflash` | 34.8 | 23.1 | 34.2 | 66.8 | 33.8 | 31.2 | 37.3 |
| `draft-dflash`, 5, ubatch 512 | 35.0 | 25.7 | 29.8 | 57.8 | 35.2 | 33.6 | 36.2 |
| `draft-dflash`, 5, q8_0 KV | 37.5 | 25.6 | 27.7 | 53.4 | 32.8 | 31.5 | 34.8 |
| `draft-dflash`, 5, `load-mode none` | 32.9 | 26.5 | 28.5 | 58.0 | 31.2 | 31.5 | 34.8 |
| `draft-dflash`, 5, `ngram-mod` added | 33.4 | 26.7 | 28.3 | 50.9 | 31.2 | 31.3 | 33.6 |
| `draft-dflash`, 5, **UD-Q3_K_XL model** | 27.2 | 24.5 | 26.8 | 39.8 | 27.6 | 30.0 | 29.3 |

## Readings

- Final run: the mean of the first six cells goes from 28.5 to 36.2 t/s (+27%), but without `edit` only from 26.9 to 30.1 (+12%). Prose does not gain.
- Draft length 11 and 15 (Meta recommends 15) are slower than 7 here on everything but edits.
- The 3-bit model is slower than 4-bit with the same drafter, so it buys nothing.
- Without a drafter, decode is about 14 t/s at every depth.
- ubatch 512 frees 3 GB of GTT and costs about 4% prefill. q8_0 KV and `load-mode none` make no clear difference.
- Peak temperature was 93-97 C. No swap growth in any reported run.
