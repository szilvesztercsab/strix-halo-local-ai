## A ubatch
### qwen3.6/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf
| model                          |       size |     params | backend    | ngl | n_ubatch |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | -------: | --: | --------------: | -------------------: |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |     1024 |   1 |          pp2048 |      1811.32 ± 61.65 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |     1024 |   1 |           tg128 |         62.97 ± 0.37 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |     1024 |   1 | pp2048 @ d30000 |        889.99 ± 2.42 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |     1024 |   1 |  tg128 @ d30000 |         52.16 ± 0.18 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |     2048 |   1 |          pp2048 |       1940.48 ± 5.20 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |     2048 |   1 |           tg128 |         62.77 ± 0.17 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |     2048 |   1 | pp2048 @ d30000 |        930.47 ± 3.71 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.10 GiB |    35.51 B | Vulkan     | 999 |     2048 |   1 |  tg128 @ d30000 |         52.21 ± 0.11 |

build: 0cce7580b (12378)
### tiel-coder/Tiel-Coder-35B-A3B-MTP-UD-Q4_K_XL.gguf
| model                          |       size |     params | backend    | ngl | n_ubatch |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | -------: | --: | --------------: | -------------------: |
| qwen35moe 35B.A3B Q4_K - Medium |  21.18 GiB |    35.51 B | Vulkan     | 999 |     1024 |   1 |          pp2048 |       1791.95 ± 5.35 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.18 GiB |    35.51 B | Vulkan     | 999 |     1024 |   1 |           tg128 |         60.37 ± 0.51 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.18 GiB |    35.51 B | Vulkan     | 999 |     1024 |   1 | pp2048 @ d30000 |        852.71 ± 1.85 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.18 GiB |    35.51 B | Vulkan     | 999 |     1024 |   1 |  tg128 @ d30000 |         48.88 ± 0.65 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.18 GiB |    35.51 B | Vulkan     | 999 |     2048 |   1 |          pp2048 |      1886.49 ± 25.28 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.18 GiB |    35.51 B | Vulkan     | 999 |     2048 |   1 |           tg128 |         59.25 ± 0.51 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.18 GiB |    35.51 B | Vulkan     | 999 |     2048 |   1 | pp2048 @ d30000 |        907.04 ± 0.22 |
| qwen35moe 35B.A3B Q4_K - Medium |  21.18 GiB |    35.51 B | Vulkan     | 999 |     2048 |   1 |  tg128 @ d30000 |         50.56 ± 0.66 |

build: 0cce7580b (12378)
