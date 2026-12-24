# OpenHBF-NPU SiP v1 — Hierarchical Multi-Tier Roofline Report

> 자동 생성 파일입니다 (`python3 -m sim.arch_model.roofline`).

![Hierarchical Multi-Tier Roofline](m0_roofline_chart.svg)

## 1. 하드웨어 Roofline Ceilings & Ridge Points

| SKU | Memory Tier | BW (TB/s) | Eff FP4 (TFLOPS) | FP4 Ridge (FLOP/B) | Eff FP8 (TFLOPS) | FP8 Ridge (FLOP/B) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `SiP-v1-G2` | `L0_SRAM` | 64.000 | 2600 | 40.62 | 1300 | 20.31 |
| `SiP-v1-G2` | `L1_HBM4` | 3.400 | 2600 | 764.71 | 1300 | 382.35 |
| `SiP-v1-G2` | `L2_HBF` | 6.400 | 2600 | 406.25 | 1300 | 203.12 |
| `SiP-v1-G3` | `L0_SRAM` | 64.000 | 2600 | 40.62 | 1300 | 20.31 |
| `SiP-v1-G3` | `L1_HBM4` | 3.400 | 2600 | 764.71 | 1300 | 382.35 |
| `SiP-v1-G3` | `L2_HBF` | 12.000 | 2600 | 216.67 | 1300 | 108.33 |
| `NVMe-Ref` | `L0_SRAM` | 64.000 | 2600 | 40.62 | 1300 | 20.31 |
| `NVMe-Ref` | `L1_HBM4` | 6.800 | 2600 | 382.35 | 1300 | 191.18 |
| `NVMe-Ref` | `L2_NVMe` | 0.046 | 2600 | 56620.21 | 1300 | 28310.10 |

## 2. Kernel Roofline — MiniMax-M4 on `SiP-v1-G3` (1M Context)

| Mode | Kernel | Prec | Tier | OI (FLOP/B) | Ridge | Attainable (TFLOPS) | % Peak | Bound | SFU (FLOP/exp) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Decode B=1 | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **8.00** | 382.35 | 27.2 | 2.1% | `memory_bound` | - |
| Decode B=1 | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Decode B=1 | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **227.50** | 764.71 | 773.5 | 29.8% | `memory_bound` | - |
| Decode B=1 | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **7.99** | 382.35 | 27.2 | 2.1% | `memory_bound` | - |
| Decode B=1 | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **3.62** | 216.67 | 43.4 | 1.7% | `memory_bound` | - |
| Decode B=8 | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **63.93** | 382.35 | 217.4 | 16.7% | `memory_bound` | - |
| Decode B=8 | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Decode B=8 | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **227.50** | 764.71 | 773.5 | 29.8% | `memory_bound` | - |
| Decode B=8 | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **63.62** | 382.35 | 216.3 | 16.6% | `memory_bound` | - |
| Decode B=8 | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **4.24** | 216.67 | 50.9 | 2.0% | `memory_bound` | - |
| Decode B=32 | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **254.91** | 382.35 | 866.7 | 66.7% | `memory_bound` | - |
| Decode B=32 | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Decode B=32 | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **227.50** | 764.71 | 773.5 | 29.8% | `memory_bound` | - |
| Decode B=32 | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **250.05** | 382.35 | 850.2 | 65.4% | `memory_bound` | - |
| Decode B=32 | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **6.85** | 216.67 | 82.2 | 3.2% | `memory_bound` | - |
| Decode B=64 | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **507.65** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Decode B=64 | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Decode B=64 | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **227.50** | 764.71 | 773.5 | 29.8% | `memory_bound` | - |
| Decode B=64 | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **488.73** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Decode B=64 | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **11.21** | 216.67 | 134.6 | 5.2% | `memory_bound` | - |
| Prefill 32K | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **31261.81** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Prefill 32K | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Prefill 32K | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **621378.37** | 764.71 | 2600.0 | 100.0% | `compute_bound` | - |
| Prefill 32K | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **9236.62** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Prefill 32K | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **1349.27** | 216.67 | 2600.0 | 100.0% | `compute_bound` | - |

## 2. Kernel Roofline — MiniMax-M4 on `SiP-v1-G2` (1M Context)

| Mode | Kernel | Prec | Tier | OI (FLOP/B) | Ridge | Attainable (TFLOPS) | % Peak | Bound | SFU (FLOP/exp) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Decode B=1 | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **8.00** | 382.35 | 27.2 | 2.1% | `memory_bound` | - |
| Decode B=1 | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Decode B=1 | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **227.50** | 764.71 | 773.5 | 29.8% | `memory_bound` | - |
| Decode B=1 | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **7.99** | 382.35 | 27.2 | 2.1% | `memory_bound` | - |
| Decode B=1 | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **3.62** | 406.25 | 23.2 | 0.9% | `memory_bound` | - |
| Decode B=8 | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **63.93** | 382.35 | 217.4 | 16.7% | `memory_bound` | - |
| Decode B=8 | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Decode B=8 | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **227.50** | 764.71 | 773.5 | 29.8% | `memory_bound` | - |
| Decode B=8 | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **63.62** | 382.35 | 216.3 | 16.6% | `memory_bound` | - |
| Decode B=8 | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **4.24** | 406.25 | 27.2 | 1.0% | `memory_bound` | - |
| Decode B=32 | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **254.91** | 382.35 | 866.7 | 66.7% | `memory_bound` | - |
| Decode B=32 | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Decode B=32 | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **227.50** | 764.71 | 773.5 | 29.8% | `memory_bound` | - |
| Decode B=32 | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **250.05** | 382.35 | 850.2 | 65.4% | `memory_bound` | - |
| Decode B=32 | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **6.85** | 406.25 | 43.8 | 1.7% | `memory_bound` | - |
| Decode B=64 | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **507.65** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Decode B=64 | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Decode B=64 | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **227.50** | 764.71 | 773.5 | 29.8% | `memory_bound` | - |
| Decode B=64 | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **488.73** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Decode B=64 | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **11.21** | 406.25 | 71.8 | 2.8% | `memory_bound` | - |
| Prefill 32K | `MSA2_QKV_O_Proj` | FP8 | `L1_HBM4` | **31261.81** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Prefill 32K | `MSA2_Sparse_Attn_Core` | FP8 | `L1_HBM4` | **403.83** | 382.35 | 1300.0 | 100.0% | `compute_bound` | 896 |
| Prefill 32K | `MSA2_Compressed_Indexer` | FP4 | `L1_HBM4` | **621378.37** | 764.71 | 2600.0 | 100.0% | `compute_bound` | - |
| Prefill 32K | `MoE_Shared_Expert` | FP8 | `L1_HBM4` | **9236.62** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Prefill 32K | `MoE_Routed_Experts_FP4` | FP4 | `L2_HBF` | **1349.27** | 406.25 | 2600.0 | 100.0% | `compute_bound` | - |

## 2. Kernel Roofline — GLM-5.3 on `SiP-v1-G3` (1M Context)

| Mode | Kernel | Prec | Tier | OI (FLOP/B) | Ridge | Attainable (TFLOPS) | % Peak | Bound | SFU (FLOP/exp) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Decode B=1 | `MLA_QKV_O_Proj` | FP8 | `L1_HBM4` | **10.00** | 382.35 | 34.0 | 2.6% | `memory_bound` | - |
| Decode B=1 | `MLA_DSA_Core` | FP8 | `L1_HBM4` | **110.70** | 382.35 | 376.4 | 29.0% | `memory_bound` | 1024 |
| Decode B=1 | `MoE_Routed_Experts_FP8` | FP8 | `L2_HBF` | **2.13** | 108.33 | 25.5 | 2.0% | `memory_bound` | - |
| Decode B=8 | `MLA_QKV_O_Proj` | FP8 | `L1_HBM4` | **79.77** | 382.35 | 271.2 | 20.9% | `memory_bound` | - |
| Decode B=8 | `MLA_DSA_Core` | FP8 | `L1_HBM4` | **110.70** | 382.35 | 376.4 | 29.0% | `memory_bound` | 1024 |
| Decode B=8 | `MoE_Routed_Experts_FP8` | FP8 | `L2_HBF` | **3.48** | 108.33 | 41.7 | 3.2% | `memory_bound` | - |
| Decode B=32 | `MLA_QKV_O_Proj` | FP8 | `L1_HBM4` | **316.38** | 382.35 | 1075.7 | 82.7% | `memory_bound` | - |
| Decode B=32 | `MLA_DSA_Core` | FP8 | `L1_HBM4` | **110.70** | 382.35 | 376.4 | 29.0% | `memory_bound` | 1024 |
| Decode B=32 | `MoE_Routed_Experts_FP8` | FP8 | `L2_HBF` | **10.06** | 108.33 | 120.7 | 9.3% | `memory_bound` | - |
| Decode B=64 | `MLA_QKV_O_Proj` | FP8 | `L1_HBM4` | **625.67** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Decode B=64 | `MLA_DSA_Core` | FP8 | `L1_HBM4` | **110.70** | 382.35 | 376.4 | 29.0% | `memory_bound` | 1024 |
| Decode B=64 | `MoE_Routed_Experts_FP8` | FP8 | `L2_HBF` | **19.99** | 108.33 | 239.9 | 18.5% | `memory_bound` | - |
| Prefill 32K | `MLA_QKV_O_Proj` | FP8 | `L1_HBM4` | **19589.58** | 382.35 | 1300.0 | 100.0% | `compute_bound` | - |
| Prefill 32K | `MLA_DSA_Core` | FP8 | `L1_HBM4` | **110.70** | 382.35 | 376.4 | 29.0% | `memory_bound` | 1024 |
| Prefill 32K | `MoE_Routed_Experts_FP8` | FP8 | `L2_HBF` | **1966.08** | 108.33 | 1300.0 | 100.0% | `compute_bound` | - |

## 3. 핵심 Roofline 인사이트

- **MSA2 G=128 의 압도적 산술 강도**: MiniMax-M4 `MSA2_Sparse_Attn_Core` 는 `OI = 403.83 FLOP/B` 로 HBM4 FP8 Ridge(`382.35`)를 넘어 **Decode B=1부터 `compute_bound`** 를 달성합니다. 반면 GLM-5.3 `MLA_DSA_Core` 는 `OI = 110.70 FLOP/B` 로 `memory_bound` 에 머무릅니다 (**3.65× 우위**).
- **SFU Softmax 비율 (MSA2 Eq.13)**: `d_k=256, d_v=192` 구조에서 **`896 FLOP/exp`** 를 확보해 지수함수(SFU) 병목을 완화합니다.
- **MoE FP4 Decode → Prefill 전이**: `MoE_Routed_Experts_FP4` 는 Decode B=32에서 `OI = 6.85 FLOP/B` (`memory_bound`, HBF 대역폭 지배)이나, Prefill 32K에서는 `OI = 1349.3 FLOP/B` 로 **`compute_bound`** 영역에 진입합니다.
- **RISK-001 Roofline 근거**: `MSA2_QKV_O_Proj` (Decode B=1)는 `OI = 8.00 FLOP/B` (`27.2 TFLOPS`, 피크 대비 `2.1%`)로 2× HBM4(3.4 TB/s)에 묶여 있습니다 → `WI-M1-06`에서 이중 스트라이핑 / 4× HBM4 확장을 검토합니다.
