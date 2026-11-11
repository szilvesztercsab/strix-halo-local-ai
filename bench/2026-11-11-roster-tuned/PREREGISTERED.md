# Predictions, written 2026-11-11 before any model output of this run

Anchors: 2026-10-01 bench (decode / prefill d8k): tiel-coder 58/1161 (no MTP then), qwen3.6 58/1037,
qwen3.8 26/230, gpt-oss 71/1551, gemma4-moe-mtp 90/1341, gemma4-dense-mtp 31/224, muse-glimmer 14/290,
laguna-xs 73/1182; lfm2.5 99.8/2546 (2026-11-11 speed phase). Bandwidth-bound decode on this APU
tracks active parameters; MTP adds 1.1-1.3x at shallow depth.

| model | decode prose t/s | prefill d8k t/s | note |
|---|---|---|---|
| lfm2.5 | 100 [85-115] | 2400 [1800-2800] | 2.45B active |
| gpt-oss | 71 [60-80] | 1550 [1300-1800] | unchanged config except top-k 0 |
| laguna-xs | 73 [62-82] | 1180 [1000-1350] | |
| gemma4-moe-mtp | 88 [70-100] | 1340 [1100-1500] | MTP gain small on MoE |
| nemotron-lightning (no MTP) | 65 [45-90] | 1500 [1000-2000] | hybrid Mamba |
| nemotron-lightning-mtp (speed only) | 0.9x of no-MTP [0.7-1.1] | same | Mamba rollback cost; 5090 community data shows slower |
| north-mini-code | 55 [45-68] | 1200 [900-1500] | |
| tiel-coder (MTP n1) | 68 [58-85] | 1150 [1000-1350] | card: 1.22x on their HW |
| qwen3.6 (MTP n2) | 66 [56-80] | 1030 [900-1200] | 58 without MTP |
| holo4 | 56 [48-64] | 1050 [900-1200] | Qwen3.6 base |
| minicpm-v-4.7 | 56 [48-64] | 1050 [900-1200] | qwen35moe |
| qwen3.8 (new Dynamic file, MTP n2) | 27 [22-34] | 230 [200-280] | dense 27B |
| gemma4-dense-mtp | 31 [26-40] | 224 [200-260] | |
| muse-glimmer | 14 [12-17] | 290 [250-330] | |

Quality/agentic predictions (judgment, written blind to results):
- agentic + coder top group: tiel-coder, qwen3.6, qwen3.8, laguna-xs, north-mini-code (all >= 80% of pi tasks).
- the new vision seats minicpm-v-4.7 and holo4 score below tiel-coder on Intel.
- lfm2.5 scores lowest on agentic (pi session 14/25 earlier).

Default-seat prediction: tiel-coder wins all three harnesses on capability per second;
gemma4-moe-mtp is the fastest but loses on Intel/Accur (rank 3/7 earlier).
