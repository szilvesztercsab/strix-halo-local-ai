## D kv (trimmed)
### qwen3.8/Qwen3.8-27B-UD-Q4_K_M.gguf k=v=f16
| model                          |       size |     params | backend    | ngl |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | --: | --------------: | -------------------: |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |   1 |           pp512 |        387.03 ± 0.00 |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |   1 |           tg128 |         13.11 ± 0.00 |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |   1 |  pp512 @ d64000 |        178.65 ± 0.00 |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |   1 |  tg128 @ d64000 |         10.45 ± 0.00 |

build: 0cce7580b (12378)
### qwen3.8/Qwen3.8-27B-UD-Q4_K_M.gguf k=v=q8_0
| model                          |       size |     params | backend    | ngl | type_k | type_v |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | -----: | -----: | --: | --------------: | -------------------: |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |   q8_0 |   q8_0 |   1 |           pp512 |        392.32 ± 0.00 |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |   q8_0 |   q8_0 |   1 |           tg128 |         13.08 ± 0.00 |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |   q8_0 |   q8_0 |   1 |  pp512 @ d64000 |        176.75 ± 0.00 |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |   q8_0 |   q8_0 |   1 |  tg128 @ d64000 |         11.43 ± 0.00 |

build: 0cce7580b (12378)
### qwen3.6/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf k=v=f16
| model                          |       size |     params | backend    | ngl |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | --: | --------------: | -------------------: |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |   1 |           pp512 |       1652.01 ± 0.00 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |   1 |           tg128 |         62.26 ± 0.00 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |   1 |  pp512 @ d64000 |        531.39 ± 0.00 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |   1 |  tg128 @ d64000 |         44.57 ± 0.00 |

build: 0cce7580b (12378)
### qwen3.6/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf k=v=q8_0
| model                          |       size |     params | backend    | ngl | type_k | type_v |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | -----: | -----: | --: | --------------: | -------------------: |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |   q8_0 |   q8_0 |   1 |           pp512 |       1621.29 ± 0.00 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |   q8_0 |   q8_0 |   1 |           tg128 |         63.15 ± 0.00 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |   q8_0 |   q8_0 |   1 |  pp512 @ d64000 |        534.14 ± 0.00 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |   q8_0 |   q8_0 |   1 |  tg128 @ d64000 |         50.29 ± 0.00 |

build: 0cce7580b (12378)
