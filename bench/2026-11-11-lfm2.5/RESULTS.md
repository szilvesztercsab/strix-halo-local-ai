# LFM2.5-24B-A2B on the Strix Halo, 2026-11-11

Speed and plumbing only. **Quality was not measured**: no 15-metric run has happened yet.
Predictions were written before measuring: [`PREREGISTERED.md`](PREREGISTERED.md).
Raw data: [`raw/`](raw/). Scripts: [`scripts/`](scripts/).

Build `llama.cpp 0.8.0-dev (b12024)` · weights `LFM2.5-24B-A2B-QAD-Q4_0.gguf` (13.58 GB, sha256 matches upstream) ·
draft `LFM2.5-24B-A2B-DSpark-F16.gguf` (0.66 GB, sha256 matches upstream).

## Instrument readings

### Roster bench speed phase (same code as `RESULTS.md` 2026-10-01, run through the router)

| model | decode t/s | prefill t/s @5.9k |
|---|---:|---:|
| **lfm2.5** | **99.8** | **2546** |
| gemma4-moe-mtp | 90 | 1341 |
| gpt-oss | 71 | 1551 |
| laguna-xs | 73 | 1182 |

### Decode by depth (cold prompt, 600 generated tokens, temp 0.1)

| ctx | prefill t/s | decode, spec off | decode, DSpark n=3 | DSpark acceptance |
|---:|---:|---:|---:|---:|
| ~1k | 2345 | 93 (24-token reply) | — | — |
| 29k | 2047 | **76.3** | 55.2 | 42% |
| 99k | 1222 | **49.9** | 18.2 | 5.5% |

### DSpark draft head, 9 generations per config (prose, code, whole-file edit; 3 reps each)

| config | prose | code | edit | token-weighted | GTT | acceptance |
|---|---:|---:|---:|---:|---:|---:|
| off (3 independent servers) | 99 | 99 | 99 | 99.3 / 98.6 / 99.4 | 16.8 GiB | — |
| n-max 2 | 101 | 91 | 99 | 97.3 (−2.0%) | 21.2 | 79% |
| n-max 3 | 107 | 91 | 107 | 100.9 (+1.5%) | 21.1 | 72% |
| n-max 5 | 116 | 87 | 104 | 100.4 (+1.1%) | 21.3 | 58% |
| n-max 9 (round 1, 2 reps) | 72–81 | 43 | — | 0.45–0.8× | 21.4 | 37% |

### ubatch, first request on a fresh server, ~5.9k-token prompt, spec off

| ubatch | prefill t/s | vs 2048 |
|---:|---:|---:|
| 2048 | 2681 / 2660 (two servers) | — |
| 1024 | 2602 | −3% |
| 512 | 2329 | −13% |

### Plumbing, through the router

| check | result |
|---|---|
| thinking parsed into `reasoning_content`, answer in `content` | ✅ |
| `reasoning_effort` ∈ none…max (7 values) | all HTTP 200 |
| `reasoning_effort` changes anything | **no** — rendered prompt hash identical for every value; output byte-identical across 11 runs at temp 0 |
| `enable_thinking: false` | **ignored** — still thinks |
| tool call, turn 1 (Pythonic `<\|tool_call_start\|>` parsed to OpenAI `tool_calls`) | ✅ `get_weather {"city":"Oslo","unit":"c"}` |
| tool turn 2 with OpenAI-style **string** `arguments` in history | ✅ HTTP 200 (the template raises on string arguments, so the server evidently converts them first) |
| streaming tool call reassembled from deltas | ✅ |
| prompt cache across turns (3019-token conversation) | ✅ turn 2: `prompt_n` 23, `cache_n` 3015 |
| load time | 2–9 s (weights in page cache) |
| resident | 16.8 GiB (spec off), 21.2 GiB (DSpark) |

### What it spends tokens on (spec off, 9 generations per prompt)

| prompt | mean completion tokens | reasoning chars | answer chars | empty answers |
|---|---:|---:|---:|---:|
| 250-word prose | 3769 | 14411 | 1537 | 1/9 |
| code function + tests | 2978 | 10231 | 227 | 8/9 |
| add type hints to a 112-line file | 4000 (cap) | 13789 | 1111 | 4/9 |

The empty answers are the test's `max_tokens` (3000 / 4000) running out inside the thinking phase; the
preset's own `reasoning-budget` is 4096, so it never fired here. It shows the thinking length, not a failure rate.

## Prediction scorecard

| prediction | outcome |
|---|---|
| decode, spec off: 100 [85–120] | **99** — hit |
| DSpark best n-max vs off: 1.25× [0.9–1.8] | **1.01–1.02×** — missed high |
| n-max 9 is not the best | hit (0.45–0.8×) |
| prefill @8k: 2100 [1500–2800] | **2546** — hit |
| ubatch 2048 within 10% of 512 | **−13% at 512** — missed; 1024 within 3% — hit |
| copy-heavy edit: DSpark 1.1–1.5× | **1.0–1.08×** — missed |
| load < 20 s | hit (2–9 s) |
| GTT 17–20 GiB | spec off 16.8 (below range), DSpark 21.2 (above) |
| spec-off decode @29k: 70 [60–80] | **76.3** — hit |
| spec-off decode @99k: 38 [30–45] | **49.9** — missed low |

## Judgment

- **DSpark is a net loss on this machine.** It earns +1–2% at shallow depth, costs 4.3 GiB, and loses 28% at 29k and
  64% at 99k, because acceptance collapses with depth while the draft still attends over the full context.
  An agent seat lives at depth. It is wired as `lfm2.5-dspark` and stays opt-in.
  Likely cause (not tested): top-4 of 64 experts means verifying k tokens touches the union of their experts, so
  verification is not free the way it is for a dense model.
- **The model decodes fast and thinks long.** 99.8 t/s is the best in the roster, but a simple task burns 3–4k
  thinking tokens first, about 30–40 s per turn at this speed. Neither `reasoning_effort` nor `enable_thinking`
  can shorten it; the only lever is `reasoning-budget`, left at the roster's 4096 because cutting it without
  a quality run would be a guess. **Time-to-correct-answer is the open question** and decode t/s does not answer it.
- The vendor's own caveat applies: "not recommended for knowledge-heavy tasks on its own".

## Corrections to my own intermediate readings

- Round 1 ran config A first, in a cold process: its 1044 t/s prefill and 58 t/s first decode are shader-compile
  cost, not the model. Round 2 interleaves configs and repeats the baseline at the end (99/99/98).
- The bench's `d32k` label is misleading: `hay_8000.txt` is 39 KB, so that probe is ~7.3k tokens, not 32k.
  My round-1 "d32k" rows re-sent the whole file after a prefix-sharing d8k request and partly hit the prompt
  cache, so they are not depth measurements and are **not reported above**. The depth table uses
  `hay_32000.txt` and `hay_110000.txt` with a unique nonce per prompt.
- The ubatch table uses only the first request on each fresh server, because the later repetitions share a
  prefix and may partly hit the prompt cache.
