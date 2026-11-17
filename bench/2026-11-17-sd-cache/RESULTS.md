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
- `sd-reclaim.timer` is documented as redundant (WRAPPERS.md) but still active.
- README and journal describe FLUX at 768x768 as about 99 s; that figure predates this build.
