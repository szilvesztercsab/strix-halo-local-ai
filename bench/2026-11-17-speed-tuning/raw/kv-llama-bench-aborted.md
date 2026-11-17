## D kv
### qwen3.8/Qwen3.8-27B-UD-Q4_K_M.gguf
| model                          |       size |     params | backend    | ngl | type_k | type_v |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | -----: | -----: | --: | --------------: | -------------------: |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |    f16 |    f16 |   1 |           pp512 |        395.97 ± 7.45 |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |    f16 |    f16 |   1 |           tg128 |         13.04 ± 0.06 |
| qwen35 27B Q4_K - Medium       |  15.42 GiB |    27.32 B | Vulkan     | 999 |    f16 |    f16 |   1 |  pp512 @ d64000 |        177.77 ± 2.10 |
