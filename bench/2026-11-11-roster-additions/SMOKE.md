# Roster additions, 2026-11-11 — smoke test

Function only. **No speed, quality or accuracy was measured.** Wall times include the model load.

## Sources, verified against the upstream SHA-256

| id | file | source | GiB |
|---|---|---|---:|
| `minicpm-v-4.7` | `MiniCPM-V-4_7-35B-A3B-Q4_K_M.gguf` + `mmproj-model-f16.gguf` | `openbmb/MiniCPM-V-4.7-35B-A3B-gguf` | 19.7 + 1.0 |
| `holo4` | `q4_k_m.gguf` + `mmproj.f16.gguf` | `Hcompany/Holo4-35B-A3B-GGUF` | 19.8 + 0.8 |
| `north-mini-code` | `North-Mini-Code-1.0-UD-Q4_K_XL.gguf` | `unsloth/North-Mini-Code-1.0-GGUF` | 17.9 |
| `nemotron-lightning` | `NVIDIA-Nemotron-3.5-Lightning-30B-A3B-UD-Q4_K_XL.gguf` | `unsloth/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF` | 23.8 |

## GGUF header readings

| id | architecture | layers | experts / used | MTP tensors in file | template switch |
|---|---|---:|---|:-:|---|
| `minicpm-v-4.7` | `qwen35moe` | 40 | 256 / 8 | no | none: thinking hard-disabled in the template |
| `holo4` | `qwen35moe` | 40 | 256 / 8 | no | `enable_thinking` |
| `north-mini-code` | `cohere2moe` | 49 | 128 / 8 | no | `reasoning_effort == "none"` or `reasoning` |
| `nemotron-lightning` | `nemotron_h_moe` | 53 | 128 / 6 | **yes** (`nextn_predict_layers` 1) | `enable_thinking` |

## Results through the router

| id | load + first answer (s) | tool call parsed | tool follow-up | image | effort levels |
|---|---:|:-:|:-:|:-:|---|
| `minicpm-v-4.7` | 7.0 | ✅ | ✅ | ✅ Steam, Fallout 4 | all 7 accepted; **0 reasoning characters at every level** |
| `holo4` | 11.2 | ✅ | ✅ | ✅ Steam, Fallout 4 | all 7 accepted; `none` 0 characters, the other six 756–770 |
| `north-mini-code` | 8.2 | ✅ | ✅ | n/a | all 7 accepted; **172 characters at every level, `none` included** |
| `nemotron-lightning` | 11.4 | ✅ | ✅ | n/a | all 7 accepted; `none` 0 characters, the other six 790–800 |
| `nemotron-lightning-mtp` | 6.9 | ✅ | ✅ | n/a | same as above; **111 of 118 drafted tokens accepted** on the first answer |

## `north-mini-code` effort, narrowed down

Same prompt, temperature 0, reasoning characters:

| request | characters |
|---|---:|
| baseline | 172 |
| top-level `reasoning_effort: none` | 172 |
| `chat_template_kwargs.enable_thinking: false` | 172 |
| `chat_template_kwargs.reasoning: false` | 0 |
| `chat_template_kwargs.reasoning_effort: none` | 0 |

pi and opencode send the top-level field, so for this model their effort setting is inert.

## Not measured

Decode and prefill speed, accuracy, tool-call reliability over long sessions, behaviour at depth, whether the MTP head speeds up `nemotron-lightning`, and whether any of these four beats `tiel-coder`.

Raw responses: `raw/smoke-*.json`. Script: `scripts/smoke.py`.
