# Tiny seat: MiniCPM5-1B vs LFM3 and MiniCPM5-2B

llama.cpp b13732 (Vulkan), direct `llama-server` on port 8101, `tiny.py speed` and `tiny.py tools`.
The router stayed up with qwen4-35b loaded and idle (no client during the speed runs).
Sweep method is the roster sweep's (`../2026-12-30-roster-depth/sweep.py`).

## Speed (t/s)

| Model | Quant | Decode shallow | Decode 2k | Decode 28k | Decode 100k | Prefill 28k | Prefill 100k |
|---|---|---|---|---|---|---|---|
| MiniCPM5-1B | Q8_0 | 204.0 | 184.0 | 116.6 | 60.0 | 3929 | 1490 |
| LFM3-1.7B | QAD Q4_0 | 148.9 | 143.6 | 119.4 | 81.6 | 4756 | 3209 |
| LFM3-VL-2B | QAD Q4_0 | 156.7 | 145.2 | 120.2 | 81.1 | 4777 | 3177 |
| MiniCPM5-2B | Q4_K_M | 128.7 | 122.1 | 74.4 | 37.2 | 1810 | 775 |

## Tool calls (12 cases x 3 seeds, temperature 0.2)

| Model | Passed | Failed cases |
|---|---|---|
| LFM3-1.7B | 36/36 | none |
| MiniCPM5-2B | 31/36 | error recovery (0/3), injection (1/3) |
| LFM3-VL-2B | 27/36 | calls a tool when none is needed (2 cases, 0/3), one call instead of two in parallel (0/3) |
| MiniCPM5-1B | 22/36 | shell, no-tool (2), error recovery, injection, typed argument |

LFM3-VL-2B vision (OCR, counting, bar chart, image to tool call): 12/12.

## Decision

`lfm3-vl-2b` replaces `minicpm5-1b`: the owner wants vision in the tiny seat. `lfm3-1.7b` had the
better tool score. Served through the router with the model card's sampling (temp 0.1, top-k 50,
repeat penalty 1.1), `lfm3-vl-2b` scored the same 27/36 and 12/12, and returned reasoning text.
The card advises against it for coding, multi-turn conversations and complex reasoning.

## Limits

- The cases are easy and LFM3-1.7B saturates them: they separate the models' basics, not agentic depth.
- Vision images are synthetic. Thinking mode was not tested separately (template defaults).
- The `parallel` rows in `tools.jsonl` were re-graded from the recorded calls after a grader bug.
