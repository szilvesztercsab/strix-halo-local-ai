# Open-weights MoE, ~2.5-3.6B active: research matrix (2026-11-22)

Desk research only. Nothing was run or benchmarked on this box. Sources were fetched by four research passes; several figures come via aggregators or search snippets and are marked.

Evidence classes: **V** = vendor-reported, **I** = independent, **S** = secondary article repeating a vendor number, **nr** = not reported where looked.

## 1. Agentic and coding claims (vendor unless marked)

| Model | Total/active | SWE-bench Verified | SWE-bench Pro / Multilingual | Terminal-Bench | tau / BFCL | Scaffold notes |
|---|---|---|---|---|---|---|
| Inkling-2-Mini | 26.4B / 3.4B nominal (5.4B effective, looped) | 79.2 | Pro v2 Hard 77.9 / 73.7 | v2.1 71.6; v4.0 5.6 | nr | bash-only; TB2.1 with pi v0.83.0; Pro v2 with mini-swe-agent. Original Inkling scored lower on Vals (I): 47.57 vs vendor 62-64 on TB2.1 |
| Ornith-1.5-35B-A3B | 35B / 3B | 79 | 59.6 / 71.4 | v2.1 67.8 (Terminus-2), 68.5 (Claude Code) | nr | OpenHands, 256K ctx. Card's own Qwen3.6 re-run: TB2.1 52.5 |
| Tiel-Coder-35B-A3B | finetune of Ornith | nr | nr | nr | nr | card: SWE-bench-Live 12/25, one run, uploader's GGUF (noise level); MMLU-Pro 73.7 (4-bit, own run) |
| Nex-N2.5-mini | 35.1B / 3B | nr | Pro 43.8 | v2.1 73.4 (also Toolathlon 54.6, OSWorld-Verified 71.2) | nr | aggregator/search only; GGUF status unverified |
| Flint | 40B / 2.5B | 74.2 | "Pro v2" 89.7 (vendor's own bench, not public SWE-bench Pro) | v2.1 54.9 | nr | mini-swe-agent, Terminus-2, pass@1 over 5+ |
| Qwen3.6-35B-A3B | 35B / 3B | 73.4 | 49.5 / 67.2 | v2.0 51.5 | TAU3 67.2 | internal scaffold, 200K, Terminus-2 3h; I: SWE-rebench 24.7% (rank 16/17, window 15 May-1 Jul 2026); I: SWE-bench Lite 48.3% (blogger, mini-swe-agent); Terminal-Bench aggregators conflict (24.6 vs ~51.5) |
| Laguna-XS-2.1 | 33B / 3B | 70.9 | 47.6 / 63.1 | v2.0 37.5 | nr | Poolside "pool" harness via Harbor; its table repeats Qwen's and Cohere's numbers |
| Qwen3-Coder-Next | 80B / 3B | 70.6 | nr | v2.0 36.2 | nr | SWE-Agent; I: SWE-rebench ~40% (Feb-Mar 2026 window, secondary write-up) |
| North-Mini-Code-1.0 | 30B / 3B | 67.6 | 40.2 / nr | v2 36.0 | nr | SWE-Agent 1.1.0, 3 seeds temp 1.0; mini-SWE-Agent 61.0 (search snippet) |
| Sage-A1.5 | ~36B / 3B (inferred) | nr | Pro 61.2 / 72.7 | nr | nr | Qwen3.6 derivative, aggregator source; GGUFs reported |
| GLM-4.7-Flash | 31B / 3B | 59.2 | nr | I (AA): Terminal-Bench Hard 22% | tau2 79.5 (V); I (AA): Agentic Index 46, tau2 Telecom ~99% | older (Jan 2026) |
| Nemotron-3.5-Lightning | 31.6B / 3.6B | 51.56 BF16 / 52.80 NVFP4 (S) | Multilingual 39.33 | v2.1 24.58 (S) | nr | no third-party reproduction; NVIDIA card returned HTTP 401 |
| LFM2.5-24B-A2B | 24B / 2B | 51.0 (OpenCode) | nr | nr | BFCLv4 65.01; tau3-Banking 8.04 | in the same OpenCode harness, Liquid's Qwen3.6 re-run scores 66.2 |
| Mellum2.1-12B-A2.5B | 12B / 2.5B | 47.0 | nr | v2.1 17.4 | nr | JetBrains; via aggregator, Mellum2 vs 2.1 figures inconsistent |
| gpt-oss-20b | 21B / 3.6B | nr (not on the card) | nr | I (aggregators): 3.4% / 13.9% TB2.1 high, harness unclear | nr | arXiv 2604.00362: OpenAI tool-use scores never independently reproduced; the 26% leaderboard entry is the 120B |
| Gemma 4 26B-A4B (borderline, 3.8-4B active) | 25-26B / ~4B | 17.4 (Qwen's run) | 13.8 / 17.3 (Qwen's run) | v2.0 34.2 (Qwen's run) | tau2 68.2 | weak numbers come from Qwen's harness; I: SWE-bench Lite 38.7% |
| Holo4-35B-A3B | 35B / 3B | nr | nr | nr | nr | computer-use model; OSWorld 80.8 (secondary, unconfirmed) |
| MiniCPM-V 4.7 35B-A3B | 35B / 3B | nr | nr | nr | nr | vision model; nothing found |

## 2. General intelligence

| Model | AA Intelligence Index (independent) | Version caveat | Vendor GPQA-D / MMLU-Pro |
|---|---|---|---|
| Qwen3.6-35B-A3B | 32 (Aug article); other sources give 18 (v4.3.2 estimate) and 43 (tweet) | conflicting; v5 page shows N/A | 86.0 / 85.2 |
| Gemma 4 26B-A4B | 31 | Apr 2026 article | 82.3 / 82.6 |
| GLM-4.7-Flash | 30 | Apr 2026 article, older scale | nr |
| Nemotron Cascade 2 | 28 | Apr 2026 article | nr |
| Nemotron-3.5-Lightning | 24 (Aug) vs 6 (current open-weights leaderboard, likely v5) | versions differ | 75.4 / 81.9 |
| gpt-oss-20b | ~24 | approximate | card: GPQA 58.59 (one line unlabeled), MMLU-Pro 73.6 |
| Inkling-2-Mini | 20 | releases page, Nov 2026, version unstated | 86.6 / nr |
| Ornith-1.5 | no AA page | | 89.2 / nr |
| K2 Horizon MoVA (4B active) | 14 | releases page | nr |
| Muse-Glimmer | 6 (leaderboard) vs 35 (Aug article) | conflict suggests re-baseline | nr |
| North-Mini-Code | 3 (releases page); 27.6 in another source | conflict | nr |
| Laguna-XS, Flint, Holo4, MiniCPM-V 4.7, LFM2.5-24B | no AA score found | | LFM2.5 74.42 / nr |

AA v4.3 (Sep 7) and v5 (Oct 27) are different baselines; v5 scores run far lower. Compare only inside one source and one date.

## 3. Models in the range not in the roster

| Model | Released | Notes |
|---|---|---|
| Nex-N2.5-mini | 2026-09-08 | Qwen3.5-35B-A3B-Base derivative; TB2.1 73.4 vendor-only; GGUF unverified |
| Sage-A1.5 | Oct 2026 | Qwen3.6-35B-A3B derivative; third-party GGUFs reported |
| Mellum2.1-12B-A2.5B-Thinking | Oct 2026 | JetBrains; modest SWE-V 47 |
| Qwen3-Coder-Next 80B-A3B | Feb 2026 | llama.cpp-supported; large download |
| GLM-4.7-Flash | Jan 2026 | MIT; independent AA agentic numbers |
| Nemotron Cascade 2 30B-A3B | Mar 2026 | AA 28 |
| Clover-35B-A3B-Preview | Oct 2026 | needs llama.cpp b12052+; no capability figure |
| Kolibri-1 | Oct 2026 | 78B / 3.46B, FP8, German/English, no GGUF found |
| Phai-A1-35B-1M | Nov 18 2026 | weights "coming soon" per a press release; unverified |
| WeMM-Video-35B-A3B | Nov 20 2026 | video-focused |

Qwen3.8 has no A3B MoE (27B dense, 2.4T-A95B, Flash-Next ~6B active).

## 4. Limits

- No SWE-bench or Terminal-Bench figure here is independently reproduced except where marked I.
- Scaffolds differ on nearly every row, and Terminal-Bench versions differ (2.0, 2.1, 4.0).
- Several rows come from aggregators or search snippets, not the model card.
- Release dates conflict across aggregators for Mellum and Qwen3.6.
