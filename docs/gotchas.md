# Gotchas

*Observed on one machine up to 2026-12-13. Entries are dated where it matters; re-test before relying on one.*

Failure modes hit on one Strix Halo box (Ryzen AI Max+ 395, 128 GB) running llama.cpp with Vulkan, each as symptom, cause and fix. For setup see [setup.md](setup.md); for the numbers behind speed claims see [benchmarks.md](benchmarks.md).

Find your symptom:

```mermaid
flowchart TD
    A["Something is wrong"] --> B{"What do you see?"}
    B -->|"won't load / OOM"| C["Memory and loading"]
    B -->|"crash or device lost"| D["GPU stability"]
    B -->|"HTTP 500, empty or garbage output"| E["llama.cpp and templates"]
    B -->|"slow or no speedup"| F["Speculative decoding"]
    B -->|"slow every turn, cache lost"| G["Harness behaviour"]
    B -->|"numbers look odd"| H["Measurement traps"]
```

Most likely first stops:

- [unknown pre-tokenizer](#model-fails-with-unknown-pre-tokenizer-type-qwen4)
- [device lost](#errordevicelost-mid-session)
- [no speedup from speculation](#no-speedup-and-nothing-in-the-log)
- [load-mode](#load-mode--none-versus-mmap)

Live-box checks were verified 2026-12-13 against llama.cpp b13146; an entry without a build was measured earlier and not re-run.

## 💾 Memory and loading

### Model fails with `unknown pre-tokenizer type: 'qwen4'`
Symptom: load aborts with that message on Qwen4 GGUFs.
Cause: the build is older than Qwen4 support. The `qwen4` model support (PR #33626) merged 2026-12-03 and is contained in b13007.
Fix: use b13007 or newer. Failed on b12378 and b12752; loads on b13146. The same message pattern applies to any new architecture: update llama.cpp before suspecting the file.

### A large download cannot offload to the GPU
Symptom: a 91 GB model loads with a 26.8 GiB tensor stuck in host memory; `-ot ...=Vulkan0` aborts with a core dump.
Cause: one tensor (`per_layer_token_embd.weight`, type IQ4_NL) has no Vulkan kernel, so it stays in a CPU buffer whatever the quant or total size (measured 2026-09-25).
Fix: run `bench/ggufcheck.py <url>` first; it range-fetches only the header and lists tensor types. Judge the file, not the architecture: check each GGUF, then read the child's load log for host-side buffers.

### `load-mode = none` versus `mmap`
Symptom: a model that fits still swaps and decode drops.
Cause: llama-server's default `--load-mode auto` uses mmap. `none` disables it and reads weights into anonymous memory, which the kernel can only swap out, never drop. This matters mainly when some tensors stay host-side (the case above). With `qwen4-q2` resident on 2026-12-13 swap is 0, but the process holds about 12.9 GB of anonymous memory (RssAnon), so check where memory sits before assuming `none` is free.
Fix: if `free -h` shows swap growing after load, set `load-mode = mmap` in that section; otherwise keep `none`. On this box `muse-glimmer` uses `mmap`, the other sections `none`.

Evidence (2026-09-23, 26.8 GiB host-side tensor, 262k context, image server resident): `mmap` cut swap from 36.1 to 0.0 GiB and decode went 17.4 to 23.5 t/s. The shipped fix two days later was `none` at ctx 65536 (swap 0, 26.5 t/s), and the clean-box speed had already been 26.3 t/s, so the slowdown came from the memory split. Which of load mode and context size mattered more was not isolated.

### Duplicate `ttm.pages_limit` on the kernel command line
Symptom: GPU memory total differs from the value you set.
Cause: later duplicates win. The live command line carries `ttm.pages_limit=27648000` and a later `ttm.pages_limit=29748850`; the live total is 121,851,289,600 B (113.49 GiB), which matches the later value (verified 2026-12-13).
Fix: read `/sys/class/drm/card1/device/mem_info_gtt_total` after boot instead of trusting the config, and remove stale duplicates.

### "Fits" is not weights alone
Symptom: load fails or the box swaps although the GGUF is smaller than memory.
Cause: on this unified-memory machine GTT is pinned system RAM shared with the CPU side. Budget weights + KV cache at your context + drafter + mmproj, and count other resident GPU services. Worked example with measured numbers: [Memory budget](setup.md#memory-budget).
Fix: keep `--models-max 1` so the router evicts before it loads, and check `mem_info_gtt_used` before loading a second service. `GET /v1/models` lists declared sections, not what is resident.

### `--swa-full` blows up memory
Symptom: with sliding-window attention (SWA) models, 55 GiB KV instead of 5.2 GiB, then a 220 GiB allocation crash.
Cause: `--swa-full` is an old workaround that context checkpoints replace.
Fix: omit it; set `ctx-checkpoints = 8`.

## 🔥 GPU stability

### `ErrorDeviceLost` mid-session
Symptom: long dense-model session ends with `Stream ended without finish_reason`; the server log shows `ggml_vulkan: device lost on Vulkan0`; `dmesg` shows `amdgpu: ring comp_1.1.1 timeout` (the compute queue stalled) then a GPU reset.
Cause: the amdgpu compute-queue watchdog (`lockup_timeout`, default 2000 ms) kills a single dispatch that runs longer. It is not a context-length threshold; deeper prefill just makes each dispatch longer. Reproduced with plain `curl`, so it is below any client.
Fix: add `amdgpu.lockup_timeout=2000,20000,2000,2000` to the kernel command line (order: GFX, compute, SDMA, video; this lifts only compute to 20 s) and reboot. Result on kernel 7.2.5: a dense Q4 run logged 63 ring timeouts and 2 resets (2026-09-27); a dense Q5 model that died at about 92,160 tokens reached 124,928 with none after the raise (2026-09-28). A kernel update can reset the command line; re-check `/proc/cmdline`. Not universal: one Strix Halo reporter in llama.cpp issue #27076 says the raised timeout did not help them (2026-08-17); others on different AMD GPUs say it did.

### `--ubatch-size` and the watchdog
Symptom: crashes at depth that a smaller micro-batch avoided.
Cause: each submit is one `ubatch` (the number of prompt tokens sent to the GPU per dispatch) of work, so ubatch sets how long a single dispatch runs. Before the timeout was raised (b11103), `ubatch 512` fixed MoE prefill (166,660 tokens clean) but not dense (lost near 92,160).
Fix: every active section here uses `ubatch-size = 2048` (+4.5 to 7% prefill over 1024, measured 2026-11-17). It is the riskiest setting on the box and is survivable only because of the raised timeout. At 401 tok/s one 2048 submit is about 5.1 s (arithmetic, not measured), under 20 s but over the 2 s default. Never swept at 262k; drop to 512 first if you see device-lost. Upstream PR #24872 (reduce submission batches) did not remove the crash on b11103.

### `q8_0` KV cache with speculative decoding
Symptom: reports of device-lost with `q8_0` KV, an MTP drafter and long context.
Cause: not established. llama.cpp issue #27076 (open on 2026-12-13) has one reporter running Qwen3.8 27B on an RDNA2 card, b10430, with `--cache-type-k/v q8_0` and `--spec-type draft-mtp`; the thread's later diagnoses point at the compute watchdog, not the KV type. An older note here measured a MoE decode drop with `q8_0` (57 to 37 t/s, 2026-08), while 2026-11-17 measurements on b12xxx show `q8_0` at 64k depth faster (qwen3.6 44.6 to 50.3 t/s, qwen3.8 10.45 to 11.43); those were not reconciled and the gain was measured without speculation.
Fix: unknown to be needed. The live router runs `q8_0` KV together with MTP or DFlash2 drafters on `qwen3.6`, `qwen3.6-q3kxl`, `tiel-coder`, `gemma4-dense-mtp`, `gemma4-12b-mtp`, `qwen4-q2` and `qwen3.8-iq2xxs`, with the raised timeout; nothing recorded here shows a device-lost from it, but that is absence of evidence. If you hit device-lost, rule out the watchdog first, then try f16 KV.

### whisper.cpp aborts on the Vulkan build
Symptom: `GGML_ASSERT(device)` at startup.
Cause: `ggml-vulkan` installed without the `ggml-cpu` backend.
Fix: install both. Once fixed, transcription ran about 12 times faster than CPU-only.

## 🧩 llama.cpp and templates

### Every turn re-prefills the whole conversation past ~90k tokens
Symptom: turns take minutes at long context; log line `prompt state size ... exceeds cache size limit 8192.000 MiB, skipping`.
Cause: `--cache-ram` defaults to 8192 MiB and the parked prompt state at long context is larger. One request of 128,910 tokens took 3,009 s at 42.8 t/s.
Fix: `--cache-ram 28672` in the router unit and `ctx-checkpoints = 8` per model. Check this log line before blaming the model for "slow at depth".

### `--cache-reuse` does nothing for vision models
Symptom: `W srv load_model: cache_reuse is not supported by multimodal, it will be disabled`.
Cause: llama.cpp disables cache reuse when an `mmproj` is loaded. Seen live 2026-12-13 on b13146 for `qwen4-q2`; upstream issue #31700 and PR #31621 (reuse unless the prompt contains media) are both open. On MTP models it is probably a no-op anyway (unmeasured).
Fix: nothing; the router passes `--cache-reuse 256` to every child and it takes effect only for text-only sections. Do not count on it for models with an `mmproj`.

### HTTP 500 or empty output from a harness that sets reasoning effort
Symptom: every request fails fast with HTTP 500, or scores 0%.
Cause: the chat template raises on a `reasoning_effort` value it does not accept. Measured 2026-10-01: `qwen3.8` rejects `minimal` and `max`; `mistral-small4` (since removed) accepted only `none` and `high` and went from 0% to 28/28 once pinned to `high`.
Fix: send only accepted values, or omit the field (omitting was never rejected). Probe each new model before pinning a level.

### Effort setting has no effect
Symptom: output is identical at every `reasoning_effort`.
Cause: the template ignores the top-level field (observed on `lfm2.5`, `north-mini-code`, `minicpm-v-4.7`, `flint`; builds not recorded).
Fix: use `chat_template_kwargs` where the template offers one (`north-mini-code`: `reasoning:false`), or `reasoning = off`, or bound thinking with `reasoning-budget`.

### Thinking-only reply, no answer
Symptom: empty answer or a stop before the tool call; `truncated=0`.
Cause: thinking consumed the budget. A stop message saying "give the final answer now" blocked a needed tool call (30 budget hits in 6 runs on one model).
Fix: `reasoning-budget = 4096` with the message "Reasoning budget reached. Stop analysing and give your best answer or tool call now." as in `configs/models.ini.example`. The budget caps thinking only, not total output.

### Model output looks like garbage
Symptom: shell syntax errors and word salad from a fine-tune, worse as generation lengthens, in Q8 as well as Q4.
Likely cause (not isolated): the vendor sampling tail. `gemma-4-12B` agentic fine-tune at temp 1.0 / top-k 64 passed `bash -n` 0 of 3; at temp 0.3 / top-k 20, 3 of 3.
Fix: sweep temperature and top-k before declaring a checkpoint broken. The sweep fixed the bash syntax (n=3) but not the repeated tool calls (39 identical calls at temp 0.3 on Q4); the checkpoint was still rejected. A sweep tells you whether the preset is part of the problem, not that the model is good.

### `top-k = 0` is slow
Symptom: decode loses about 25%.
Cause: top-k 0 disables the fast sampling path; cause not isolated. `gpt-oss` measured 56.6 t/s at top-k 0 and 72.5 at 40 (2026-11-11 roster run; per-request A/B 59 to 73).
Fix: set `top-k` to 40 or the model's published value, never 0.

### A setting is silently ignored
Symptom: no change and no warning after a config edit.
Cause: several keys no-op quietly: a draft model without `spec-type`, omp reading `models.yml` rather than `models.json`, a thinking suffix in omp `enabledModels`.
Fix: confirm on the running process: `tr '\0' ' ' < /proc/<child-pid>/cmdline`, or the child's startup log.

## ⚡ Speculative decoding

### No speedup and nothing in the log
Symptom: a drafter or MTP head is configured and speed is unchanged.
Cause: `--spec-type` defaults to `none`; a drafter without it is a silent no-op.
Fix: set `spec-type` (`draft-mtp`, `draft-dflash2`). With `metrics = true`, confirm `spec_decode_num_drafts_total` is above 0. One MTP model went from 11.98 to 18.56 t/s (1.55x) at `spec-draft-n-max 2`.

### Router returns 500 for every model after adding a drafter
Symptom: the whole router errors; the child exits 1 with `check_tensor_dims: tensor 'token_embd.weight' not found`.
Cause: a drafter that fails to load is fatal, and a shared MTP head lacking its embedding table does exactly that.
Fix: test the drafter on a spare port first and use a standalone head. `bench/ggufcheck.py` shows tensor names without a full download.

### Draft-model speculation slows a MoE model
Symptom: slower than baseline.
Likely cause (not isolated): expert scatter on verification cancels the gain. A plain draft model on `qwen3.6` gave 3.9 against 17 to 20 t/s (0.2x, 2026-09).
Fix: on `qwen3.6` a plain draft model lost 5x while MTP and DFlash2 heads did not; prefer those on MoE.

### The gain fades with context depth
Symptom: a DSpark head (a speculative-decoding head type, only on `lfm2.5` here) on `lfm2.5` gave +1 to 2% shallow and lost 28% at 29k and 64% at 99k tokens against baseline.
Cause: acceptance collapsed with depth while the draft attended the full context (2026-11-11, DSpark only).
Fix: depth behaviour is per drafter; one MTP model gained more at 16k than shallow. Measure at your working depth.

### Longer drafts are not always better
Symptom: raising `spec-draft-n-max` lowers speed.
Cause: not isolated. `flint` (one pass per setting, means differ 2 to 8%): 85.9 / 84.2 / 79.2 t/s at n-max 3 / 5 / 7, 2026-11-17. The opposite held on `gemma4-dense-mtp` (standalone draft model): n-max 4 beat 2 by about 25% at 16k (2.52x vs 1.98x, 2026-09-30), while acceptance fell. Fused heads (`qwen3.8`) peaked at 2.
Fix: sweep per model; the roster here uses 1 to 4.

## 🛠️ Harness behaviour

### The whole prompt cache is lost every turn
Symptom: `cache_read` is 0; each turn re-prefills (62,426 and 108,698 tokens seen).
Cause: something changes the prompt prefix. In opencode, plan mode moves a `<system-reminder>` between messages (45 to 50% of the cache lost per turn, against 1 token in build mode), and a skill directory scanned from two roots through a symlink flips the resolved path.
Fix: use build mode for long local sessions; remove duplicate skill roots; if unsure, byte-diff two request bodies through a logging proxy.

### Switching models mid-session is cold
Symptom: a stall of minutes after changing model, restarting the server, or compaction. One live 150k session (date and model not recorded): 17.6 s warm against 68.9 min cold.
Cause: with `--models-max 1 --parallel 1` any second model evicts the resident one and its KV. This includes a harness role (small model, vision, plan, task) that names a different router model.
Fix: point every harness role at the one resident model and vary the thinking level; keep a small or vision role on a separate process (not the router) if you need one.

### omp ignores a config edit or a thinking level
Symptom: edits to `models.json` do nothing; `model:high` in `enabledModels` still sends the old level (12 template rejections, 0 successes).
Cause: omp reads `models.yml`, and honours the `:level` suffix only in `modelRoles`.
Fix: edit the YAML; set levels in `modelRoles`. See `configs/harnesses/`.

### The NPU server is down and small-model roles fail
Symptom: `flm.service` crash-loops with `Failed to open library '.../libxrt_driver_xdna.so.2': undefined symbol _ZN8xrt_core7elf_int18get_partition_sizeERKN3xrt3elfE`, then `Error: No NPU device available`; nothing listens on :52625. Any title, embedding or small-model role pointed there fails.
Cause: unconfirmed. Observed 2026-12-13 with `fastflowlm 1.0.14`, `xrt 2.25.0` and `xrt-plugin-amdxdna 2.21.75`. On 2026-12-05 one update moved `xrt` (2.21.75 to 2.25.0), `fastflowlm` (1.0.9 to 1.0.14) and the kernel (7.2.15 to 7.3.6); the plugin stayed on 2.21.75. A version skew between `xrt` and the plugin fits an undefined symbol, but the kernel change and the FastFlowLM change are not ruled out, and no fix was tried.
Fix: none verified. Until the NPU works, repoint or remove those roles, accepting that a router-backed small role evicts the resident model (see [Switching models mid-session is cold](#switching-models-mid-session-is-cold)).

### Oversized tool output looks like a model failure
Symptom: an agent loops or confabulates after one tool call.
Cause: the harness returned a 31 MB, 1.5M-line result into context.
Fix: bound tool output in the harness before blaming the model.

### A model reports edits it did not make
Symptom: the transcript narrates a change; the files are untouched (coding score equalled the unmodified fixture's 42.9%).
Cause: nothing in the loop checks the result.
Fix: verify on the filesystem. Do not put a model that fabricated tool results (`gpt-oss` invented a hardware table in 1 of 5 runs) behind an `exec`-capable seat.

## Measurement traps

### The first run after a change is slow
Symptom: 220 s on one run, or 1044 t/s prefill and 58 t/s decode on a cold first request.
Cause: model reload after a context change, or Vulkan shader compilation.
Fix: warm up and discard the first run; interleave configs and repeat the baseline.

### One run proves nothing
Symptom: qwen3.6 discovery took 33 tool calls at `thinking=high` and 5 to 9 at medium or low; one high-thinking run once punted entirely, then re-ran fine.
Cause: N=1, and part of the spread is the thinking level.
Fix: run at least three. Differences under about 5% are noise on this box.

### Synthetic filler overstates speculation
Symptom: a draft head looks 1.8 to 3x faster.
Cause: repeated-sentence filler is the best case for drafting. On real prose MoE fell 1.83x to 1.44x and dense 3.06x to 1.67x.
Fix: benchmark on real text.

### "Depth" that is not depth
Symptom: a `d32k` label is really about 7.2k tokens.
Cause: the 32k fixture was a ~7.3k-token file, and repeated requests sharing a prefix also partly hit the prompt cache.
Fix: unique nonce per request, real files for 32k and 110k, and check `prompt_tokens` in the response.

### Scorers grade shape, not meaning
Symptom: correct answers fail or fabricated ones pass. Anecdote, not checkable (private fleet, scorer deleted): re-scoring moved 26% of 42 cells; one model went from 24/28 to 28/28.
Cause: first-match rows, digits matched anywhere, Unicode lookalikes (U+2011, U+202F, U+00D7).
Fix: dry-run the scorer against a known-correct and a known-fabricated answer in the real format.

### Unequal configs and blind efficiency metrics
Symptom: a ranking that does not hold on equal settings.
Cause: models compared at different `reasoning-budget` (1536 versus 4096), KV type, or ubatch. Separately, `usage.reasoning` read 0 over 125 turns while the transcript held about 53,000 thinking tokens.
Fix: equalise budget, KV and ubatch and keep per-model sampling; count thinking from the transcript.
