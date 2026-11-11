# LFM2.5-24B-A2B (QAD Q4_0) + DSpark, pre-registered 2026-11-11, before any measurement

Anchors (measured, RESULTS.md 2026-10-01): gpt-oss-20b 71 dec / 1551 pf (3.6B active),
qwen3.6 58 / 1037 (3B active), laguna-xs 73 / 1182, gemma4-moe-mtp 90 / 1341 (4B active + MTP).
Effective bandwidth implied by gpt-oss: ~135 GB/s.

LFM2.5 active 2.45B at ~4.5 bit => ~1.4 GB/token => ~100 tok/s bandwidth-bound.

| metric | prediction | range |
| decode, spec off (prose) | 100 tok/s | 85-120 |
| decode, DSpark best n-max vs off | 1.25x | 0.9-1.8 |
| DSpark n-max 9 vs best n-max | n-max 9 is NOT the best | -- |
| prefill d8k, ubatch 2048 | 2100 tok/s | 1500-2800 |
| ubatch 2048 vs 512 on d8k prefill | 2048 faster by 10-30% | -- |
| load | < 20 s | -- |
| GTT resident | 17-20 GiB | -- |

Reason for the n-max call: 64 experts, top-4. Verifying 9 draft tokens touches the union of
their experts (~28 of 64 expected) instead of 4, so expert traffic grows ~7x; the verify step
stops being free and a block of 9 should lose to a shorter block unless acceptance is very high.

Quality is NOT measured here. Vendor: "not recommended for knowledge-heavy tasks on its own".

## Round 1 read (instrument, before round 2 predictions)
decode spec-off: 98-100 tok/s steady (F: 99.9/99.6/99.9/98.6) with transient dips to 58-65 -> prediction 100 [85-120] HIT.
DSpark vs off: n-max 9 prose 71/80, code 43/43 => 0.45-0.8x (SLOWER); n-max 5 ~1.0x; n-max 3 prose 1.06x, code 0.95x.
  prediction "best n-max 1.25x [0.9-1.8]" MISSED HIGH (observed ~1.0-1.06x); "n-max 9 not best" HIT.
prefill d8k 2290-2610 across configs -> prediction 2100 [1500-2800] HIT. A's 1043 is first-process shader compile, discard.
Round 1 is confounded by run order (A cold) and noise (single dips). Round 2 interleaves and repeats.

## Round 2 predictions
- ubatch: 512/1024/2048 within 10% of each other on d8k and d32k; 1024 not distinguishable from 2048.
- DSpark on a copy-heavy edit task (rewrite a 100-line file with type hints) is the best case for drafting:
  n-max 3 gives 1.1-1.5x there; on prose/code-gen stays 0.95-1.10x.
- Net: spec decoding costs +4.5 GiB GTT and earns <=10% on most work => keep it only if the copy-heavy
  case clears ~1.3x; otherwise recommend n-max 3 as a near-free option or off.

## Depth prediction, written before the spec-off depth run (router, spec n-max 3 measured first)
spec ON measured: 29k ctx decode 55.2 tok/s (acc 42%), 99k ctx decode 18.2 tok/s (acc 5.5%).
KV read/token = ctx x 20 KiB (10 attn layers x 8 kv heads x 64 x 2 x 2B) => 99k ~ 2 GiB/token.
spec OFF prediction: 29k ~ 70 tok/s [60-80]; 99k ~ 38 tok/s [30-45].  If so, DSpark is a net loss at depth.
