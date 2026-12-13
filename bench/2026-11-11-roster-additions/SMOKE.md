# Roster additions smoke test

Function check of four models added to the router, 2026-11-11. No speed, quality or accuracy was measured. Wall times include the model load.

| id | upstream | architecture | layers | experts / used | MTP tensors | thinking switch |
|---|---|---|---:|---|:-:|---|
| `minicpm-v-4.7` | `openbmb/MiniCPM-V-4.7-35B-A3B-gguf` | `qwen35moe` | 40 | 256 / 8 | no | none: thinking is hard-disabled in the template |
| `holo4` | `Hcompany/Holo4-35B-A3B-GGUF` | `qwen35moe` | 40 | 256 / 8 | no | `enable_thinking` |
| `north-mini-code` | `unsloth/North-Mini-Code-1.0-GGUF` | `cohere2moe` | 49 | 128 / 8 | no | `reasoning_effort == "none"` or `reasoning` |
| `nemotron-lightning` | `unsloth/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF` | `nemotron_h_moe` | 53 | 128 / 6 | yes | `enable_thinking` |

File sha256 values were checked against upstream.

## Results through the router

| id | load + first answer (s) | tool call parsed | tool follow-up | image | effort levels |
|---|---:|:-:|:-:|:-:|---|
| `minicpm-v-4.7` | 7.0 | yes | yes | yes | all 7 accepted; 0 reasoning characters at every level |
| `holo4` | 11.2 | yes | yes | yes | all 7 accepted; `none` 0 characters, the other six 756-770 |
| `north-mini-code` | 8.2 | yes | yes | n/a | all 7 accepted; 172 characters at every level, `none` included |
| `nemotron-lightning` | 11.4 | yes | yes | n/a | all 7 accepted; `none` 0 characters, the other six 790-800 |
| `nemotron-lightning` + MTP | 6.9 | yes | yes | n/a | same; 111 of 118 drafted tokens accepted on the first answer |

## north-mini-code thinking switch

Same prompt, temperature 0, reasoning characters:

| request | characters |
|---|---:|
| baseline | 172 |
| top-level `reasoning_effort: none` | 172 |
| `chat_template_kwargs.enable_thinking: false` | 172 |
| `chat_template_kwargs.reasoning: false` | 0 |
| `chat_template_kwargs.reasoning_effort: none` | 0 |

Harnesses that send the top-level field (pi, opencode) have no effect on this model's thinking; send it through `chat_template_kwargs`.

## Not measured

Decode and prefill speed, accuracy, tool-call reliability over long sessions, behaviour at depth, and whether any of these four beats the incumbent default.
