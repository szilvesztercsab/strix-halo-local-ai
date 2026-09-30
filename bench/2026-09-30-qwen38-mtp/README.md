# qwen3.8 built-in MTP head — A/B (2026-09-30)

**Wired: `spec-type = draft-mtp`, `spec-draft-n-max = 2`.** Measured 1.55x shallow,
1.89x at ~16k. Production acceptance 52.9%, mean accepted length 2.05.

## The finding

`Qwen3.8-27B-UD-Q4_K_M.gguf` already ships an MTP head — `blk.N.nextn.eh_proj`,
`.enorm`, `.hnorm`, `.shared_head_norm`, read straight out of the GGUF tensor table.
`models.ini` never enabled it, and `--spec-type` defaults to `none`, so it sat unused
with nothing in any log to say so. No other Qwen-family model on the roster has one:

| model | tensors | MTP tensors |
|---|---:|---:|
| qwen3.8 | 866 | **4** |
| qwen3.6 | 733 | 0 |
| tiel-coder | 733 | 0 |
| laguna-xs | 678 | 0 |

## Results

Decode tok/s, 256 generated tokens, warm run. Spare port 8199, router stopped.

| config | shallow | vs base | deep ~16k | vs base |
|---|---:|---:|---:|---:|
| baseline | 11.98 | — | 10.77 | — |
| **mtp-n2** | **18.56** | **1.55x** | **20.32** | **1.89x** |
| mtp-n3 | 17.83 | 1.49x | 18.40 | 1.71x |
| mtp-n4 | 16.83 | 1.40x | 19.14 | 1.78x |

**n-max 2 wins, and the sweep is why.** Accepted tokens per draft *rises* with n-max
(n2 deep 1.14, n3 deep 1.46, n4 shallow 1.49) while throughput *falls*: longer drafts
are accepted more often but each verification pass costs more, and on a bandwidth-bound
APU verification dominates. Taking the "more draft = more speed" assumption would have
cost 10-15%.

**The gain is larger at depth than shallow** — the opposite of the usual decay. The
draft head's cost is fixed while the target's per-token cost grows with KV, so
amortising one weight read across accepted tokens buys more as context grows. Same
shape as `gemma4-dense-mtp`'s flat 1.67x.

## Caveats

- **The deep column is n=1.** Each config's deep `r1` reads ~0.9 tok/s because its wall
  time includes the 16k prefill; only `r2` (warm, cached prefix) is a decode reading.
  Deep n3 (18.40) < n4 (19.14) is non-monotonic, which is the noise floor showing.
  n2 is best or tied-best at both depths and beats baseline decisively either way.
- Test server ran `--ctx-size 65536` and no `mmproj` to keep load time and memory sane.
  Ratios transfer; absolute numbers will not match the 262k production config.

## Guardrails followed (BENCHMARKING lesson 12)

1. **Spare port, router stopped.** A draft model that fails to load is fatal — the
   instance exits 1 and the router answers HTTP 500 to everything. Never the live unit.
2. **`spec_decode_num_drafts_total` checked before believing any number.** Baseline
   recorded 0 drafts, every MTP config recorded non-zero. Without that check a silent
   no-op is indistinguishable from "speculation isn't helping".
3. **KV left at f16.** The upstream recipe recommends `--cache-type-k/v q4_0`; ignored,
   because our own A/B measured KV quant at 0% tg on this exact model and `q8_0` KV +
   MTP + long context is the RADV device-lost combo (llama.cpp #27076).

## Amends lesson 12

"On a bandwidth-bound MoE box, speculative decoding is a net loss" was measured on
**MoE**, where verifying N draft tokens touches up to Nx10 distinct experts and cancels
the bandwidth amortisation. It holds there. It does **not** generalise to dense models:
`gemma4-dense-mtp` 1.67x flat and now `qwen3.8` 1.55-1.89x. Dense has no expert scatter.

## Reproducing

```sh
./ab.sh     # stops the router, sweeps baseline/n2/n3/n4 at two depths, restores it
```
