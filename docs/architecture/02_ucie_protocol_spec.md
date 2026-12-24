# 02. UCIe 4.0 (`UCIe.mem`) 프로토콜 및 D2D 어댑터 스펙

이 문서는 **2nm NPU Compute Chiplet**과 **7nm SK hynix HBF Base Logic Die**를 연결하는 **UCIe 4.0 `UCIe.mem` (Advanced Package, UCIe-A)** 인터커넥트의 물리 파라미터, 256B Flit 포맷, HBF 확장 Opcode, 그리고 Milestone 1 RTL 구현용 RDI(Raw Die-to-Die Interface) 경계를 정의합니다.

---

## 1. 물리 및 링크 계층 파라미터 (UCIe-A 4.0)

| 파라미터 | 규격 값 | 비고 |
| :--- | :--- | :--- |
| 프로토콜 프로파일 | **UCIe 4.0 `UCIe.mem`** (Co-Optimized Profile 호환) | SoC ↔ Memory Logic Die 저지연 링크 |
| 패키징 유형 | **UCIe-A** (Advanced 2.5D Silicon Interposer) | 25–38 µm micro-bump pitch |
| Mainband 데이터 속도 | **64 GT/s / lane** (NRZ/PAM 옵션 추상화, 32 GT/s 폴백) | 단방향 x64 Raw = **512 GB/s** |
| 모듈 폭 | **x64 data lanes** (+ 4 redundant data lanes) | CKP/CKN/TRACK(+1 red), VALID(+1 red) |
| 실효 단방향 대역폭 | **~420–450 GB/s per x64 module** | Flit 헤더·CRC·ECC 프레이밍(효율 ~88%) 반영 |
| Sideband 링크 | **800 MT/s** (1 CLK + 1 DATA + 각 1 red) | 링크 트레이닝, 열/헬스 모니터링, 레지스터 접근 |
| TX 전압 / 에너지 효율 | `< 0.85 V` / **~0.35 pJ/bit** | HBM/NVMe 대비 초저전력 D2D 전송 |
| 왕복 지연 (D2D RTT) | **~50–100 ns** (Adapter + PHY 포함) | 4 KiB 전송 시 대역폭 대비 무시 가능 수준 |

> **SKU별 모듈 매핑**:
> - **Grade-2 (1.6 TB/s/stack)**: 스택당 **4× x64** (`4 × 450 = 1.8 TB/s` 실효 상한 → NAND 1.6 TB/s 완벽 수용)
> - **Grade-3 (3.0 TB/s/stack)**: 스택당 **8× x64** (`8 × 450 = 3.6 TB/s` 실효 상한 → NAND 3.0 TB/s 완벽 수용)

---

## 2. 256-Byte (2,048-bit) Flit 포맷

모든 Mainband 데이터 전송은 **256B 고정 Flit** 단위로 수행되며, **16 beats × 256B = 정확히 4,096B (4 KiB)** 가 되어 MiniMax-M4 MSA2 KV 블록 크기와 1:1 정렬됩니다.

```text
Bit:  [2047:2032] [2031:2016] [2015:2008] [2007:1992] [1991:1984] [1983:1976] [1975:1968] [1967:1952] [1951:32]          [31:0]
Field:   FLIT_HDR   RSVD/META     OPCODE      TXN_ID     SEQ_NUM     ACK_SEQ   CRDT_RTN     BEAT_INFO  PAYLOAD (240B)    CRC-32
Width:    16-bit      16-bit      8-bit       16-bit      8-bit       8-bit      8-bit       16-bit      1,920-bit       32-bit
```

| 필드 | 비트 폭 | 설명 |
| :--- | :---: | :--- |
| `FLIT_HDR` | 16b | Flit 타입 (`0x1`=Data, `0x2`=Ctrl/Credit, `0x3`=Retry/Ack, `0x4`=Idle/NOP), Virtual Channel(VC0=KV Prefetch, VC1=Expert Stream, VC2=KV Write, VC3=Mgmt) |
| `OPCODE` | 8b | `UCIe.mem` HBF 확장 명령 코드 (아래 표 참조) |
| `TXN_ID` | 16b | 미완료 트랜잭션 식별자 (NPU ↔ HBF 최대 65,536개 in-flight 지원) |
| `SEQ_NUM` / `ACK_SEQ` | 8b / 8b | Link-layer Retry Buffer 슬라이딩 윈도우 시퀀스 번호 |
| `CRDT_RTN` | 8b | VC별 수신 크레딧 반환 카운터 (Delta Encoding) |
| `BEAT_INFO` | 16b | `[15:8]` 총 비트 수(1~64), `[7:0]` 현재 비트 인덱스 (4 KiB = 16 beats / 17 beats header-packed) |
| `PAYLOAD` | 240B (1,920b) | 커맨드 디스크립터 또는 데이터 페이로드 (※ 데이터 전용 버스트 모드는 Flit 헤더 압축으로 256B당 256B 유효 데이터 스트림 가능; `sim`에서 기본 효율 `0.88` 반영) |
| `CRC-32` | 32b | IEEE 802.3 CRC-32C (Castagnoli) 에러 검출 |

---

## 3. Custom `UCIe.mem` HBF 확장 Opcode 정의

| Opcode | 이름 | 방향 | VC | 페이로드 / 동작 설명 |
| :---: | :--- | :---: | :---: | :--- |
| `0x00` | `HBF_NOP` | 양방향 | — | Idle / Keepalive / Credit-only piggyback |
| `0x10` | `HBF_KV_PREFETCH_BATCH` | NPU → HBF | **VC0** (최우선) | 1개 Flit에 **최대 16개의 4 KiB KV 블록 논리 주소**(각 8B: `session_id[15:0], layer_id[7:0], block_idx[23:0], flags[15:0]`)를 패킹. MSA2 2-layer lookahead 발생 시 즉시 발행. |
| `0x11` | `HBF_KV_DEMAND_RD` | NPU → HBF | **VC0** | Lookahead 미적용/미스 시 단일 4 KiB 긴급 읽기 (HBF Base Die 큐 최상단 승격) |
| `0x12` | `HBF_KV_APPEND_WR` | NPU → HBF | **VC2** | 생성 완료된 16-token (4 KiB) KV 블록을 pSLC Append-Only 로그에 비동기 기록 |
| `0x20` | `HBF_EXPERT_STREAM_RD` | NPU → HBF | **VC1** | MoE Router가 선택한 `expert_id` 및 `layer_id` 기반 **다중 플레인 스트라이핑 FP4 가중치 버스트** 읽기 요청 (수 MB 단위 연속 스트리밍) |
| `0x30` | `HBF_READ_RESP` | HBF → NPU | **VC0/VC1** | 4 KiB KV 블록 또는 FP4 Expert 청크 응답 데이터 비트 |
| `0x31` | `HBF_WR_CPL` | HBF → NPU | **VC2** | KV Append 쓰기 커밋 완료 응답 |
| `0x40` | `HBF_STATUS_CREDITS` | 양방향 | **VC3** | 온도, ECC 재시도 카운트, Bad-block 경고, 웨어 레벨링 텔레메트리 및 Flow Control 크레딧 동기화 |

> **VC 우선순위 정책**: `VC0 (KV Prefetch/Demand) > VC1 (Expert Stream) > VC2 (KV Append Write) > VC3 (Management)`.
> VC0가 대역폭 점유율 상한(예: 50%) 내에서 선점권(Preemption)을 가지므로, 대용량 MoE Expert 스트리밍 중에도 4 KiB KV 블록이 Head-of-Line Blocking 없이 즉각 NPU에 도착합니다.

---

## 4. D2D Adapter 상태 머신 및 RDI RTL 경계

### 4.1 Link State Machine (M1 RTL `ucie_d2d_adapter.sv`)
```mermaid
stateDiagram-v2
    [*] --> RESET
    RESET --> SB_INIT: Power Good
    SB_INIT --> MB_TRAIN: Sideband Param Exchange
    MB_TRAIN --> LINK_ACTIVE: Lane Deskew + CRC Lock
    LINK_ACTIVE --> RETRY_REPLAY: CRC Error / NACK
    RETRY_REPLAY --> LINK_ACTIVE: Replay Complete
    LINK_ACTIVE --> L1_LOWPWR: Idle Timeout
    L1_LOWPWR --> LINK_ACTIVE: SB Wakeup
    RETRY_REPLAY --> RESET: Max Retries Exceeded
```

### 4.2 RDI (Raw Die-to-Die Interface) 포트 계약
M1 RTL에서 `npu_tile`/`hbf_base_die`의 프로토콜 계층과 `ucie_d2d_adapter`를 분리하는 표준 신호군:
- `lp_irdy`, `lp_valid`, `lp_data[255:0]` (내부 직렬화 폭 파라미터화; 시뮬레이션은 256-bit/512-bit 버스, 아키텍처 1 Flit = 256B), `pl_trdy`
- `pl_valid`, `pl_data[255:0]`, `pl_error`
- `lp_state_req[3:0]`, `pl_state_sts[3:0]` (Active / L1 / L2 / LinkReset)
- `sb_tx_valid/ready/data[31:0]`, `sb_rx_valid/ready/data[31:0]` (Sideband 800 MT/s 추상화)
- **Retry Buffer**: 링크당 최소 `64 Flits (16 KB)` 송신 FIFO 보유 (CRC 에러 시 무손실 재전송).
