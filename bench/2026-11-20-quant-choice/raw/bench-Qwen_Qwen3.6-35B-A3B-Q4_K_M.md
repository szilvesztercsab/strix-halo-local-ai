load_backend: loaded RPC backend from /usr/lib/llama.cpp-vulkan/libggml-rpc.so
ggml_vulkan: Found 1 Vulkan devices:
ggml_vulkan: 0 = AMD Radeon 8060S Graphics (RADV STRIX_HALO) (radv) | uma: 1 | rebar: 1 | fp16: dot2 | bf16: 0 | fp4: 0 | warp size: 64 | shared memory: 65536 | int dot: 1 | matrix cores: KHR_coopmat
load_backend: loaded Vulkan backend from /usr/lib/llama.cpp-vulkan/libggml-vulkan.so
load_backend: loaded CPU backend from /usr/lib/llama.cpp-vulkan/libggml-cpu-zen4.so
| model                          |       size |     params | backend    | ngl |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | --: | --------------: | -------------------: |
| qwen35moe 35B.A3B Q4_K - Medium |  20.74 GiB |    35.51 B | Vulkan     | 999 |   1 |          pp2048 |       1448.84 ± 5.61 |
| qwen35moe 35B.A3B Q4_K - Medium |  20.74 GiB |    35.51 B | Vulkan     | 999 |   1 |            tg64 |         69.92 ± 0.92 |

build: 0cce7580b (12378)
