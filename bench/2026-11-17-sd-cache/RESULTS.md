# sd.cpp step-cache evaluation, 2026-11-17

Scope: one change to the stable-diffusion.cpp stack (`--cache-mode`), speed plus eyeballed quality. Quality was **not scored**; no metric beyond PSNR against the uncached render, which only measures difference, not worse.
Build `stable-diffusion.cpp-vulkan-bin master_1043_3be2378`, Vulkan RADV. `sd-server` stopped for the runs ([`scripts/run.sh`](scripts/run.sh), `sd-cli`, same weights and flags as the service), restarted after. Raw: [`raw/`](raw/).

## Instrument readings

FLUX.1-dev Q8, 768x768, 20 steps, `--guidance 3.5 --cfg-scale 1`, euler, flash attention, seed 42. `generate_image` time from the sd-cli log (includes text encode and VAE decode; weights already loaded).

| config | seconds | PSNR vs uncached |
|---|---:|---:|
| none (run 1) | 64.4 | n/a |
| none (run 2) | 63.3 | identical (deterministic) |
| `easycache` (default threshold 0.2, skipped 8/20 steps) | 41.3 | 29.6 dB |
| `easycache threshold=0.5` | 38.7 | 27.1 dB |
| `spectrum` (defaults) | 39.0 | 28.4 dB |

Second prompt (portrait with text on a sign, seed 7): none 64.4 s, `spectrum` 36.3 s.
Kontext edit, 512x512, 28 steps ("OPEN" to "CLOSED"): none 76.3 s, `spectrum` 38.1 s.
The live `sd-server` with `--cache-mode spectrum` answered an A1111 txt2img at 768x768 in 36.5 s.

Images: [`raw/compare.png`](raw/compare.png) (base, easycache, easycache 0.5, spectrum), [`raw/compare2.png`](raw/compare2.png), [`raw/compare3.png`](raw/compare3.png) (input, none, spectrum).

## Interpretation

- `easycache` shows visible speckle noise in the sky of the lighthouse render, at both thresholds. Rejected.
- `spectrum` looked clean in all three comparisons (lighthouse, portrait with legible sign text and fine hands, Kontext text edit). Speedup 1.6 to 2.0x. Applied to `sd-server.service`, `sd-edit` and `sd-insert`.

## Limits and bias audit

- Three prompts, one seed each, one run per cache config. A 5% speed difference is noise; the 1.6x is not.
- Quality judged by eye on three images. Subtle losses (texture, small text, anatomy across many seeds) would not show. If an image ever looks off, drop `--cache-mode spectrum` first.
- I only tested modes I expected to work. `dbcache` / `taylorseer` / `cache-dit` were not run.
- `spectrum` is not applied through the A1111 request, only as a server default; per-request override was not tested.
- Not tested: 1024x1024 or 1536 sizes, SD 1.5 (`ucache` is the UNET mode).

## Not done (candidates)

- Kontext wrappers still pay a cold 21.6 GB load per call (noted in `configs/WRAPPERS.md`: 14.6 s hot vs 42 s cold); moving them to a hot server was not attempted.
- `t5xxl_fp16` (9.8 GB) to q8 would save about 5 GB with no speed change expected; unmeasured.
- Newer, faster models supported upstream (FLUX.2 klein, Z-Image Turbo) not downloaded or tried.
- `sd-reclaim.timer` was documented as redundant and has since been removed (2026-11-18).
- README and journal describe FLUX at 768x768 as about 99 s; that figure predates this build.

## Addendum: FLUX.2 klein 4B against FLUX.1-dev (same day)

Files in `~/Models/sdcpp/flux2/` (8.9 GB, not in git): `flux-2-klein-4b-Q8_0.gguf` ([leejet/FLUX.2-klein-4B-GGUF](https://huggingface.co/leejet/FLUX.2-klein-4B-GGUF), Apache-2.0), `Qwen3-4B-Q8_0.gguf` ([unsloth/Qwen3-4B-GGUF](https://huggingface.co/unsloth/Qwen3-4B-GGUF), `--llm`), `flux2-vae.safetensors` (ungated copy from `Comfy-Org/flux2-dev`). Recipe from upstream `docs/models/flux2.md`: `--cfg-scale 1.0 --steps 4`. Same prompts, sizes (768x768) and seeds as the FLUX.1-dev runs above; `generate_image` seconds, one run each unless noted.

### Instrument readings

| config | seconds |
|---|---:|
| FLUX.1-dev Q8, 20 steps, no cache | 64.4 |
| FLUX.1-dev Q8, 20 steps, spectrum | 36-39 |
| klein 4B Q8, 4 steps (lighthouse; repeat 7.71) | 7.87 |
| klein 4B Q8, 4 steps (portrait) | 8.43 |
| klein 4B Q8, 8 steps (portrait) | 13.27 |
| klein 4B Q8, 4 steps, spectrum | 7.90 |

Images: [`raw/compare4.png`](raw/compare4.png) (lighthouse 4 steps, portrait 4 steps, portrait 8 steps).

### Interpretation

- About 8x faster than uncached FLUX.1-dev and about 4.5x faster than the spectrum-cached one. By eye the images are at least as good: sharper, more natural lighting, correct hands, clean sign text. 8 steps looked no better than 4.
- `spectrum` does nothing at 4 steps (7.9 s vs 7.8 s); leave it off for klein.
- Not applied to `sd-server.service`: open-webui's saved config sends `steps = 20`, which would waste the 4-step model. Switching needs that setting changed to 4 first.

### Limits

- Two prompts, one seed each, judged by eye; no blind comparison. Q8 only, 4B only (9B klein not tried).
- Klein's reference-image editing (a possible replacement for Kontext) was not tested.
- Memory use of klein was not measured.

## Addendum: open-webui wiring (2026-11-18)

Open-webui 0.11.3 (host network) is configured with the `automatic1111` engine at `:7860`, `steps = 20`, `api_params = {"cfg_scale": 1}`, and **image editing disabled** (`images.edit.enable = false`, engine `openai`, a stale ollama base URL).

Readings, klein 4B on a second server (`sd-klein.service`, `:7862`, started with `--steps 4 --cfg-scale 1.0`):

| call | seconds |
|---|---:|
| `POST /v1/images/generations`, 768x768, no extra fields | 8 |
| `POST /v1/images/edits` (multipart `image[]`, `prompt`, `size`), 512x512 | 6 |
| `POST /v1/images/edits` with red-jacket prompt: jacket changed, face and sign preserved | 6 |

- The server's own OpenAI routes work for reference edits on this build (upstream `api.md`: references keep their dimensions). The earlier note in `configs/WRAPPERS.md` that `/v1/images/edits` maps to plain img2img at CFG 7 was about an older build and no longer holds for klein; it was not re-tested on FLUX.1-dev or Kontext.
- A translation shim I wrote first was not needed and was deleted. A first test through it returned an unrelated image because the A1111 `txt2img` route silently ignores `ref_images` on this build (the reference has to go through `sd_cpp_extra_args` or the OpenAI edits route).
- Open-webui settings were **not changed** (needs a config write and container restart).
