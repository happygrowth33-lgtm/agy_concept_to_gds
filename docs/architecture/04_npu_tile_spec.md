# 04. 2nm GT2N NPU Compute Chiplet & Tile 스펙

이 문서는 **MiniMax-M4 / GLM-5.3** 추론 가속을 위한 **2nm GT2N (GAA Nanosheet + BPR/BSPDN)** **NPU Compute Chiplet**의 계층 구조와 단일 **`npu_tile`** 마이크로아키텍처를 정의합니다.

---

## 1. Chiplet 계층 구조 및 목표 성능

| 항목 | 아키텍처 타겟 (Full Chiplet) | M1/M2 구현 매크로 (축소 검증 단위) |
| :--- | :---: | :---: |
| 공정 노드 | **GT2N 2nm GAAFET Nanosheet + BSPDN** | ASAP7 7nm 검증 후 GT2N 2nm P&R |
| 클럭 주파수 | **1.8 GHz** (TT, 0.7V, 25°C) | STA 검증 목표 (매크로 제약에 따라 조정 가능) |
| 계층 구성 | **16 Clusters × 4 Tiles = 64 Tiles** | **1× `npu_tile`** (`SYSTOLIC_N = 8` 또는 `16`) |
| Systolic Array | Tile당 `64×64` FP8 / `64×128` FP4 MAC | 파라미터화 `SYSTOLIC_N × SYSTOLIC_N` |
| 집계 연산 성능 | **2.0 PFLOPS (FP8)** / **4.0 PFLOPS (FP4)** | 비율 검증 (Cycle-accurate) |
| On-Chip SRAM | **256 MB** (Tile당 4 MB) | 파라미터화 (소형 FakeRAM / RegFile 매크로) |
| 외부 인터페이스 | 16×~32× UCIe 4.0 x64 + 2× HBM4 (2048b) | 1× RDI 256b Master/Slave 포트 |
| 목표 다이 면적 | `22 mm × 26 mm = 572 mm²` (< 858 mm² 한도) | M2 실제 합성 면적 기반 스케일링 |

---

## 2. 단일 NPU Tile (`npu_tile`) 블록도

```mermaid
flowchart TB
    NOC["2D Mesh NoC / UCIe Bridge<br/>(AXI/RDI Flit Packetizer)"]
    CTRL["Tile Command Queue & Sequencer<br/>(Layer Pipeline FSM + Barrier)"]
    SRAM["Tile Local SRAM (4 MB Arch)<br/>Weight Double-Buffer · KV Scratchpad · Act"]
    SA["Mixed-Precision Systolic Array<br/>FP4 (E2M1 + 1D Scale) / FP8 (E4M3)<br/>→ FP32 Accumulator"]
    IDX["HW MSA2 Lookahead Indexer & Top-K<br/>score = max_h max_W <q^I, k_bar^I><br/>→ Emits HBF_KV_PREFETCH_BATCH"]
    VPU["Vector / SFU Pipeline<br/>RMSNorm · Partial RoPE (64/256)<br/>Online Softmax · SwiGLU · MoE Router"]
    DMA["Async DMA & Prefetch Engine<br/>(HBM4 Index Read · HBF Stream/KV Prefetch)"]

    NOC <--> CTRL
    NOC <--> DMA
    DMA <--> SRAM
    CTRL --> SA
    CTRL --> IDX
    CTRL --> VPU
    SRAM <--> SA
    SRAM <--> IDX
    SRAM <--> VPU
    IDX -->|"m=2 early prefetch addr"| DMA
```

---

## 3. 핵심 하드웨어 가속 유닛 상세

### 3.1 Mixed-Precision Systolic Array (`npu_systolic_array`)
MiniMax-M4의 QAT 정밀도 정책을 네이티브 지원합니다:
- **FP4 Mode (Routed MoE Experts)**: `E2M1` 4-bit 부동소수점 가중치/활성값, 16원소 1D 블록별 `UE8M0/FP8` 공유 스케일 팩터를 MAC 타일 출력단에서 Fused 역양자화(`dot16_fp4 * s_a * s_w`). 단일 FP8 슬롯에서 **2× 연산 밀도 및 2× 가중치 메모리 절감**.
- **FP8 Mode (Attention & Shared Expert)**: `E4M3` 8-bit 부동소수점 곱셈 → `FP32` 누산.
- **Weight Double-Buffering**: 현재 MoE Expert 연산 중에 다음 Expert 청크가 `HBF_EXPERT_STREAM_RD`를 통해 배경 버퍼에 적재되어 Compute-Memory Overlap(`~85%`) 달성.

### 3.2 Hardware MSA2 Lookahead Indexer & Top-K Unit (`npu_msa2_indexer`)
MiniMax-M4의 2-Layer Lookahead(`m=2`) 오프로딩을 **호스트 CPU 개입 없이** 하드웨어로 구동합니다:
1. 레이어 `n-2`의 Attention 완료 직후(`x'_{n-2}`), RMSNorm 후 `q^I` (16 heads × 128 dim, FP4 block-scaled)를 생성.
2. HBM4에서 레이어 `n`의 4× 압축된 `k_bar^I` 벡터를 스트리밍하여 `score(i, b) = max_{h≤16} max_{W⊆B_b} <q^I, k_bar^I> / sqrt(128)` 계산 (**지수함수 `exp()` 불필요**, 순수 내적 + Max Reduction).
3. Hardware Bitonic/Min-Heap **Top-K Selector**가 상위 `k = 128` 블록 ID(첫 블록 + 로컬 윈도우 항상 포함)를 추출.
4. On-chip/HBM4 Exact-LRU 태그 테이블을 조회한 뒤, **미스(Miss)된 4 KiB 블록 주소만** 묶어 최대 16개씩 **`HBF_KV_PREFETCH_BATCH` Flit (VC0)** 으로 HBF Base Logic Die에 즉시 송신.

### 3.3 Vector / SFU Pipeline (`npu_vector_sfu`)
- **RMSNorm** & **Per-head QK-Norm** (FP32 누산).
- **Partial RoPE**: 256차원 중 `d_R = 64` 채널에만 회전 변환 적용, `192` 채널 Value는 회전 없이 패스스루(M4 Rotary-free Value 지원 → 역회전 양자화 오차 제거).
- **Online Softmax**: `H_q=128, H_kv=1` MQA의 높은 산술 강도에 맞춘 타일드 Speculative Online Softmax.
- **SwiGLU Activation** (`silu(gate) * up`).
- **MoE Router**: Sigmoid 친화도 + Stateful Load-Balancing Bias(`s + b_e`) Top-K(`6/512`) 선택 및 정규화 가중치 출력.

### 3.4 Tile Control & Memory Map
- Command Queue는 Layer Descriptor(`layer_id, op_type, m/n/k, expert_mask, hbm_base, hbf_base, prefetch_flag`)를 받아 `DMA → Indexer → Systolic → Vector → Barrier` 순서를 자율 실행합니다.
- On-Chip SRAM(4 MB/tile) 파티션: `1.5 MB` Weight Double-Buffer + `1.5 MB` Activation/Output + `0.75 MB` KV Scratchpad + `0.25 MB` Index/Descriptor/Meta.
