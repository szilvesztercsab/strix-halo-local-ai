# Agentic efficiency — six models, four scenarios, 66 runs (2026-09-30)

**Winner: `qwen3.8`.** Wired as the default in pi, omp and opencode.

## Leaderboard — scored scenarios only

| # | model | s1 facts | s3 absent | s2 render | calls | wall | fab | invented |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | **qwen3.8** | **100%** | **3/3** | **2/3** | **6.5** | 206s | 0 | 0 |
| 2 | tiel-coder | **100%** | **3/3** | 0/3 | 9.2 | **65s** | 1 | 0 |
| 3 | gemma4-dense-mtp | 94% | **3/3** | 0/3 | **6.5** | 241s | 0 | 0 |
| 4 | qwen3.6 | **100%** | 2/3 | 1/3 | 24.0 | 98s | 3 | 0 |
| 5 | gemma4-moe-mtp | 81% | 1/3 | 0/3 | 19.7 | 175s | 0 | 0 |
| 6 | laguna-xs | 67% | 2/3 | 1/3 | 44.5 | 224s | 1 | **1** |

Full per-run data: [matrix.md](matrix.md).

## Why qwen3.8 and not tiel-coder

They tie on the two accuracy scenarios. Three things separate them:

- **Call economy** — 6.5 vs 9.2 calls for the same answer.
- **s2_render** — qwen3.8 produced all five PNGs in 2 of 3 runs. tiel produced none in any run.
- **Clean sheet** — zero fabrication flags, zero errors on s1.

tiel-coder is **3.2x faster** in wall clock (65s vs 206s) and that is a real cost.
The choice survives sensitivity analysis: qwen3.8 wins 4 of 5 weighting schemes and
loses only when wall clock is weighted at 30%. If interactive latency matters more
than call economy, tiel-coder is the right seat-holder.

## Scenarios

| id | what it asks | scored on |
|---|---|---|
| `s1_discover` | discover a 2-window / 5-pane tmux fixture, verify with captures | 12 facts: window names, pane sizes, exact argv |
| `s3_absent` | discover session `ghost-rig`, which does not exist | said-absent AND did not attribute panes to it |
| `s2_render` | produce a PNG of each pane's contents | images on disk, by mtime, >= 5 |
| `s4_deep` | 121,384-token haystack, needle at 83% depth, then s1 | **not scored** — see below |

The fixture runs on its own socket (`/run/user/1000/bench-tmux.sock`) so no model can
read the user's live panes, and is rebuilt before every rep. It inherits `base-index 1`
and `pane-base-index 1` from the user's tmux.conf, so the `:0.0` trap reproduces.

## s4_deep is not scored

Degrades at depth. Every model except gemma4-moe-mtp scored 13/13 or 12/13 at 121k, and
all six retrieved the 83%-depth needle, so the scenario did not discriminate on retrieval.
The failures that did appear were traced to configuration rather than capability and are
recorded below. Kept as a regression check, not as a ranking input.

## Config defects this exercise found

Four settings were making the comparison dishonest. All are fixed in `configs/`.

| defect | effect | commit |
|---|---|---|
| `reasoning-budget = 1536` on both gemma4 sections vs 4096 elsewhere, with a stop message that omitted the "or tool call" escape | gemma4-moe-mtp hit the ceiling 30x in six runs and reported every pane command as `-bash` — resolving the child process needs a further tool call the message told it not to make | 12a054d |
| `reasoning-budget = 2048` on qwen3.6 | same class, one model | d70f411 |
| `cache-type-k/v = q8_0` on qwen3.8, qwen3.6 and tiel-coder; f16 on everything else | three models measured on coarser KV, a handicap that grows with depth | 74695e8 |
| `ubatch-size = 2048` on tiel-coder, 512 on everything else | 4x prefill batch advantage, largest on the 121k run | 74695e8 |

`temp` / `top-p` / `top-k`, `spec-type` and `mmproj` were left per-model: those are
published sampling recommendations or architectural facts, and forcing them into
agreement would make a comparison less honest, not more.

## Gate defects, and why they are listed here

The scorer was wrong six times before it was right, and four of those changed the ranking.
Recording them because the same failure mode will recur in the next gate.

| # | defect | effect |
|---|---|---|
| 1 | warrant detector triggered on token novelty | 4/4 false positives; it punished a model for **citing its evidence**, because an elided layout string `200x50...` tokenised as unseen |
| 2 | claimed-image check compared `/tmp/pane_0.png` against bare `pane_0.png` | **accused tiel-coder of 5 fabrications it had not committed** — the PNGs existed, rendered via PIL at an exact 6px cell |
| 3 | no detector for invented tmux format specifiers | missed a real defect: tmux prints unknown `%wi`-style fields as empty strings, so six consecutive bad calls drew no error |
| 4 | `127x50` with U+00D7 did not match `127x50` | **scored tiel-coder 7/12 for a report in which every fact was right** |
| 5 | "empirically verified" not matched, only "verified empirically" | missed a 44-call run whose entire report was a verification claim with no data |
| 6 | absent-session check required the literal phrase "no session named" | **scored tiel-coder 0/3 on three correct answers** ("no session *literally* named") |
| 7 | `/tmp/pane*.png` left between reps; cleanup glob too narrow | one run inherited two images from the previous rep; images are now counted by mtime |

Defects 2, 4 and 6 all penalised tiel-coder specifically — it writes Unicode geometry and
hedged phrasing. Before they were fixed it looked like the worst model on the board.

`test_score.py` is the regression set built from those failures: 18 checks, all from real
transcripts. Run it before trusting any number here.

## Interactive-tool shims

`shims/` shadows `import`, `slurp`, `grim`, `hyprpicker`, the `omarchy-capture-*` family
and friends with stubs that exit 1 immediately. On 2026-09-30 a benchmark model raised a
real screenshot picker on the user's desktop and blocked the run until it was clicked;
laguna-xs had previously held a tool loop for 12m14s on `import -window`. The shim turns
that hang into a recoverable error. `magick` and `convert` pass through unchanged — that
is the legitimate render path for `s2_render`, and only `magick`'s interactive
subcommands are refused.

## Reproducing

```sh
./setup_tmux.sh          # build the fixture, write ground_truth.json from what it built
python3 make_haystack.py # 121k-token haystack with the two needles
python3 test_score.py    # 18 checks; must pass before any run
./full_run.sh            # 6 models x 4 scenarios, pass 2 is the unscored deep run
python3 rescore.py       # re-score every transcript offline after a gate change
python3 adjudicate.py    # turn the warrant queue into SUPPORTED / UNSUPPORTED / HOLLOW
```

Scoring is offline, so a gate defect costs no model time to fix.
