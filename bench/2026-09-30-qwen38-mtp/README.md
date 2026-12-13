# MTP speculation: per-model draft length

How much a built-in or bundled multi-token-prediction (MTP) head helps on this machine, and why `spec-draft-n-max` must be swept per model. Measured 2026-09-30 (llama.cpp build not recorded, Vulkan RADV); ratios transfer, absolute numbers do not (test server ran `--ctx-size 65536`, no `mmproj`, a different prompt than the roster sweeps).

## An unused head is silent

`Qwen3.8-27B-UD-Q4_K_M.gguf` ships an MTP head (`blk.N.nextn.*` tensors, visible in the GGUF tensor table). `--spec-type` defaults to `none`, so the head sat unused with nothing in any log saying so. Check the tensor table (see [`ggufcheck.py`](../ggufcheck.py)), then confirm `spec_decode_num_drafts_total` in `/metrics` is non-zero before believing any speculation number: a silent no-op looks the same as "speculation does not help". Of four Qwen-family files checked then, only qwen3.8 had MTP tensors (4 of 866).

## qwen3.8 27B (dense)

Decode t/s, 256 generated tokens, warm run, spare port with the router stopped.

| config | shallow | vs base | deep ~16k | vs base |
|---|---:|---:|---:|---:|
| baseline | 11.98 | | 10.77 | |
| n-max 2 | 18.56 | 1.55x | 20.32 | 1.89x |
| n-max 3 | 17.83 | 1.49x | 18.40 | 1.71x |
| n-max 4 | 16.83 | 1.40x | 19.14 | 1.78x |

Acceptance 52.9% at n-max 2. Accepted tokens per draft rise with n-max while throughput falls: longer drafts are accepted more often, but each verification pass costs more, and on a bandwidth-bound APU verification dominates. The deep column is n=1 (n3 below n4 is the noise floor showing).

## n-max is per model

Each config warmed with the real prompt, mean over n=3.

| model | draft head | best n-max | note |
|---|---|---|---|
| qwen3.8 | fused in the GGUF | 2 | |
| gemma4-dense-mtp | separate 470M assistant model | 4 (3 tied) | n-max 2 loses about 20% of the gain |
| gemma4-moe-mtp | separate MoE MTP file | 2 | ties on speed, far steadier |

gemma4-dense-mtp, decode t/s (shallow / ~16k) and speedup: base 11.90 / 8.93; n2 25.54 / 17.64 (2.15x / 1.98x); n3 27.07 / 22.21 (2.27x / 2.49x); n4 28.51 / 22.47 (2.40x / 2.52x). n3 and n4 are tied at depth.

gemma4-moe-mtp: base 70.80 / 48.22; n2 93.21 / 63.12 (1.32x / 1.31x); n3 89.01 / 63.42; n4 87.32 / 63.84. Same speed at depth, but the standard deviation at depth rises 0.45, 1.52, 4.91 with n-max (shallow 4.38, 9.08, 14.85): longer drafts make throughput erratic as acceptance falls.

Acceptance falls with n-max in every model (gemma4-dense shallow 72.7%, 60.3%, 53.3%), yet only on gemma4-dense does throughput still rise over that range; it falls on qwen3.8 and is flat on gemma4-moe. Tune on throughput; read acceptance only to explain it.

## Dense versus MoE

Speculation with MTP gives dense models a gain that holds with depth (gemma4-dense 1.66x, 1.67x, 1.67x at 1k, 9k, 37k; qwen3.8 above). On MoE models the gain fades: gemma4-moe 1.44x, 1.13x, 1.07x at 1k, 9k, 37k, though 1.31x at 16k in the sweep above. (These ratios come from an earlier 1k/9k/37k real-prose sweep with a different prompt, so they differ from the shallow ratios above, 2.15-2.40x and 1.32x. Compare depth trends, not absolute ratios.) Likely cause: verifying N draft tokens touches up to N times as many experts, which cancels the bandwidth saving. Non-MTP speculation on a large MoE lost badly (draft model 0.2x, n-gram about 0.9x, 2026-09, retired model). A draft head that fails to load is fatal: the instance exits 1 and the router answers HTTP 500 to every request, so test speculation on a spare port with the router stopped.

Later rounds measured other mechanisms: see [quant-choice](../2026-11-20-quant-choice/RESULTS.md) (DFlash2 beat MTP on qwen3.6 and qwen3.8) and [lfm2.5](../2026-11-11-lfm2.5/RESULTS.md) (a draft head that loses at depth).
