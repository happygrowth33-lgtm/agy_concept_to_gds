# 03. SK hynix 16-Hi HBF 스택 및 Base Logic Die 스펙

이 문서는 **SK hynix / SanDisk OCP HBF v1.0 (FMS 2026 발표)** 규격과 **SK hynix 321L(V9) / 375L(V10) 4D NAND CBA(Cell-bonded-on-Array)** 공정을 기반으로 한 **512 GB HBF 스택** 및 **7nm ASAP7 Base Logic Die**의 마이크로아키텍처를 정의합니다.

---

## 1. SK hynix 16-Hi HBF NAND 스택 파라미터

| 항목 | Dense Weight Zone (TLC/MLC) | High-Endurance KV Zone (pSLC) | 비고 |
| :--- | :---: | :---: | :--- |
| 스택 구성 | **16-Hi** × 32 GB (256 Gb) HBF Core Dies | 동일 다이 내 파티션/블록 풀 | 총 **512 GB / stack** (4스택 = 2,048 GB) |
| 파티션 용량 (스택당) | ~387 GB (~75%) | **125 GB (~25%)** | 4스택 기준: Weight 1.55 TB+ / KV **500 GB** |
| 독립 플레인(Plane) 수 | **16 planes / die × 16 dies = 256 planes/stack** | 동일 (4스택 = **1,024 planes**) | 동시 랜덤 리드 병렬성 핵심 |
| 페이지 / 읽기 단위 | **16 KiB** (순차 Cache-Read 파이프라이닝) | **4 KiB Sub-page** (MSA2 16-token 블록 정렬) | TSV 16채널 분산 스트라이핑 |
| 읽기 센싱 지연 (`tR`) | **`tR_weight = 20 µs`** (전용 빠른 WL 상승, APR/PDS 적용) | **`tR_4kb = 12 µs`** (pSLC 단일 레벨 센싱) | 일반 TLC 321L `tR=34 µs` 대비 대폭 단축 |
| 프로그램 / 쓰기 내구성 | ~3,000 P/E cycles (거의 Read-Only) | **50,000 P/E cycles** (pSLC) | Append-Only 로그 → **WAF ≈ 1.3** |
| 스택당 최대 대역폭 | Grade-2: **1.6 TB/s** / Grade-3: **3.0 TB/s** | 동일 (다중 플레인 집계) | 4스택: **6.4 / 12.0 TB/s** |
| 스택당 소비 전력 (Peak) | ~22 W (Read 활성 기준) | ~22 W | V10 375L 기준 전력 효율 2.5× 개선 반영 |

> **4 KiB 정렬의 중요성**: MiniMax-M4의 `MSA2` KV 블록(`16 tokens × 256 dims × 1 byte FP8`)은 정확히 **`4,096 B (4 KiB)`** 입니다. HBF Base Die가 각 블록을 서로 다른 플레인/다이에 분산 매핑하므로, 128개 블록 미스라도 1,024개 플레인(4스택) 내에서 **단 1회 `tR_4kb = 12 µs` 라운드**에 동시 센싱이 가능합니다.

---

## 2. HBF Base Logic Die (7nm ASAP7) 마이크로아키텍처

Base Logic Die는 16-Hi NAND 코어 다이 스택 바로 아래(약 `11 mm × 14 mm = 154 mm²` 이내 풋프린트)에 위치하며, **ASAP7 (7nm FinFET)** Open PDK로 RTL-to-GDSII를 수행합니다.

```mermaid
flowchart TB
    UCIE["UCIe 4.0 x64 Controller & D2D Adapter<br/>(VC0 KV / VC1 Expert / VC2 Write / VC3 Mgmt)"]
    COAL["MFlashKV Lookahead Coalescer<br/>& Priority Arbiter (VC0 > VC1 > VC2)"]
    SRAM["16 MB Base-Die SRAM Page Cache<br/>(Set-Associative, 4 KiB Line + Write Buffer)"]
    FTL["FTL-Lite & Wear-Leveling<br/>(Append-Only KV Ring + Weight Static Table)"]
    ECC["Pipelined BCH / LDPC-Lite ECC<br/>(4 KiB Codeword, ~150 ns Latency)"]
    SCHED["16-Channel TSV Multi-Plane Scheduler<br/>(256 Planes/Stack Bank Conflict Avoidance)"]
    NAND["16-Hi SK hynix HBF Core Dies<br/>(256 Concurrent Planes via Vertical TSVs)"]

    UCIE <--> COAL
    COAL <--> SRAM
    COAL <--> FTL
    SRAM <--> ECC
    FTL <--> SCHED
    ECC <--> SCHED
    SCHED <--> NAND
```

### 2.1 핵심 서브모듈 (M1 RTL 구현 대상)
1. **`hbf_ucie_endpoint`**: `02_ucie_protocol_spec.md`의 256B Flit 디코더/인코더 및 VC별 크레딧 버퍼.
2. **`hbf_lookahead_coalescer`**:
   - `HBF_KV_PREFETCH_BATCH` 패킷(최대 16개 주소)을 풀어 중복 주소를 제거(coalescing)하고, Base-Die 16 MB SRAM Page Cache 히트 여부를 1클럭 내 검사.
   - 미스된 주소만 `TSV Scheduler`의 VC0 최우선 큐로 즉시 푸시.
3. **`hbf_page_cache`**:
   - 16 MB SRAM (M2 ASAP7 합성 시 파라미터 축소 매크로, 예: 64 KB/128 KB FakeRAM으로 검증 후 면적 스케일링).
   - 최근 읽힌 4 KiB KV 블록과 Append 쓰기 중인 16 KiB 스트라이프를 임시 보관.
4. **`hbf_ftl_lite`**:
   - **Dense Weight Zone**: 가중치는 부팅 시 정적 매핑(Direct Linear/Interleaved Hash Table) → FTL 조회 오버헤드 0 ns, 다중 플레인 자동 스트라이핑.
   - **KV Zone**: Session/Layer/Block 논리 ID → 물리 `(die, plane, block, page)` Append-Only 순환 버퍼 + Bad-Block Remap Table.
5. **`hbf_ecc_engine`**:
   - 4 KiB 단위 파이프라이닝 BCH/LDPC-Lite 디코더 (정상 시 ~150 ns 지연, Read Retry 필요 시 플레인별 PLRR 오프셋 적용).
6. **`hbf_tsv_scheduler`**:
   - 16개 수직 TSV 채널 × 채널당 16개 플레인(= 256 플레인/스택) 독립 FSM 관리.
   - 동일 플레인 충돌 시 재정렬(out-of-order issue)로 헤드오브라인 블로킹 방지.

---

## 3. NAND 쓰기 내구성 (Endurance) 예산

- 4스택 pSLC KV Zone 총용량 = `500 GB`, `50,000 P/E cycles` → 총 쓰기 수명(`TBW`) = **`25,000 TB`**.
- MiniMax-M4 1토큰 생성 시 68레이어 전체 KV 쓰기량 = `68 × 256 B = 17,408 B (17 KiB / token)`.
- `WAF = 1.3` 기준, **지속 출력 `5,000 tok/s` (24×7 가동)** 에서도:
  - 일일 쓰기량 = `5,000 × 17,408 × 1.3 × 86,400 / 10^12 ≈ 9.78 TB/day`
  - 추정 수명 = `25,000 / 9.78 ≈ 7.01년` (TLC 3,000 P/E 직접 사용 시 WAF 2.5 기준 **0.22년**, WAF 1.3 가정 시 0.42년으로 조기 마모 → **pSLC KV 파티션 필수**).
- 정확한 수치 비교는 `sim/arch_model`의 `model_nand_endurance()` 결과 리포트를 기준으로 검증합니다.
