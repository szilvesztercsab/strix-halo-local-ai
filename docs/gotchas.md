# Gotchas

*Observed on one machine up to 2026-12-13. Entries are dated where it matters; re-test before relying on one.*

One Strix Halo box (Ryzen AI Max+ 395, 128 GB), llama.cpp with Vulkan. Each entry is symptom, cause, fix. For setup see [setup.md](setup.md); for the numbers behind speed claims see [benchmarks.md](benchmarks.md).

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

Live-box checks were verified 2026-12-13 against llama.cpp b13146; an entry without a build was measured earlier and not re-run.

## 💾 Memory and loading

### Model fails with `unknown pre-tokenizer type: 'qwen4'`
Symptom: load aborts with that message on Qwen4 GGUFs.
Cause: the build is older than Qwen4 support. Support (PR #33626) merged 2026-12-03 and first shipped in upstream tag b12969.
Fix: use b12969 or newer. Failed on b12378 and b12752; first tested working on b13007 and b13146. The same message pattern applies to any new architecture: update llama.cpp before suspecting the file.

### A large download cannot offload to the GPU
Symptom: a 91 GB model loads with a 26.8 GiB tensor stuck in host memory; `-ot ...=Vulkan0` aborts with a core dump.
Cause: one tensor (`per_layer_token_embd.weight`, type IQ4_NL) has no Vulkan kernel, so it stays in a CPU buffer whatever the quant or total size (measured 2026-09-25).
Fix: run `bench/ggufcheck.py <url>` first; it range-fetches only the header and lists tensor types. Judge the file, not the architecture: check each GGUF, then read the child's load log for host-side buffers.

### `load-mode = none` versus `mmap`
Symptom: a model that fits still swaps and decode drops.
Cause: llama-server's default `--load-mode auto` uses mmap. `none` disables it and reads weights into anonymous memory, which the kernel can only swap out, never drop. This matters mainly when some tensors stay host-side (the case above). With `qwen4-35b` resident on 2026-12-13 swap is 0, but the process holds about 12.9 GB of anonymous memory (RssAnon), so check where memory sits before assuming `none` is free.
Fix: if `free -h` shows swap growing after load, set `load-mode = mmap` in that section; otherwise keep `none`. On this box `muse-glimmer-1.5-30b` uses `mmap`, the other sections `none`.

Evidence (2026-09-23, 26.8 GiB host-side tensor, 262k context, image server resident): `mmap` cut swap from 36.1 to 0.0 GiB and decode went 17.4 to 23.5 t/s. The shipped fix two days later was `none` at ctx 65536 (swap 0, 26.5 t/s), and the clean-box speed had already been 26.3 t/s, so the slowdown came from the memory split. Which of load mode and context size mattered more was not isolated.

### Duplicate `ttm.pages_limit` on the kernel command line
Symptom: GPU memory total differs from the value you set.
Cause: later duplicates win. The live command line carries `ttm.pages_limit=27648000` and a later `ttm.pages_limit=29748850`; the live total is 121,851,289,600 B (113.49 GiB), which matches the later value (verified 2026-12-13).
Fix: read `/sys/class/drm/card1/device/mem_info_gtt_total` after boot instead of trusting the config, and remove stale duplicates.

### "Fits" is not weights alone
Symptom: load fails or the box swaps although the GGUF is smaller than memory.
Cause: on this unified-memory machine GTT is pinned system RAM shared with the CPU side. Budget weights + KV cache at your context + drafter + mmproj, and count other resident GPU services. Worked example with measured numbers: [Memory budget](setup.md#memory-budget).
Fix: keep `--models-max 1` so the router evicts before it loads, and check `mem_info_gtt_used` before loading a second service. `GET /v1/models` lists every declared section; `status.value` says which one is `loaded`.

## 🔥 GPU stability

### `ErrorDeviceLost` mid-session
Symptom: long dense-model session ends with `Stream ended without finish_reason`; the server log shows `ggml_vulkan: device lost on Vulkan0`; `dmesg` shows `amdgpu: ring comp_1.1.1 timeout` (the compute queue stalled) then a GPU reset.
Cause: the amdgpu compute-queue watchdog (`lockup_timeout`, default 2000 ms) kills a single dispatch that runs longer. It is not a context-length threshold; deeper prefill just makes each dispatch longer. Reproduced with plain `curl`, so it is below any client.
Fix: add `amdgpu.lockup_timeout=2000,20000,2000,2000` to the kernel command line (order: GFX, compute, SDMA, video; this lifts only compute to 20 s) and reboot; re-check `/proc/cmdline` after kernel updates, which can reset it.
Evidence: on kernel 7.2.5 a dense Q4 run logged 63 ring timeouts and 2 resets (2026-09-27); a dense Q5 model that died at about 92,160 tokens reached 124,928 with none after the raise (2026-09-28). Not universal: one Strix Halo reporter in llama.cpp issue #27076 says the raised timeout did not help them (2026-08-17); others on different AMD GPUs say it did.

### `--ubatch-size` and the watchdog
Symptom: crashes at depth that a smaller micro-batch avoided.
Cause: each submit is one `ubatch` (the number of prompt tokens sent to the GPU per dispatch) of work, so ubatch sets how long a single dispatch runs. Before the timeout was raised (b11103), `ubatch 512` fixed MoE prefill (166,660 tokens clean) but not dense (lost near 92,160).
Fix: every active section here uses `ubatch-size = 2048`. It is probably the riskiest setting on the box and has only been run with the raised timeout. Drop to 512 first if you see device-lost.
Evidence: +4.5 to 7% prefill over 1024 (one pass, 2026-11-17, near the noise floor). At 401 t/s one 2048 submit is about 5.1 s (arithmetic, not measured): under 20 s, over the 2 s default. Never swept at 262k. Upstream PR #24872 (reduce submission batches) did not remove the crash on b11103.

### `q8_0` KV cache with speculative decoding
Symptom: reports of device-lost with `q8_0` KV, an MTP drafter and long context.
Cause: not established. llama.cpp issue #27076 (open on 2026-12-13) has one reporter running Qwen3.8 27B on an RDNA2 card, b10430, with `--cache-type-k/v q8_0` and `--spec-type draft-mtp`; the thread's later diagnoses point at the compute watchdog, not the KV type. An older note here measured a MoE decode drop with `q8_0` (57 to 37 t/s, 2026-08), while 2026-11-17 measurements on b12xxx show `q8_0` at 64k depth faster (qwen3.6-35b 44.6 to 50.3 t/s, qwen3.8 10.45 to 11.43); those were not reconciled and the gain was measured without speculation.
Fix: unknown to be needed; if you hit device-lost, rule out the watchdog first, then try f16 KV.
Evidence: the live router runs `q8_0` KV together with MTP or DFlash2 drafters on `qwen3.6-35b`, `qwen3.6-35b-q3`, `tiel-coder-35b`, `gemma4-31b`, `gemma4-12b`, `qwen4-35b` and `qwen3.8-27b`, with the raised timeout; nothing recorded here shows a device-lost from it, but that is absence of evidence.

## 🧩 llama.cpp and templates

### Every turn re-prefills the whole conversation once the parked state passes the cache limit
Symptom: turns take minutes at long context; log line `prompt state size ... exceeds cache size limit 8192.000 MiB, skipping`.
Cause: `--cache-ram` defaults to 8192 MiB and the parked prompt state at long context is larger. Observed once: a live ~143k-token session (state 11,978 MiB) had re-prefilled 128,910 tokens in 3,009 s (42.8 t/s) and was still going. The token count where 8 GiB is crossed depends on the model's KV size.
Fix: `--cache-ram 28672` in the router unit and `ctx-checkpoints = 8` per model. Check this log line before blaming the model for "slow at depth".

### `--cache-reuse` does nothing for vision models
Symptom: `W srv load_model: cache_reuse is not supported by multimodal, it will be disabled`.
Cause: llama.cpp disables cache reuse when an `mmproj` is loaded. Seen live 2026-12-13 on b13146 for `qwen4-35b`; upstream issue #31700 and PR #31621 (reuse unless the prompt contains media) are both open. On MTP models it is probably a no-op anyway (unmeasured).
Fix: nothing; the router passes `--cache-reuse 256` to every child and it takes effect only for text-only sections. Do not count on it for models with an `mmproj`.

### HTTP 500, empty output or no effect from a harness that sets reasoning effort
Symptom: every request fails fast with HTTP 500 or scores 0%; or output is identical at every `reasoning_effort`.
Cause: the chat template raises on a value it does not accept (2026-10-01: `qwen3.8` rejects `minimal` and `max`; the since-removed `mistral-small4` accepted only `none` and `high`), or ignores the top-level field (`lfm2.5-24b`, `north-mini-code-1.0-30b`, `minicpm-v-4.7-35b`, `flint`; builds not recorded).
Fix: send only accepted values, or omit the field (omitting was never rejected); probe each new model before pinning a level. Where the field is ignored, use `chat_template_kwargs` if the template offers one (`north-mini-code-1.0-30b`: `reasoning:false`), or `reasoning = off`, or bound thinking with `reasoning-budget`.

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
Cause: not isolated; a slow path in sampling is the suspect, not confirmed. `gpt-oss-20b` measured 56.6 t/s at top-k 0 and 72.5 at 40 (2026-11-11 roster run; per-request A/B 59 to 73).
Fix: set `top-k` to 40 or the model's published value; 0 cost about 25% decode on the models tested.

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
Likely cause (not isolated): expert scatter on verification cancels the gain. A plain draft model (`qwen3.6-35b` drafting for a since-retired MoE) gave 3.9 against 17 to 20 t/s (0.2x, 2026-09-25); n-gram speculation was about 10% slower.
Fix: on MoE targets try MTP or DFlash2 heads first; they gained on `qwen3.6-35b` as target ([quant-choice](../bench/2026-11-20-quant-choice/RESULTS.md)), a plain draft model did not.

### The gain fades with context depth
Symptom: a DSpark head (a speculative-decoding head type, only on `lfm2.5-24b` here) on `lfm2.5-24b` gave +1 to 2% shallow and lost 28% at 29k and 64% at 99k tokens against baseline.
Cause: acceptance collapsed with depth while the draft attended the full context (2026-11-11, DSpark only).
Fix: depth behaviour is per drafter; one MTP model gained more at 16k than shallow. Measure at your working depth.

### Longer drafts are not always better
Symptom: raising `spec-draft-n-max` lowers speed.
Cause: not isolated. `flint` (one pass per setting, means differ 2 to 8%): 85.9 / 84.2 / 79.2 t/s at n-max 3 / 5 / 7, 2026-11-17. The opposite held on `gemma4-31b` (standalone draft model): n-max 4 beat 2 by about 25% at 16k (2.52x vs 1.98x, 2026-09-30), while acceptance fell. Fused heads (`qwen3.8`) peaked at 2.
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

### A thinking level does nothing, or "off" means maximum thinking
Symptom: omp sends no `reasoning_effort` at all for `qwen` ids; a harness set to `off` omits the field, so the template default applies (`high` on qwen4-35b, `xhigh` on muse-glimmer-1.5-30b).
Cause: omp auto-detects `qwen` ids as `enable_thinking` templates; neither pi nor omp turns "off" into a value unless mapped.
Fix (2026-12-31, b13732, pi 1.5.2, omp 19.1.0, opencode 2.7.0): pi `thinkingLevelMap`, omp `compat` (`supportsReasoningEffort`, `thinkingFormat: openai`, `reasoningEffortMap`; omp sends `off` as `minimal`), opencode `variants`. The router takes `none` as off, except muse, whose lowest is `low`. qwen4-35b accepts `low`, `high`, `xhigh`; muse also `medium`; qwen3.6-35b, gemma4-12b and lfm3-vl-2b are only on or off.

### omp ignores a config edit or a thinking level
Symptom: edits to `models.json` do nothing; `model:high` in `enabledModels` still sends the old level (12 template rejections, 0 successes).
Cause: omp reads `models.yml`, and honours the `:level` suffix only in `modelRoles`.
Fix: edit the YAML; set levels in `modelRoles`. See `configs/harnesses/`.

### The NPU server is down and small-model roles fail
Symptom: `flm.service` crash-loops with `Failed to open library '.../libxrt_driver_xdna.so.2': undefined symbol _ZN8xrt_core7elf_int18get_partition_sizeERKN3xrt3elfE`, then `Error: No NPU device available`; nothing listens on :52625. Any title, embedding or small-model role pointed there fails.
Cause: version skew between `xrt` 2.25.0 and `xrt-plugin-amdxdna` 2.21.75.
Evidence: 2026-12-13 with `fastflowlm 1.0.14`, `xrt 2.25.0`, `xrt-plugin-amdxdna 2.21.75`. On 2026-12-05 one update moved `xrt` (2.21.75 to 2.25.0), `fastflowlm` (1.0.9 to 1.0.14) and the kernel (7.2.15 to 7.3.6); the plugin stayed on 2.21.75. Downgrading `xrt` alone to 2.21.75 fixed it: on 2026-12-31, with `xrt 2.21.75-14`, `xrt-plugin-amdxdna 2.21.75-3` and `fastflowlm 1.0.14`, `flm` answered a chat request.
Fix: downgrade `xrt` to the plugin's version. No `IgnorePkg` entry holds it, so a system update brings the newer `xrt` back. While the NPU is down, repoint or remove those roles, accepting that a router-backed small role evicts the resident model (see [Switching models mid-session is cold](#switching-models-mid-session-is-cold)).

### Oversized tool output looks like a model failure
Symptom: an agent loops or confabulates after one tool call.
Cause: the harness returned a 31 MB, 1.5M-line result into context.
Fix: bound tool output in the harness before blaming the model.

### A model reports edits it did not make
Symptom: the transcript narrates a change; the files are untouched (coding score equalled the unmodified fixture's 42.9%).
Cause: nothing in the loop checks the result.
Fix: verify on the filesystem. Do not put a model that fabricated tool results (`gpt-oss-20b` invented a hardware table in 1 of 5 runs) behind an `exec`-capable seat.

## Measurement traps

### The first run after a change is slow
Symptom: 220 s on one run, or 1044 t/s prefill and 58 t/s decode on a cold first request.
Cause: model reload after a context change, or Vulkan shader compilation.
Fix: warm up and discard the first run; interleave configs and repeat the baseline.

### One run proves nothing
Symptom: qwen3.6-35b discovery took 33 tool calls at `thinking=high` and 5 to 9 at medium or low; one high-thinking run once punted entirely, then re-ran fine.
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

More traps (unequal configs, blind efficiency metrics, tests too easy): [benchmarks](benchmarks.md#measurement-traps).
