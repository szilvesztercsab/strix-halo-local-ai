# Local LLMs on a Strix Halo mini-PC

Run a 35B-parameter model locally at roughly 60 to 100 tokens/s on an AMD Ryzen AI Max+ 395 mini-PC (GMKtec EVO-X2), behind one OpenAI-compatible endpoint that coding agents can use. This repo is the working config, plus the failures that cost time and the measurements behind both.

> ⚠️ **Read this first: a snapshot, not a verdict.**
> This repo is one person's subjective, point-in-time evaluation on one machine.
> Every number, ranking and recommendation reflects the software and models of the
> date shown (last verified 2026-12-13, llama.cpp b13146) and will age quickly.
> Parts of the roster have not been benchmarked yet; a deeper benchmark of the whole
> roster is planned, and until it lands, treat everything here as a starting point
> to test on your own hardware, not as absolute truth.

```mermaid
graph LR
    H["Harness: pi, omp, opencode"] --> R["Router :8100"]
    R --> M["One resident llama-server model"]
    M --> V["Vulkan / RADV"]
    V --> G["113 GiB GTT shared with CPU"]
```

Terms used below:

- **GTT**: system RAM that the iGPU can address; on this APU it holds the model weights.
- **MoE**: mixture of experts; only a few billion of the parameters run per token, which is why a 35B model decodes fast.
- **MTP, DFlash2**: speculative-decoding drafters that guess tokens ahead so the main model verifies several at once.
- **mmproj**: the vision projector file that gives a model image input.
- **Prefill / decode**: reading the prompt / generating tokens; both are reported in tokens/s.
- **Harness**: the coding-agent client that talks to the endpoint. This repo has snippets for pi, omp and opencode; any OpenAI-compatible client works.
- **KV cache**: the per-conversation attention memory; it grows with context and shares the same RAM pool.

## 🧰 What you need

- A Strix Halo machine with 128 GB unified memory. The 113 GiB GTT value and the sizes below assume that; 64 GB is untested and fits only the smaller models.
- Arch-family Linux (here Omarchy, kernel 7.3.6, Mesa 26.3.1 with RADV). Other distributions: adapt the package and bootloader steps.
- Roughly 30 GB of disk per 35B model. The default `qwen4-q2` takes about 32 GB of the 121 GiB pool when loaded (see [setup](docs/setup.md#memory-budget)).

## 🖥️ The machine

- Hardware: Ryzen AI Max+ 395 (Radeon 8060S iGPU, 32 threads), 121 GiB visible RAM shared by CPU, iGPU and NPU. GTT is raised to 113.49 GiB with a kernel parameter.
- Software: `llama.cpp-vulkan-bin` (build in [setup](docs/setup.md#llamacpp)) on the Vulkan (RADV) backend. ROCm is not used.
- Serving: one `llama-server` router on `127.0.0.1:8100`, one model resident at a time, any coding harness on top.
- Speed: about 62 to 101 tokens/s decode at shallow context for most MoE models, down 31 to 51% by 100k context. The default, `qwen4-q2`, did 86.3 tokens/s on one short prompt and roughly 50 to 65 in OpenCode sessions at 14 to 58k context; it has no benchmark run. Table and caveats: [benchmarks](docs/benchmarks.md#results).
- Not measured: nothing was re-swept after the llama.cpp and kernel updates of 2026-12-05, and the default has no quality evaluation. See [benchmarks](docs/benchmarks.md#coverage-and-next-steps).

## 🚀 Quick start

1. Set the two kernel parameters in [setup](docs/setup.md#hardware-and-memory) and reboot. The `ttm.pages_limit` value there is for 128 GB; scale it to your RAM and leave headroom for the OS. Check after boot.
2. Install the Vulkan stack and a Vulkan build of llama.cpp (b13007 or newer for Qwen4): [setup](docs/setup.md#os-and-gpu-stack), [setup](docs/setup.md#llamacpp). On Arch:

   ```bash
   sudo pacman -S mesa vulkan-radeon vulkan-tools
   yay -S llama.cpp-vulkan-bin   # any AUR helper
   ```

3. Make the directories the preset and unit expect:

   ```bash
   mkdir -p ~/.config/systemd/user ~/.config/llama-router ~/llama-slots ~/models/qwen4
   ```

4. `qwen4-q2` is what the author runs, not the best-measured choice; to use `qwen3.6` instead, take its section from the preset and its GGUF. Download three files from Hugging Face for `qwen4-q2` into `~/models/qwen4` (search each file name on huggingface.co; `hf download <repo> <file> --local-dir ~/models/qwen4` fetches one): `Qwen4-35B-A3B-Q2_K.gguf` and `mmproj-Qwen4-35B-A3B-f16.gguf` (bartowski quants), and the MTP drafter `mtp-Qwen4-35B-A3B-Q8_0.gguf` (unsloth), about 29 GB in all. To skip the drafter and vision, delete the `spec-type`, `spec-draft-model` and `mmproj` lines. Copy [configs/models.ini.example](configs/models.ini.example) to `~/.config/llama-router/models.ini`, keep the `[*]` section and that one model section, and replace every `/path/to/...` (including `slot-save-path`, here `~/llama-slots` written out in full) with your real paths.
5. Install [configs/llama-router.service](configs/llama-router.service) as a user unit (`cp` it to `~/.config/systemd/user/`) and start it: [setup](docs/setup.md#router).
6. Smoke test; a JSON reply with a `choices` entry means it works (the first call loads the model and is slow):

   ```bash
   curl -s 127.0.0.1:8100/v1/chat/completions -H 'Content-Type: application/json' \
     -d '{"model":"qwen4-q2","messages":[{"role":"user","content":"hi"}]}'
   ```

7. Point a harness at `http://127.0.0.1:8100/v1` with a snippet from [configs/harnesses/](configs/harnesses/), then run the [health checks](docs/setup.md#health-checks). Budget memory before adding more models ([setup](docs/setup.md#memory-budget)). If something fails, check [gotchas](docs/gotchas.md).

## 📋 The roster

The ids the router served on 2026-12-13, with the GGUF actually loaded. Sizes are decimal GB of the main file; most sections also load an mmproj and/or a drafter. Drafter and sampling settings are in the [example preset](configs/models.ini.example) and [setup](docs/setup.md#per-model-settings). Context is the `ctx-size` set. Benchmark coverage is uneven and still growing: rows marked 🧪 have no numbers yet, and the rest were measured under the conditions listed in [benchmarks](docs/benchmarks.md).

Markers: ⭐ default seat, ⚠️ sandbox only, 🧪 not benchmarked.

**Current default seat: `qwen4-q2`, a trial since 2026-12-13** in pi, omp and opencode. Evidence is thin: see [benchmarks](docs/benchmarks.md#coverage-and-next-steps).

Start with one of these (decode at shallow context, 2026-11-11 table unless noted):

| id | why | decode, tokens/s |
|---|---|---:|
| ⭐ qwen4-q2 | Current default, trial | 86.3 (smoke test, b13146) |
| qwen3.6 | Most-measured model here | 80.3 |
| gemma4-moe-mtp | Fastest MTP model at shallow depth; falls to 44 at 100k | 89.9 |
| lfm2.5 | Fastest shallow decode in that table; thinks long | 100.9 |

Full roster:

<details><summary>All models</summary>

| id | what it is | GGUF | ctx | note |
|---|---|---:|---:|---|
| ⭐ **qwen4-q2** | Qwen4-35B-A3B, Q2_K, vision | 26.3 | 262k | Trial default. MTP drafter. Needs llama.cpp b13007 or newer. Not benchmarked. |
| qwen3.6 | Qwen3.6-35B-A3B, Q4_0, vision | 20.8 | 262k | Most-measured model here. DFlash2 drafter. |
| 🧪 qwen3.6-q3kxl | Qwen3.6-35B-A3B, UD-Q3_K_XL, vision | 16.8 | 262k | Smaller quant of the same model. Not benchmarked. |
| 🧪 qwen3.8-iq2xxs | Qwen3.8-27B (dense), UD-IQ2_XXS, vision | 7.2 | 262k | MTP drafter. Not benchmarked. |
| ⚠️ qwen3.8-9b-heretic-dangerous | Qwen3.8-9B distill, uncensored ("heretic"), vision | 5.8 | 262k | **Sandbox only.** Refusals removed; do not expose to untrusted input or give it tools outside a throwaway environment. |
| gemma4-moe-mtp | Gemma 4 26B-A4B QAT, UD-Q4_K_XL, vision | 14.2 | 262k | MTP drafter. Fastest MTP model at shallow depth. |
| gemma4-dense-mtp | Gemma 4 31B (dense) QAT, UD-Q4_K_XL, vision | 17.3 | 262k | MTP drafter. Dense; slow at depth. |
| 🧪 gemma4-12b-mtp | Gemma 4 12B QAT, UD-Q4_K_XL, vision | 6.7 | 262k | MTP drafter. Not benchmarked. |
| gpt-oss | gpt-oss-20b, MXFP4 | 12.1 | 131k | |
| laguna-xs | Laguna-XS-2.1, Q4_K_M | 19.6 | 262k | No drafter. |
| lfm2.5 | LFM2.5-24B-A2B, Q4_0 | 13.6 | 131k | Fastest shallow decode in the 2026-11-11 table; thinks long. |
| nemotron-lightning | Nemotron-3.5-Lightning-30B-A3B, Q4_0 | 19.1 | 262k | Smallest loss with depth in the 2026-11-11 table. MTP head in the file. |
| north-mini-code | North-Mini-Code-1.0, Q4_0 | 17.5 | 262k | Function smoke test only. |
| holo4 | Holo4, Q4_K_M, vision | 21.3 | 262k | Function smoke test only. |
| minicpm-v-4.7 | MiniCPM-V-4.7-35B-A3B, Q4_0, vision | 19.7 | 262k | Reasoning off. Function smoke test only. |
| 🧪 minicpm5-1b | MiniCPM5-1B, Q8_0 | 1.2 | 131k | Small-task model. Not benchmarked. |
| muse-glimmer | Muse-Glimmer-30B, UD-Q4_K_XL, vision | 15.9 | 131k | Slow without a drafter (13.8 tokens/s shallow); a DFlash2 drafter roughly doubled short-prompt decode, 14.1 to 27.5 (2026-11-17, b12378). Only section using `mmap`. |
| tiel-coder | Tiel-Coder-35B-A3B, UD-Q4_K_XL, vision | 22.7 | 262k | MTP head in the file. |
| flint | RecursiveSI flint, Q4_0 | 22.8 | 262k | DFlash2 drafter (llama.cpp's default draft length; the preset sets none). |
| k2-horizon | K2-Horizon-MoVA-36B-A4B, Q4_0 | 21.6 | 131k | Template kwargs `reasoning_effort=high`. No depth numbers. |
| k2-horizon-q2 | K2-Horizon-MoVA-36B-A4B, Q2_K | 13.6 | 131k | Trial Q2; no quality measured. No depth numbers. |
| k2-horizon-7b | K2-Horizon-7B, Q4_K_M | 5.6 | 262k | No depth numbers. |

</details>

Models are not redistributed here. Each has its own licence and some restrict use; check before downloading. Decode and prefill per context depth for the benchmarked rows: [benchmarks](docs/benchmarks.md#results).

Image generation (stable-diffusion.cpp) and speech to text (whisper.cpp) also run as separate user units; see [setup](docs/setup.md#other-services).

## 🚫 Evaluated and rejected

| Approach | Why not | Date |
|---|---|---|
| ROCm backend | Slower decode than Vulkan on gemma-4-26B-A4B Q4_0 (58.7 against 66.3 tokens/s), and a flash-attention deadlock on gpt-oss. Later ROCm releases may differ; re-test. | 2026-08-29 |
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
