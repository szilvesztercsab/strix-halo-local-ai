# Image generation: step cache and FLUX.2 klein

Speed of stable-diffusion.cpp `--cache-mode` options and of FLUX.2 klein 4B against FLUX.1-dev; measured 2026-11-17 on stable-diffusion.cpp master_1043_3be2378, Vulkan RADV. Quality was judged by eye on a few images and not scored; PSNR against the uncached render measures difference, not worse.

The image server was stopped for the runs, which used `sd-cli` with the same weights and flags as the service.

## Step cache on FLUX.1-dev

FLUX.1-dev Q8, 768x768, 20 steps, `--guidance 3.5 --cfg-scale 1`, euler, flash attention, seed 42. `generate_image` time from the sd-cli log (includes text encode and VAE decode; weights already loaded).

| config | seconds | PSNR vs uncached |
|---|---:|---:|
| none (run 1) | 64.4 | n/a |
| none (run 2) | 63.3 | identical (deterministic) |
| `easycache` (default threshold 0.2, skipped 8 of 20 steps) | 41.3 | 29.6 dB |
| `easycache threshold=0.5` | 38.7 | 27.1 dB |
| `spectrum` (defaults) | 39.0 | 28.4 dB |

Second prompt (portrait with text on a sign, seed 7): none 64.4 s, `spectrum` 36.3 s. Kontext edit, 512x512, 28 steps: none 76.3 s, `spectrum` 38.1 s.

`easycache` shows visible speckle noise in the sky of the lighthouse render at both thresholds; rejected. `spectrum` looked clean in all three comparisons (lighthouse, portrait with legible sign text and fine hands, Kontext text edit), at 1.6 to 2.0x. If an image ever looks off, drop `--cache-mode spectrum` first.

## FLUX.2 klein 4B

Same prompts, sizes and seeds. Files: `flux-2-klein-4b-Q8_0.gguf` (leejet/FLUX.2-klein-4B-GGUF), `Qwen3-4B-Q8_0.gguf` as `--llm` (unsloth/Qwen3-4B-GGUF), `flux2-vae.safetensors`. Recipe from the upstream stable-diffusion.cpp `docs/models/flux2.md`: `--cfg-scale 1.0 --steps 4`.

| config | seconds |
|---|---:|
| FLUX.1-dev Q8, 20 steps, no cache | 64.4 |
| FLUX.1-dev Q8, 20 steps, spectrum | 36-39 |
| klein 4B Q8, 4 steps (lighthouse; repeat 7.71) | 7.87 |
| klein 4B Q8, 4 steps (portrait) | 8.43 |
| klein 4B Q8, 8 steps (portrait) | 13.27 |
| klein 4B Q8, 4 steps, spectrum | 7.90 |

About 8x faster than uncached FLUX.1-dev and 4.5x faster than the spectrum-cached one. By eye the images are at least as good (sharper, correct hands, clean sign text); 8 steps looked no better than 4. `spectrum` does nothing at 4 steps, so leave it off for klein.

## Server routes

On a klein server started with `--steps 4 --cfg-scale 1.0`: `POST /v1/images/generations` at 768x768 took 8 s; `POST /v1/images/edits` (multipart `image[]`, `prompt`, `size`) at 512x512 took 6 s and changed only the requested part of the picture. The A1111-style `txt2img` route silently ignores `ref_images` on this build; send references through the OpenAI edits route or `sd_cpp_extra_args`.

## Not measured

- Three prompts, one seed each, one run per cache config; a 5% speed difference is noise, the 1.6x is not. Subtle losses (texture, small text, anatomy across many seeds) would not show by eye, and there was no blind comparison.
- Cache modes `dbcache`, `taylorseer`, `cache-dit` were not run; sizes other than 768x768 (and 512 for edits), SD 1.5, and the 9B klein were not tried.
- Per-request override of `--cache-mode` through the server API, and klein memory use.
- Kontext editing pays a cold 21.6 GB load per call when run as a one-shot CLI; a hot server was not tried.
