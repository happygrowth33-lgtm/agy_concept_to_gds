# 01. OpenHBF-NPU SiP v1 시스템 아키텍처 스펙

## 1. 설계 비전 및 핵심 목표

**OpenHBF-NPU SiP v1**은 2.74조 파라미터(활성 66B) 규모의 **MiniMax-M4** (arXiv:2612.11484, 2026년 12월)와 **GLM-5.3** (744B / 40B Active, 2026년 8월) 등 **초대형 Sparse MoE + 1M Context LLM**을 **단일 2.5D 패키지(SiP)** 내에서 저지연·고효율로 추론하기 위한 이기종(Heterogeneous) 칩렛 아키텍처입니다.

기존 HBM 전용 아키텍처의 용량·비용 한계와 외부 PCIe NVMe SSD 오프로딩의 높은 접근 지연(tR ~85 µs + Host/Driver 오버헤드)을 극복하기 위해, **SK hynix/SanDisk OCP HBF(High Bandwidth Flash) 16-Hi 표준**과 **UCIe 4.0 (`UCIe.mem`)** 인터커넥트를 결합하고, MiniMax-M4의 **MSA2 2-Layer Lookahead + MFlashKV 4 KiB 블록 구조**를 하드웨어 레벨에서 직접 지원합니다.

---

## 2. 패키지 전체 토폴로지

```mermaid
flowchart LR
    subgraph SIP["OpenHBF-NPU SiP v1 (2.5D Silicon Interposer)"]
        direction LR
        HBF0["HBF Stack 0<br/>SK hynix 16-Hi 512GB<br/>7nm ASAP7 Base Die"]
        HBF1["HBF Stack 1<br/>SK hynix 16-Hi 512GB<br/>7nm ASAP7 Base Die"]
        HBM0["HBM4 Stack 0<br/>64GB · 2.0 TB/s"]
        NPU["NPU Compute Chiplet<br/>2nm GT2N GAA / BSPDN<br/>64 Tiles · 256MB SRAM<br/>2.0 PF FP8 / 4.0 PF FP4"]
        HBM1["HBM4 Stack 1<br/>64GB · 2.0 TB/s"]
        HBF2["HBF Stack 2<br/>SK hynix 16-Hi 512GB<br/>7nm ASAP7 Base Die"]
        HBF3["HBF Stack 3<br/>SK hynix 16-Hi 512GB<br/>7nm ASAP7 Base Die"]

        HBF0 <-->|"UCIe 4.0 (4x/8x x64)"| NPU
        HBF1 <-->|"UCIe 4.0 (4x/8x x64)"| NPU
        HBM0 <-->|"HBM4 2048b PHY"| NPU
        NPU <-->|"HBM4 2048b PHY"| HBM1
        NPU <-->|"UCIe 4.0 (4x/8x x64)"| HBF2
        NPU <-->|"UCIe 4.0 (4x/8x x64)"| HBF3
    end
```

### SKU 구성 비교
| SKU | HBF 구성 (SK hynix 16-Hi) | HBF 총용량 | HBF 집계 대역폭 | UCIe 4.0 x64 링크 수 | HBM4 구성 | 용도 |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Grade-2** (`openhbf_sip_v1_grade2`) | 4× 512GB @ 1.6 TB/s | 2,048 GB | 6.4 TB/s | 16× x64 (4/stack) | 2× 64GB (128GB, 4.0 TB/s) | 균형형 추론 베이스라인 |
| **Grade-3** (`openhbf_sip_v1_grade3`) | 4× 512GB @ 3.0 TB/s | 2,048 GB | 12.0 TB/s | 32× x64 (8/stack) | 2× 64GB (128GB, 4.0 TB/s) | 최고 대역폭 / 멀티배치 플래그십 |
| **Pure-HBF** (`openhbf_sip_v1_pure_hbf`) | 4× 512GB @ 3.0 TB/s | 2,048 GB | 12.0 TB/s | 32× x64 (8/stack) | 없음 (512MB SRAM) | 저비용/초고용량 비교 기준 |
| **NVMe Ref** (`nvme_ssd_offload_ref`) | 4× PCIe Gen5 x4 NVMe | 8,192 GB | 0.056 TB/s | PCIe Gen5 | 4× 64GB (256GB, 8.0 TB/s) | 외부 SSD KV 오프로드 비교 기준 |

---

## 3. 타겟 AI 모델 파라미터 및 메모리 매핑

### 3.1 MiniMax-M4 (Primary Target — arXiv:2612.11484)
논문에서 명시적으로 확인된 스펙과 모델링용으로 도출된 MoE 차원을 명확히 분리하여 관리합니다.

| 항목 | 값 | 출처 구분 | 비고 |
| :--- | :--- | :---: | :--- |
| 총 파라미터 / 활성 파라미터 | **2.74T / 66B** | 논문 확인 | Native Multimodal MoE |
| Attention 레이어 수 | **68 layers** | 논문 확인 | 전 레이어 MSA2 적용 |
| Attention 구조 | **Shared-KV MQA** (`H_q=128, H_kv=1, d_h=256`) | 논문 확인 | 64 RoPE + 192 Rotary-free V |
| Sparse KV Block / Top-K | `B_k = 16` tokens, `k = 128` blocks (**2,048 tokens**) | 논문 확인 | FP8 E4M3 → **정확히 4,096 B (4 KiB)/block** |
| Indexer 구조 | `H_I = 16`, `d_I = 128`, 4× key compression | 논문 확인 | FP4 block-scaled, **2-layer lookahead (`m=2`)** |
| QAT 양자화 | Routed MoE: **FP4 1D block-scaled** / Attn·Shared: **FP8 E4M3** | 논문 확인 | 0.5625 B/param (FP4+scale), 1.0 B/param (FP8) |
| Vision / Draft 모델 | ViT-H **631M** / DSpark **5-layer dense** | 논문 확인 | DSpark ≈ 1.5B 가정 |
| 최대 컨텍스트 | **1,048,576 tokens (1M)** | 논문 확인 | YaRN RoPE |
| `hidden_size` (`d_model`) | **7,168** | 도출/구성 가능 | `128 heads × 56` |
| `num_routed_experts` / `top_k` / `shared` | **512 / 6 / 1** | 도출/구성 가능 | SwiGLU FFN `expert_ffn_dim = 3,584` |
| `vocab_size` | **200,000** | 도출/구성 가능 | Untied Embed + LM Head |
| 계산된 총 / 활성 파라미터 | **2.723T / 67.26B** (LM Head 제외 시 65.8B) | 정합성 검증 | 공식 수치 대비 **-0.6% / +1.9% 오차** |

### 3.2 GLM-5.3 (Secondary Benchmark — Z.ai, Aug 2026)
| 항목 | 값 | 비고 |
| :--- | :--- | :--- |
| 총 / 활성 파라미터 | **744B / 40B** | 78 layers (3 Dense + 75 MoE), `d_model = 6,144` |
| Attention 구조 | **MLA + DSA + IndexShare** | `H_q=64`, KV latent `512+64 = 576`, Top-2048 tokens |
| Indexer 공유 / Lookahead | 4개 레이어당 1회 공유 (`IndexShare`) | **2-layer KV lookahead 없음 (`m=0`)** |
| MoE 전문가 | 256 routed + 1 shared (Top-8) | `expert_ffn_dim = 2,048`, `dense_ffn_dim = 12,288` |
| 최대 컨텍스트 | **1,048,576 tokens (1M)** | MTP speculative decoding 지원 |

---

## 4. Tiered Memory 배치 전략 (HBM4 + SK hynix HBF)

MiniMax-M4의 **FP4 MoE Weights (~1.5 TB)** 와 **1M-context KV Cache (~17.0 GiB/session)** 를 각 계층의 지연·대역폭·내구성 특성에 맞춰 배치합니다.

| 메모리 계층 | 용량 / 대역폭 | 배치 데이터 | 하드웨어 역할 |
| :--- | :--- | :--- | :--- |
| **L0: NPU On-Chip SRAM** | 256 MB (64× 4 MB) | 활성 Q/K/V/O 타일, Softmax 누산, 현재 토큰 Activations, 소규모 Router bias | 연산 데이터 재사용 극대화 |
| **L1: 2× HBM4 Stacks** | 128 GB / 4.0 TB/s | • Non-routed FP8 가중치 (~15 GB: Attention, Shared Expert, Embed/LM Head, ViT)<br/>• DSpark Draft 모델 (~1.5 GB)<br/>• MSA2 FP4 Compressed Index Cache (세션당 ~0.6 GB @ 1M ctx)<br/>• **Layer 0–1 Pinned KV Blocks** (lookahead 미적용 레이어 지연 차단)<br/>• **MFlashKV Exact-LRU Hot KV Pool** + 잔여 공간 Hot Expert 캐시 | 초저지연(ns급) 핫 데이터 및 Indexer 스코어링 |
| **L2: 4× SK hynix HBF 16-Hi** | 2,048 GB / 6.4–12.0 TB/s | • **Dense Weight Zone (TLC/MLC)**: Routed MoE FP4 가중치 (~1.5 TB, 2.5 TB+ 여유로 듀얼 모델/LoRA 수용 가능)<br/>• **High-Endurance KV Zone (pSLC)**: 1M ctx 콜드 KV 블록 풀 (4 KiB 페이지 정렬, Append-Only 로그) | 초고용량·비휘발성·멀티플레인 병렬 스트리밍 |

### 왜 Lookahead (`m=2`) + HBF가 결합될 때 KV Stall이 사라지는가?
- MiniMax-M4 레이어 `n` (`n ≥ 2`)의 Attention KV 블록 선택은 **레이어 `n-2`의 Attention 직후(MoE 이전) hidden state**에서 이미 확정됩니다.
- NPU 내 하드웨어 **MSA2 Lookahead Indexer**가 HBM4의 압축 인덱스를 스캔해 미스(Miss)된 4 KiB 블록 주소를 `HBF_KV_PREFETCH_BATCH` 패킷으로 즉시 전송합니다.
- 이 프리페치 요청은 **2개 MoE 레이어 + 1개 Attention 레이어 연산 시간(`T_window`)** 동안 백그라운드에서 SK hynix HBF의 1,024개 독립 플레인에서 병렬로 읽혀(tR ≈ 12 µs pSLC) HBM4/SRAM 버퍼에 미리 도착합니다.
- 결과적으로 `T_kv_fetch ≤ T_window` 조건이 성립하는 한 **KV 오프로딩으로 인한 임계 경로 Stall은 `0 µs`** 가 됩니다.

---

## 5. Beachfront (Shoreline) 및 다이 크기 검증

2nm GT2N **NPU Compute Chiplet** 타겟 다이 치수: **`22 mm × 26 mm = 572 mm²`** (EUV Reticle 한도 `858 mm²` 대비 66.7%, 둘레 총 `96 mm`).

| 에지(Edge) | 길이 | 배치 인터페이스 | 필요 shoreline 추정 | 여유율 |
| :--- | :---: | :--- | :---: | :---: |
| North (상단) | 22 mm | 1× HBM4 (2048b PHY) + 관리/PCIe/NoC I/O | ~12 mm | 45% |
| South (하단) | 22 mm | 1× HBM4 (2048b PHY) + 테스트/클럭/전원 I/O | ~12 mm | 45% |
| West (좌측) | 26 mm | 2× HBF 스택 연결용 **UCIe-A x64 8모듈(G2) / 16모듈(G3)** | ~8.8 mm (G2) / ~17.6 mm (G3) | 66% / 32% |
| East (우측) | 26 mm | 2× HBF 스택 연결용 **UCIe-A x64 8모듈(G2) / 16모듈(G3)** | ~8.8 mm (G2) / ~17.6 mm (G3) | 66% / 32% |

> **검증 가정**: UCIe-A Advanced Package(25–38 µm micro-bump pitch) x64 64 GT/s 모듈 1개의 shoreline 폭을 약 `1.1 mm` 내외로 산정하면, Grade-3(32× x64)의 양측 합계 `17.6 mm/edge` 또한 `26 mm` 에지 내에 충분한 전력/열 격리 마진과 함께 배치 가능합니다. (단일 행 초과 시 2-row 다이 에지 배치 지원).
