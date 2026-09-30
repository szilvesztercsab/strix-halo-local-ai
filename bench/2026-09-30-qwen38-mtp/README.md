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

---

# Part 2 — the n-max sweep across every MTP-capable model (2026-09-30)

**The optimal `spec-draft-n-max` is per-model. Copying one model's value to another
would have caused a regression.**

| model | draft head | measured best | wired |
|---|---|---|---|
| qwen3.8 | fused in GGUF (`blk.N.nextn.*`) | **n2** | n2 |
| gemma4-dense-mtp | separate 470M `gemma4-assistant` | **n4** (n3 tied) | n4 — unchanged |
| gemma4-moe-mtp | separate MoE MTP file | **n2** (ties at depth, far steadier) | n4 → **n2** |

Method improved over Part 1: each config is warmed with the *real* prompt before
measuring, so all three reps are decode over a cached prefix rather than one
prefill-contaminated sample. Mean ± sd over n=3.

## gemma4-dense-mtp — already optimal, n2 would have been a regression

| cfg | shallow | × | sd | deep ~16k | × | sd | acceptance s/d |
|---|---:|---:|---:|---:|---:|---:|---|
| base | 11.90 | — | 0.04 | 8.93 | — | 0.04 | — |
| n2 | 25.54 | 2.15× | 1.39 | 17.64 | 1.98× | 0.28 | 72.7% / 76.9% |
| n3 | 27.07 | 2.27× | 1.53 | 22.21 | **2.49×** | 0.47 | 60.3% / 72.0% |
| n4 | 28.51 | 2.40× | 3.28 | 22.47 | **2.52×** | 0.67 | 53.3% / 63.3% |

n3 and n4 are statistically tied at depth (22.21 ± 0.47 vs 22.47 ± 0.67). **n2 is a
clear regression — 1.98× against 2.5×.** Had the qwen3.8 result been applied across the
board this model would have lost ~20% of its speculation gain. Left at n4.

## gemma4-moe-mtp — a tie on speed, a win on stability

| cfg | shallow | × | sd | deep ~16k | × | sd | acceptance s/d |
|---|---:|---:|---:|---:|---:|---:|---|
| base | 70.80 | — | 1.67 | 48.22 | — | 0.38 | — |
| **n2** | **93.21** | **1.32×** | **4.38** | 63.12 | 1.31× | **0.45** | 71.8% / 75.9% |
| n3 | 89.01 | 1.26× | 9.08 | 63.42 | 1.32× | 1.52 | 60.9% / 68.2% |
| n4 | 87.32 | 1.23× | 14.85 | 63.84 | 1.32× | 4.91 | 53.6% / 61.4% |

All three are the same speed at depth (1.31–1.32×). They are **not** the same run to run:
sd rises 0.45 → 1.52 → **4.91** at depth and 4.38 → 9.08 → **14.85** shallow. Longer
drafts make throughput progressively more erratic as acceptance falls. Moved to n2 for
predictability, not for a higher mean.

## Acceptance is not the objective

Acceptance falls monotonically with n-max in every model measured
(dense shallow 72.7 → 60.3 → 53.3%), yet on gemma4-dense throughput *rises* over the
same range. Each accepted token amortises more of the target's weight read, so a lower
acceptance rate on longer drafts can still win. Tune on throughput; read acceptance only
to explain the result. Upstream calls acceptance "a vanity metric" and this agrees.

## Why the models disagree

qwen3.8's head is **fused into the GGUF**; gemma4's is a **separate 470M model**
(`gemma4-assistant`, 1024-dim, projecting to the target's 5376). A standalone draft pays
a real forward pass per draft token, which moves the cost balance — so the optimum sits
at a different n. This is why the setting has to be swept per model rather than inherited.

## Caveats

- Absolute numbers do not reconcile with the 2026-09-27/28 sweep (that recorded
  gemma4-moe at 119.5 t/s @1.4k; this measures 70.80 baseline). Different prompt, no
  `mmproj`, `--ctx-size 65536`, no `--reasoning`. Only the **within-run ratios** are valid.
- "deep" here is **~16k**. The earlier finding that gemma4-moe speculation decays to
  1.07× was measured at **37k**. At 16k it still holds 1.31×, so these do not conflict —
  the MoE penalty appears somewhere beyond 16k. The lesson-12 amendment should read
  "dense holds at depth, MoE fades" rather than "MoE never benefits".
