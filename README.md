# Local LLMs on a Strix Halo mini-PC

Run a 35B-parameter MoE model locally at roughly 60 to 100 tokens/s on short prompts (less at long context) on an AMD Ryzen AI Max+ 395 mini-PC (GMKtec EVO-X2), behind one OpenAI-compatible endpoint that coding agents can use. This repo is the working config, plus the failures that cost time and the measurements behind both.

> ⚠️ **Read this first: a snapshot, not a verdict.**
> This repo is one person's subjective, point-in-time evaluation on one machine.
> Config and live-box facts were checked on 2026-12-13 (llama.cpp b13146), and the
> default model and roster on 2026-12-31 (b13732). Every speed number carries its own
> date and build, and all of it will age quickly. All 24 models in the preset of
> 2026-12-30 have [speed numbers at depth](bench/2026-12-30-roster-depth/RESULTS.md);
> quality is measured for only a few. Treat everything here as a starting point to test
> on your own hardware, not as absolute truth.

```mermaid
graph LR
    H["Harness: pi, omp, opencode"] --> R["Router :8100"]
    R --> M["One resident llama-server model"]
    M --> V["Vulkan / RADV"]
    V --> G["113 GiB GTT shared with CPU"]
```

## 🧰 What you need

- A Strix Halo machine with 128 GB unified memory. The GTT value and the sizes below assume that; 64 GB is untested and fits only the smaller models.
- Arch-family Linux (here Omarchy, kernel 7.3.6, Mesa 26.3.1 with RADV). Other distributions: adapt the package and bootloader steps.
- Roughly 17 to 37 GB of disk per 35B-class model at the quants used here. The default `qwen4-35b` shows about 36 GB of GPU memory (GTT + VRAM) when loaded, plus host RAM for `--cache-ram` (see [setup](docs/setup.md#memory-budget)).

## 🖥️ The machine

- Hardware: Ryzen AI Max+ 395 (Radeon 8060S iGPU, 32 threads), 121 GiB visible RAM shared by CPU, iGPU and NPU. GTT (the slice of system RAM the iGPU can address) is raised to 113.49 GiB with a kernel parameter.
- Software: `llama.cpp-vulkan-bin` (build in [setup](docs/setup.md#llamacpp)) on the Vulkan (RADV) backend. ROCm is not used.
- Serving: one `llama-server` router (a front process that loads the model named in each request) on `127.0.0.1:8100`, one model resident at a time, any coding harness on top.
- Speed: see [benchmarks](docs/benchmarks.md#results).

## 🚀 Quick start

1. Set the two kernel parameters in [setup](docs/setup.md#hardware-and-memory) and reboot. The `ttm.pages_limit` value there is for 128 GB; scale it to your RAM and leave headroom for the OS. Check after boot.
2. Install the Vulkan stack and a Vulkan build of llama.cpp (b13007 or newer for Qwen4, the first build tested; see [gotchas](docs/gotchas.md)): [setup](docs/setup.md#os-and-gpu-stack), [setup](docs/setup.md#llamacpp). On Arch:

   ```bash
   sudo pacman -S mesa vulkan-radeon vulkan-tools
   yay -S llama.cpp-vulkan-bin   # any AUR helper
   ```

3. Make the directories the preset and unit expect:

   ```bash
   mkdir -p ~/.config/systemd/user ~/.config/llama-router ~/llama-slots ~/models/qwen4-35b
   ```

4. Download and configure the default model.

   `qwen4-35b` is what the author runs, a trial and not the best-measured choice; for `qwen3.6-35b`, take its preset section and GGUF instead. Files for `qwen4-35b`, about 38 GB in all (needs the `hf` CLI: `pipx install huggingface_hub`, or `sudo pacman -S python-huggingface-hub` on Arch; search Hugging Face for each filename's repo, then `hf download <owner>/<repo> <file> --local-dir <dir>`):

   - `Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` and `Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` (unsloth, the MTP drafter is built in) into `~/models/qwen4-35b`
   - `mmproj-Qwen4-35B-A3B-f16.gguf` (bartowski, vision) into `~/models/qwen4-35b`

   To skip the drafter and vision, delete the `spec-type`, `spec-draft-n-max` and `mmproj` lines. Copy [configs/models.ini.example](configs/models.ini.example) to `~/.config/llama-router/models.ini`, keep the `[*]` section and the `[qwen4-35b]` section (delete the other model sections, or keep those you have downloaded), and replace every `/path/to/...` (including `slot-save-path`, here `~/llama-slots` written out in full) with your real paths.
5. Install and start the user unit (check its `ExecStart` matches `which llama-server`; details in [setup](docs/setup.md#router)):

   ```bash
   cp configs/llama-router.service ~/.config/systemd/user/
   systemctl --user daemon-reload && systemctl --user enable --now llama-router
   journalctl --user -u llama-router -f   # watch it start
   ```

6. Smoke test; a JSON reply with a `choices` entry means it works (the first call loads the model and is slow):

   ```bash
   curl -s 127.0.0.1:8100/v1/chat/completions -H 'Content-Type: application/json' \
     -d '{"model":"qwen4-35b","messages":[{"role":"user","content":"hi"}]}'
   ```

7. Point a harness at `http://127.0.0.1:8100/v1` with a snippet from [configs/harnesses/](configs/harnesses/), then run the [health checks](docs/setup.md#health-checks). Budget memory before adding more models ([setup](docs/setup.md#memory-budget)). If something fails, check [gotchas](docs/gotchas.md).

## 📋 The roster

**Default: `qwen4-35b`**, a trial since 2026-12-13 in pi, omp and opencode, on the UD-Q4_K_XL quant since 2026-12-31 ([why and how fast](bench/2026-12-31-qwen4-q4/RESULTS.md)). Evidence on quality is thin: see [benchmarks](docs/benchmarks.md#coverage-and-next-steps).

Since 2026-12-31 the author serves six models. The rest are off the preset (most deleted locally, about 300 GB); their settings and numbers stay in this repo. Decode in tokens/s, [sweep](bench/2026-12-30-roster-depth/RESULTS.md) on b13732 (`qwen4-35b` from its [re-run](bench/2026-12-31-qwen4-q4/RESULTS.md), `lfm3-vl-2b` from the [tiny-seat bench](bench/2026-12-31-tiny/RESULTS.md), `muse-glimmer-1.5-30b` from its [drafter tuning](bench/2026-12-31-muse-speed/RESULTS.md)):

| id | why kept | short prompt | 100k context |
|---|---|---:|---:|
| qwen4-35b | Default, trial | 65.4 | 57.3 |
| qwen3.6-35b | Fastest 35B at depth | 98.6 | 78.9 |
| muse-glimmer-1.5-30b | Highest published score | 26.5 | 21.6 |
| qwen4-35b-heretic | ⚠️ Uncensored, sandbox only | 69.8 | 61.6 |
| gemma4-12b | Small, takes audio | 63.2 | 37.2 |
| lfm3-vl-2b | Tiny: tools, vision, thinking | 156.7 | 81.1 |

Context is not maxed out: `qwen4-35b`, `qwen4-35b-heretic` and `muse-glimmer-1.5-30b` support 1M tokens (per their GGUF metadata) but run with `ctx-size = 262144` here. The other three run at their native window (262k; `lfm3-vl-2b` 128k). Quality and speed beyond the configured size are untested.

Full roster:

<details><summary>All models, including the ones no longer on the author's machine</summary>

📌 marks a kept model. Sizes are decimal GB of the main file; most sections also load an mmproj and/or a drafter. Drafter and sampling settings are in the [example preset](configs/models.ini.example) and [setup](docs/setup.md#per-model-settings). Context is the `ctx-size` set. The sandbox-only `qwen4-35b-heretic` is not listed here.

| id | what it is | GGUF (GB) | ctx | note |
|---|---|---:|---:|---|
| 📌 **qwen4-35b** | Qwen4-35B-A3B, UD-Q4_K_XL, vision | 36.6 | 262k | Default, trial. MTP drafter. Needs llama.cpp b13007 or newer. |
| 📌 qwen3.6-35b | Qwen3.6-35B-A3B, Q4_0, vision | 20.8 | 262k | DFlash2 drafter (an alternative draft model type). |
| qwen3.6-35b-q3 | Qwen3.6-35B-A3B, UD-Q3_K_XL, vision | 16.8 | 262k | Smaller quant of the same model. |
| qwen3.8-27b | Qwen3.8-27B (dense), UD-IQ2_XXS, vision | 7.2 | 262k | MTP drafter. |
| gemma4-26b | Gemma 4 26B-A4B QAT, UD-Q4_K_XL, vision | 14.2 | 262k | MTP drafter. |
| gemma4-31b | Gemma 4 31B (dense) QAT, UD-Q4_K_XL, vision | 17.3 | 262k | MTP drafter. Dense; slow at depth. |
| 📌 gemma4-12b | Gemma 4 12B QAT, UD-Q4_K_XL, vision | 6.7 | 262k | MTP drafter. |
| gpt-oss-20b | gpt-oss-20b, UD-Q4_K_XL | 11.9 | 131k | Swapped from MXFP4 on 2026-12-15 (unsloth Dynamic). |
| laguna-xs-2.1-33b | Laguna-XS-2.1, Q4_K_M | 19.6 | 262k | No drafter. |
| lfm2.5-24b | LFM2.5-24B-A2B, Q4_0 | 13.6 | 131k | Thinks long. |
| nemotron-3.5-lightning-30b | Nemotron-3.5-Lightning-30B-A3B, Q4_0 | 19.1 | 262k | MTP head in the file. |
| north-mini-code-1.0-30b | North-Mini-Code-1.0, Q4_0 | 17.5 | 262k | No quality test. |
| holo4-35b | Holo4, Q4_K_M, vision | 21.3 | 262k | No quality test. |
| minicpm-v-4.7-35b | MiniCPM-V-4.7-35B-A3B, Q4_0, vision | 19.7 | 262k | Reasoning off. No quality test. |
| 📌 lfm3-vl-2b | LFM3-VL-2B, QAD-Q4_0, vision | 1.1 | 128k | Small-task model since 2026-12-31 ([bench](bench/2026-12-31-tiny/RESULTS.md)). Card's sampling; card advises against coding and long multi-turn use. LFM Open License. |
| minicpm5-1b | MiniCPM5-1B, Q8_0 | 1.2 | 131k | Replaced by lfm3-vl-2b on 2026-12-31. |
| 📌 muse-glimmer-1.5-30b | Muse-Glimmer-1.5-30B, UD-Q4_K_XL, vision | 15.7 | 262k | DFlash2 drafter (Q4_K_M, [tuned](bench/2026-12-31-muse-speed/RESULTS.md)). Replaced Muse-Glimmer-30B on 2026-12-30; no quality test. Only section using `mmap`. |
| inkling-2-mini | Inkling-2-Mini (looped MoE), UD-Q4_K_XL, vision | 17.6 | 262k | Enabled 2026-12-30, DSpark drafter. No quality test. |
| tiel-coder-35b | Tiel-Coder-35B-A3B, UD-Q4_K_XL, vision | 22.7 | 262k | MTP head in the file. |
| flint-1.1-40b | RecursiveSI Flint 1.1, Q4_K_M | 22.6 | 262k | DFlash2 drafter reused from flint v1 (incoai, Q8_0); no n-max set; acceptance on v1.1 unmeasured. |
| k2-horizon-36b | K2-Horizon-MoVA-36B-A4B, Q4_0 | 21.6 | 131k | Template kwargs `reasoning_effort=high`. |
| k2-horizon-36b-q2 | K2-Horizon-MoVA-36B-A4B, Q2_K | 13.6 | 131k | Trial Q2; no quality measured. |
| k2-horizon-7b | K2-Horizon-7B, Q4_K_M | 5.6 | 262k | |

</details>

Models are not redistributed here. Each has its own licence and some restrict use; check before downloading.

Image generation (stable-diffusion.cpp) and speech to text (whisper.cpp) also run as separate user units; see [setup](docs/setup.md#other-services).

## 🚫 Tried and not adopted

| Approach | Why not | Date |
|---|---|---|
| ROCm backend | Slower decode than Vulkan on gemma-4-26B-A4B Q4_0 (58.7 against 66.3 tokens/s), and a flash-attention deadlock on gpt-oss-20b. Later ROCm releases may differ; re-test. | 2026-08-29 |
| A model with a host-side tensor (qwen3.8-flash-next) | A 26.8 GiB tensor had no Vulkan kernel and stayed in CPU memory; decode stayed at 26.3 tokens/s even on a clean box. Check files with [`bench/ggufcheck.py`](bench/ggufcheck.py) before downloading. | 2026-09-23 |
| `amd_iommu=off`, `iommu=pt` | Not adopted: `iommu=off` gave under 2% decode in older notes, `iommu=pt` no gain. | undated |
| `--swa-full` | Tried a 220 GiB allocation and crashed; context checkpoints replace it. | undated |
| CPU/MoE offload flags | Add nothing on unified memory; `gpu-layers = 999`. | undated |

## 🧭 Where to go next

- [docs/setup.md](docs/setup.md): kernel, GPU stack, llama.cpp, router, per-model settings, harnesses, health checks.
- [docs/gotchas.md](docs/gotchas.md): failure modes as symptom, cause, fix. Use when stuck.
- [docs/benchmarks.md](docs/benchmarks.md): method, results, measurement traps, and coverage and next steps.
- [docs/operator-lessons.md](docs/operator-lessons.md): lessons from running local models as coding agents.
- [bench/](bench/README.md): the experiment write-ups and a GGUF pre-flight script.
- [configs/](configs/): router unit, example preset, harness snippets.

## 📄 Licence

MIT. See [LICENSE](LICENSE). It covers this repository only, not the models or tools named in it.
