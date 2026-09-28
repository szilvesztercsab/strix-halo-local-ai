# Benchmark run state — resume point

Written 2026-09-27. Everything below is on disk; none of it depends on conversation context.

**Scratchpad:** `/tmp/scratch`

## In flight (detached — survives compaction)

| what | how | output |
|---|---|---|
| speed sweep | `nohup ./sweep_speed.sh`, PID 696062 | `speed_matrix.jsonl` (append-only), `sweep_speed.log` |
| extra quant downloads | background Bash task `bh8rh49x8` | `~/Models/gemma4-26b-a4b-q8/`, `~/Models/gemma4-31b-q5/` |

Sweep order: tiel-coder ✅ → qwen3.6 ✅ → **qwen3.8 (in progress, deep 167k probe)** → muse-glimmer.
Check progress: `tail sweep_speed.log`, `wc -l speed_matrix.jsonl` (11 rows as of writing, 16 expected).

⚠️ **muse-glimmer's 120000 row will ERROR** — 167k actual prompt tokens exceeds its `ctx-size = 131072`. Expected, not a bug. Re-run it at a valid depth (~100000 target → ~139k actual is still too high; use 80000 → ~111k).

## Done

- **Speed matrix rows complete:** tiel-coder and qwen3.6 at all four depths; qwen3.8 at 3 of 4.
  Actual prompt sizes are 1383 / 11108 / 44433 / 166658 tok (the 18-tok/rep estimate in `speedprobe.py` undershoots; real is ~13.9).
- **openjev** served standalone on `:8102`, systemd unit `openjev.service`, tracked in repo commit `d94bd61`. Unrelated to this benchmark.
- **gemma4 wired into `~/.config/llama-router/models.ini`** — 4 new sections appended: `gemma4-moe`, `gemma4-moe-mtp`, `gemma4-dense`, `gemma4-dense-mtp`. All 14 model/mmproj/draft paths verified to resolve.
  Backup of the pre-edit file: `models.ini.before` in the scratchpad.
  **The router has NOT been restarted yet**, so it does not know about these sections. Restart is required before any gemma4 row can run — and it evicts whatever is resident.
- **`matrix.py`** — the model × thinking-effort runner, built and verified. Lifts `score_report` + `GROUND` from `bench/agentic.py` **by AST**; never imports it (that module self-executes and shells out to `pi`). Usage: `python3 matrix.py <model> <level,level,...>`. Writes `matrix_results/<model>_<level>.json`.

## Weights on disk

```
~/Models/gemma4-26b-a4b/     QAT UD-Q4_K_XL 13.27 GiB + mmproj 1.11 + MTP 0.43
~/Models/gemma4-31b/         QAT UD-Q4_K_XL 16.10 GiB + mmproj 1.12 + MTP 0.48
~/Models/gemma4-26b-a4b-q8/  Q8_0 ~25 GiB (downloading) + MTP + mmproj
~/Models/gemma4-31b-q5/      Q5_K_M ~20 GiB (queued)
```

⚠️ `hf download` with **multiple `--include` patterns silently drops the first pattern**. Bit us twice (openjev, then both gemma4 bundles). Download one file per invocation.

## Phase 2 (scripted, ready to launch: `nohup ./phase2.sh`)

`phase2.sh` chains the three remaining steps so nothing needs a live conversation:
1. muse-glimmer deep re-run at target **78000** (= 108,325 actual, inside its 131,072 ctx).
   Filler calibration: `reps = target//18`, `actual = reps*25` = target x 1.389. Confirmed
   against all four observed depths (predicted 1375/11100/44425/166650 vs actual
   1383/11108/44433/166658 -- the +8 is the "Reply with a single word: ACK" suffix).
2. `systemctl --user restart llama-router.service`, wait for `/v1/models`, print the roster.
3. `sweep_gemma4.sh` -> `speed_matrix_gemma4.jsonl`.

`sweep_gemma4.sh` skips any section whose weights are absent, checks the HTTP code on the
load probe, and restarts the router if a bad draft model takes the child server down
(BENCHMARKING lesson 12). MTP rows run only 2 depths -- speculation changes generation,
not prefill. `speedprobe2.py` is `speedprobe.py` plus `draft_n` / `draft_n_accepted`, so
the MTP rows yield an acceptance rate, not just a tok/s.

## models.ini -- now 10 sections

Added since the last checkpoint: **`gemma4-moe-q8`** (Q8_0, the quant-economics row and
the degeneration re-test) and **`gemma4-dense-q5`** (Q5_K_M; dense gets one rung, not two,
because dense quant cost is linear). Both dense sections **and** `gemma4-dense-q5` are now
pinned to `ubatch-size = 512`; the MoE sections stay at 2048.
Pre-edit backups in this directory: `models.ini.before`, `models.ini.pre-ubatch`.
All model/mmproj/draft paths verified to resolve except `gemma4-dense-q5`'s weights, still
downloading.

## Next steps, in order

1. ~~Wait for sweep~~ / ~~muse deep re-run~~ / ~~q8+q5 sections~~ / ~~ubatch 512~~ / ~~restart + gemma4 rows~~ -- all now handled by `phase2.sh`.
2. Run `matrix.py` for the thinking-effort axis. Levels available in pi: `off, minimal, low, medium, high, xhigh, max`. Note this goes through the real pi harness and SSHes to six hosts, so it is minutes per cell -- serialise it after phase 2, it cannot share the router.
7. **The degeneration test** — the highest-value cell. Run `gemma4-moe` AND `gemma4-moe-q8` at `high`. Prior art: `gemma4-26b-q5` was retired 2026-09-25 after one phrase repeated **621×** filling all 16,384 reasoning tokens; DRY sampling was applied but **21 reproduction attempts failed**, so the fix is unproven. Matches upstream #28827. If Q8_0 also loops → not a quant problem. If only Q4 loops → it was.

## Verified facts worth not re-deriving

- MTP is supported by the installed binary: `libllama.so.0` contains `gemma4-assistant`; build b11103 postdates PRs #22673, #23398, #28183.
- `--spec-type` defaults to `none`, so `--spec-draft-model` alone is a silent no-op (BENCHMARKING lesson 12).
- Gemma 4 thinking is **off by default** in its own template (`enable_thinking | default(false)`).
- Vulkan UMA issue #29221 crashes the gemma4 MoE with `-np 4`; keep `parallel = 1`.
- Two repo claims are scorer artifacts, already confirmed: tiel's `H4_gtt_budget` "failure" is a unit-suffix string mismatch (`122 GiB|OVERFLOWS` vs expected `122|overflows`) → tiel is really 30/32, tied with qwen3.6; and "qwen3.6 emitted empty output on H6" is a misreading — H6's `answer` field is empty for every model by construction.

## Constraints

- Router `:8100` is `--models-max 1`, evict-before-load. Any model swap destroys the resident KV cache.
- User's personal pi-web session lives on this router. It was idle when the sweep started.
- Quant floor: Q4. No uncensored/abliterated models in an exec-capable seat.
- `--parallel 1` everywhere on llama.
