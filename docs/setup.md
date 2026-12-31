# Setup

*Config and live-box state checked 2026-12-13 on llama.cpp b13146, kernel 7.3.6-17-omarchy (Arch-based), Mesa 26.3.1; measured values carry their own build and date. Starting points, not the only way; re-verify after upgrades.*

```mermaid
flowchart LR
  A["1 Kernel params + reboot"] --> B["2 Vulkan stack"] --> C["3 llama.cpp b13007+"]
  C --> D["4 Preset + router unit"] --> E["5 Harness config"] --> F["6 Health checks"]
```

## Hardware and memory

The box is an AMD Ryzen AI Max+ 395 (Radeon 8060S iGPU, 32 threads) with 128 GB unified memory. Linux reports 121 GiB of RAM. CPU, iGPU and NPU share that pool.

The iGPU reads model weights from GTT, which on an APU is ordinary system RAM mapped for the GPU. Keep the BIOS dedicated-graphics carve-out small (here 4 GiB of VRAM) and raise the GTT limit with kernel parameters. Scale the page count to your machine: `pages = (visible_RAM_GiB - 8) * 262144`, where `visible_RAM_GiB` is the MemTotal that `free -g` reports (121 here, not the marketed 128). That gives 29,622,272, close to the 29,748,850 used here, and leaves about 8 GiB for the OS. Do not paste 29748850 on a machine with less memory.

```
ttm.pages_limit=29748850
amdgpu.lockup_timeout=2000,20000,2000,2000
```

- `ttm.pages_limit` counts 4 KiB pages. 29,748,850 pages is 121,851,289,600 B = 113.49 GiB, which is what the live GTT reports. `amdgpu.gttsize` is deprecated.
- `amdgpu.lockup_timeout` (optional, used here) takes GFX, compute, SDMA, video timeouts in ms. It raises the compute watchdog from 2 s to 20 s so long prompts do not trigger device-lost; evidence and caveats in [gotchas](gotchas.md#errordevicelost-mid-session). Cost: a genuinely hung GPU job takes up to 20 s to reset, so the display can freeze that long.

Check after boot, and again after kernel updates:

```bash
cat /proc/cmdline | tr ' ' '\n' | grep -E 'ttm|lockup'
cat /sys/class/drm/card1/device/mem_info_gtt_total   # card index may differ
```

Where the parameters go depends on your bootloader. Here it is `/etc/default/limine` plus `omarchy-refresh-limine`. GRUB: append to `GRUB_CMDLINE_LINUX_DEFAULT` in `/etc/default/grub`, then `grub-mkconfig -o /boot/grub/grub.cfg`. systemd-boot: edit the `options` line of the entry. Edit an existing `ttm.pages_limit` instead of adding a second one (the later duplicate wins, see [gotchas](gotchas.md)), and keep a copy of the file first; a value above your RAM can leave the machine unable to boot. Reboot afterwards. The BIOS carve-out is set in firmware (UMA or dedicated graphics memory).

## OS and GPU stack

The backend is Vulkan through Mesa RADV on the in-kernel `amdgpu` driver. Install `mesa` and `vulkan-radeon`; check with `vulkaninfo --summary` (package `vulkan-tools`).

ROCm is not used: it was slower on one model (numbers in the [README](../README.md)). ROCm's flash-attention path also deadlocked gpt-oss-20b at graph init on gfx1151. Later ROCm releases may support gfx1151 and may have changed this (unverified); re-test before copying the choice.

`rocm-smi` is not useful here. Read `/sys/class/drm/card1/device/gpu_busy_percent` and `mem_info_gtt_used`, and `sensors` for package power.

## llama.cpp

Install a Vulkan build. On Arch the AUR package `llama.cpp-vulkan-bin` provides `/usr/bin/llama-server`; this setup runs b13146 (the live build; measured values below name their own build). The official `llama-cpp` package with `ggml-vulkan` was not tested here.

Newer architectures need newer builds. Qwen4 needs b13007 or later (the `qwen4` pre-tokenizer); b12378 and b12752 fail with `unknown pre-tokenizer type: 'qwen4'`. After a system update, `llama-server --version` tells you what you have.

Weights are plain GGUF files. On qwen3.6-35b only (speed only), plain Q4_0 and Q4_K_M decoded faster than unsloth dynamic (`UD-`) quants; other models were not re-tested, see [benchmarks](benchmarks.md).

## Router

One systemd user unit runs `llama-server` in router mode. Models are sections of a preset file; the router starts one child process per loaded model and proxies OpenAI-compatible requests by the `model` field.

- Unit: [configs/llama-router.service](../configs/llama-router.service), installed to `~/.config/systemd/user/`. On a headless box run `loginctl enable-linger $USER` so the user unit survives logout.
- Preset: [configs/models.ini.example](../configs/models.ini.example), all 21 roster models, copied to `~/.config/llama-router/models.ini` with real paths. Delete the sections for models you have not downloaded.

```bash
systemctl --user daemon-reload
systemctl --user enable --now llama-router
```

Router flags:

| Flag | Why |
|---|---|
| `--models-autoload` | Load a model on the first request that names it. |
| `--models-max 1` | One model resident. A new request evicts the old one first. The preset can list more models than fit in memory. Switching costs a reload and a cold cache, so pick the model before a session. |
| `--host 127.0.0.1` | Loopback only. The router has no authentication: do not bind 0.0.0.0 without `--api-key` and a firewall, since anyone who can reach the port can load any model. |
| `--cache-ram 28672` | Host-RAM prompt cache, in MiB. The default is 8192. A session near 143k tokens produced `prompt state size 11978.125 MiB exceeds cache size limit 8192.000 MiB, skipping` and then re-processed the whole prompt every turn. Search the log for that line before blaming a model for slowing down. |
| `--cache-reuse 256` | Reuse unchanged chunks of a diverged prompt by shifting the KV cache (after compaction, edited tool output). 256 is the llama.cpp example value, not a measured optimum. |
| `--jinja` | Use each model's chat template; required for tool calls. |

Preset keys are llama-server long flag names without the leading dashes. The ones that matter:

| Key | Value here | Note |
|---|---|---|
| `flash-attn` | `1` | |
| `gpu-layers` | `999` | Everything on the iGPU. CPU/MoE offload flags add nothing on a unified-memory machine. |
| `parallel` | `1` | One slot, the full context for one conversation. |
| `batch-size`, `ubatch-size` | `2048` | |
| `ctx-checkpoints` | `8` | llama.cpp's default is 32, which filled `--cache-ram` on one hybrid model. Do not use `--swa-full` instead: it crashed on a 220 GiB allocation ([gotchas](gotchas.md)). |
| `load-mode` | `none` | `mmap` for Muse-Glimmer 1.5. If a load makes the system swap, try `mmap` ([gotchas](gotchas.md)). |
| `slot-save-path` | a directory | Enables saving slot state. |
| `metrics` | `true` | Prometheus counters, see [Health checks](#health-checks). |
| `reasoning`, `reasoning-budget` | `auto`, `4096` | See Reasoning under [Per-model settings](#per-model-settings). |

## Per-model settings

Take sampling values from the model card; they differ (temperature 0.1 to 1.0, top-k 20 to 100 across the models here). Everything else follows from memory and speed.

**Context.** `ctx-size = 262144` for models with it, 131072 for a few. A bigger window costs KV memory; see [Memory budget](#memory-budget).

**KV cache type.** Use `q8_0` for K and V to save memory; on other hardware default to f16. If you see device-lost errors, set f16.

- Speed: not a gain at short context. On qwen3.6-35b and a dense qwen3.8 it sped up decode at 64k depth (b12378, 2026-11-17; figures in [benchmarks](benchmarks.md#results)). Quality was not measured.
- Risk: an older note names `q8_0` KV plus MTP plus long context as an RADV device-lost trigger (llama.cpp issue 27076). Configs here run that combination; it was never tested on its own.

**Reasoning.** `reasoning-budget` caps thinking tokens and injects `reasoning-budget-message` when hit. End the message with an "or tool call" escape.

- Evidence: budgets of 1536 and 2048 with a message lacking one made models hit the ceiling repeatedly and answer wrongly.
- Some templates ignore reasoning effort; use `reasoning-budget` or `chat-template-kwargs` (for example `{"preserve_thinking": true}`) instead.

**Speculative decoding.** `spec-type` defaults to `none`. A model can ship an MTP head and nothing logs that it is unused. Check that `llamacpp:spec_decode_num_draft_tokens_total` rises before trusting any speed number.

| Type | Where the drafter lives | Wiring |
|---|---|---|
| `draft-mtp`, head in the model | Same GGUF (`blk.N.nextn.*` tensors) | `spec-type = draft-mtp`, `spec-draft-n-max` |
| `draft-mtp`, standalone head | Separate GGUF | Adds `spec-draft-model = /path/head.gguf` |
| `draft-dflash2` | Separate GGUF from a third-party conversion | `spec-type`, `spec-draft-model`; no `spec-draft-n-max` set here, so llama.cpp's default of 3 applies. Verify the file's checksum against upstream. |

- A standalone MTP file must contain the embedding table. An unsloth `mtp-shared` file without it failed on b11103 with `tensor 'token_embd.weight' not found`, server exit 1 and HTTP 500 from the router for every model. Test new drafters on a spare port with the router stopped.
- Best `spec-draft-n-max` differs per model; sweep it and judge by throughput, not acceptance rate. Values used here: 1 to 4 (see the example preset).
- Speed results per drafter, which vary by model and depth: [benchmarks](benchmarks.md#results), [gotchas](gotchas.md).

## Memory budget

Budget a model as weights + mmproj + drafter + KV cache + compute buffers, never the main GGUF alone. All of it lives in one pool of about 121 GiB that the OS, the desktop and `--cache-ram` also use. GTT is pinned RAM, so "fits in GTT" does not mean "fits". Use the load log (`KV buffer size`, compute buffer lines) for the KV and compute terms: they depend on layers, KV heads, context and cache type. Weights are on disk: add the sizes of every file the section names.

Worked example, `qwen4-35b` (Qwen4-35B-A3B MoE, UD-Q4_K_XL, MTP, vision):

| Part | Size (GB) |
|---|---|
| Weights, `Qwen4-35B-A3B-UD-Q4_K_XL` (2 parts, MTP built in) | 36.6 |
| mmproj, f16 | 0.9 |
| Files total | 37.5 |
| Measured, whole GPU, alone at 262144 ctx (GTT 31.6 + VRAM 4.2) | 35.8 |

The measured figure is below the file total, so do not read it as files plus overhead: this measurement does not show where the difference goes. Measured 2026-12-31 on llama.cpp b13732, after a few short requests; the sizes are decimal GB.

Only one model is resident, so the largest single footprint plus `--cache-ram` is the number to keep under the pool. Watch `/proc/pressure/memory` rather than `MemAvailable`. GTT "used" lingers after a model unloads (reclaimable page pool); `/v1/models` shows which model is loaded.

## Harnesses

Any OpenAI-compatible client works with base URL `http://127.0.0.1:8100/v1` and any non-empty API key. Model ids are the preset section names. Snippets to merge into your own config, covering every roster model (delete the entries you do not run), in [configs/harnesses/](../configs/harnesses/):

| Harness | Provider definition | Default model |
|---|---|---|
| pi | [pi.models.json](../configs/harnesses/pi.models.json) | [pi.settings.json](../configs/harnesses/pi.settings.json) |
| omp | [omp.models.yml](../configs/harnesses/omp.models.yml) | [omp.config.yml](../configs/harnesses/omp.config.yml) |
| opencode | [opencode.json](../configs/harnesses/opencode.json) | same file |

Match `contextWindow` or `limit.context` to the section's `ctx-size`, and list the same sampling values. Keep the model on one id per session: the KV cache is reused only by prefix, so a model swap or agent switch re-processes the whole prompt.

## Health checks

```bash
curl -s 127.0.0.1:8100/health                      # {"status":"ok"}
curl -s 127.0.0.1:8100/v1/models                   # per-model status: loaded or unloaded
curl -s "127.0.0.1:8100/metrics?model=qwen4-35b"    # counters of a loaded model
cat /sys/class/drm/card1/device/mem_info_gtt_used  # GTT bytes in use
systemctl --user status llama-router
```

`/v1/models` includes a `status.value` per id. A request naming an id loads it. For failures see [gotchas](gotchas.md).

## Other services

Each runs as its own user unit bound to loopback, outside the router, so none is evicted by `--models-max 1`. Status observed 2026-12-13 (FastFlowLM: 2026-12-31).

| Service | What | Status |
|---|---|---|
| sd-server (stable-diffusion.cpp, Vulkan; AUR `stable-diffusion.cpp-vulkan-bin`) | FLUX.2 klein 4B Q8_0 with a Qwen3-4B Q8_0 text encoder and the flux2 VAE; `--flash-attn on --steps 4 --cfg-scale 1.0`, port 7860 | ✅ Unit active. cfg 7 (the default) washes out the distilled klein model. |
| whisper-server (`whisper-cpp` with `ggml` and `ggml-vulkan`) | `ggml-large-v3-turbo-q5_0`, `-t 8`, port 8080, `--inference-path /v1/audio/transcriptions` | ✅ Active. Wants 16 kHz mono WAV; convert other formats first. On older Arch, `ggml-vulkan` alone crashed with `GGML_ASSERT(device)` until the separate `ggml-cpu` package was installed; today `ggml` provides it. |
| FastFlowLM (`flm`, XDNA NPU) | `flm serve gemma4-it:e2b --ctx-len 65536 --pmode turbo --prefill-chunk-len 32768 --embed 1`, port 52625 | ✅ Active, answers chat requests. Needs `xrt` 2.21.75; see [gotchas](gotchas.md). |

Anything configured to use the NPU, such as a small-model or embedding role in a harness, is dead whenever `flm` is down. The snippets in this repo do not depend on it.
