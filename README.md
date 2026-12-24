# OpenHBF-NPU (`agy_concept_to_gds`)

**Concept-to-GDS** 오픈소스 이기종 칩렛 프로젝트 — **2.74조 파라미터(66B Active) MiniMax-M4** 및 **GLM-5.3 (744B / 40B Active)** 수준의 초대형 Sparse MoE + 1M Context 모델을 단일 2.5D 패키지(SiP)에서 구동하기 위한 **SK hynix OCP HBF 16-Hi + UCIe 4.0 (`UCIe.mem`) + 2nm GT2N NPU Chiplet** 설계 저장소입니다.

---

## 패키지 아키텍처 개요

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

        HBF0 <-->|"UCIe 4.0 x64"| NPU
        HBF1 <-->|"UCIe 4.0 x64"| NPU
        HBM0 <-->|"HBM4 2048b"| NPU
        NPU <-->|"HBM4 2048b"| HBM1
        NPU <-->|"UCIe 4.0 x64"| HBF2
        NPU <-->|"UCIe 4.0 x64"| HBF3
    end
```

### 핵심 기술 조합
- **타겟 모델 (Primary)**: **MiniMax-M4** (arXiv:2612.11484, 2026-12) — 2.74T/66B MoE, 68L **MSA2** (`4 KiB` FP8 16-token KV blocks, **2-layer lookahead `m=2`**), **MFlashKV**, Native FP4/FP8 QAT, DSpark 5-layer Draft. (보조 벤치마크: **GLM-5.3** 744B/40B, MLA+DSA+IndexShare)
- **Tiered Memory**: `256 MB` NPU SRAM + `2× HBM4 (128 GB, 4.0 TB/s)` + `4× SK hynix OCP HBF 16-Hi (2,048 GB, 6.4–12.0 TB/s, 1,024 concurrent planes, pSLC KV Zone tR ≈ 12 µs)`
- **Chiplet Interconnect**: **UCIe 4.0 `UCIe.mem`** (UCIe-A 64 GT/s, x64 modules, 256B Flit, Custom HBF `HBF_KV_PREFETCH_BATCH` / `HBF_EXPERT_STREAM_RD` opcodes)
- **이기종 Open PDK 전략**:
  - **7nm FinFET (`ASAP7`)**: HBF Base Logic Die Signoff 및 NPU 파이프라인 우선 검증
  - **2nm GAAFET Nanosheet + BSPDN (`GT2N`, Georgia Tech ISCAS 2026)**: NPU Compute Tile 첨단 노드 구현
  - **2.5D Interposer (`ZeroASIC Interposer PDK` / KLayout)**: 패키지 어셈블리 GDSII 통합
  - *(참고: FreePDK3는 표준셀 라이브러리 부재, PROBE3.0은 상용 툴 기반이므로 오픈소스 RTL→GDS 경로에서 제외)*

---

## M0 베이스라인 시뮬레이션 주요 결과

전체 표와 스윕 데이터는 [m0_baseline_sim_report.md](docs/reports/m0_baseline_sim_report.md) 에서 확인할 수 있습니다.

| 지표 (MiniMax-M4, 1M Context, DSpark ON) | `SiP-v1-G2` (6.4 TB/s) | `SiP-v1-G3` (12.0 TB/s) | `NVMe-Ref` (PCIe Gen5) |
| :--- | :---: | :---: | :---: |
| 모델 파라미터 (검증값) | 2.723T / 67.26B Active | 2.723T / 67.26B Active | 2.723T / 67.26B Active |
| KV Block / 1M-Ctx KV 크기 | 4,096 B / 18.25 GB (17.00 GiB) | 4,096 B / 18.25 GB (17.00 GiB) | 4,096 B / 18.25 GB (17.00 GiB) |
| Batch=1 사용자 속도 (TPOT) | **190.2 tok/s** (5.26 ms) | **246.4 tok/s** (4.06 ms) | 3.0 tok/s (328.7 ms) |
| Batch=32 패키지 처리량 | **650.2 tok/s** (211.5 W) | **1,151.6 tok/s** (270.8 W) | 5.1 tok/s (166.8 W) |
| Batch=32 KV Stall / Max Fetch | **0.00 ms** / 12.6 µs | **0.00 ms** / 12.5 µs | 1.91 ms / 615.4 µs |
| 전력 효율 (Batch=32 / 64) | 3.07 / **4.67 tok/s/W** | 4.25 / **6.29 tok/s/W** | 0.03 / 0.05 tok/s/W |
| pSLC KV Zone 내구성 (5,000 tok/s) | **7.01 년** (50k P/E, WAF 1.3) | **7.01 년** | 0.22 년 (TLC Direct 기준) |
| 2nm NPU / 7nm HBF Base Die 면적 | **390.6 mm²** / 32.9 mm² | **400.8 mm²** / 38.4 mm² | 400.1 mm² / — |

> **M0 주요 설계 발견**: `Pure-HBF`(12 TB/s)는 Batch=1에서 37.9 GB Non-Routed FP8 가중치를 `2× HBM4`(4 TB/s)보다 빠르게 읽어 330.8 tok/s를 보이지만 **Weight/KV 파티션 오버플로(1,548.7 > 1,548 GB)** 및 **KV Stall 노출(0.13 ms)** 이 발생합니다. M1/M2에서는 Non-Routed 가중치의 HBM4+HBF 이중 스트라이핑 또는 4× HBM4 구성을 검토합니다.

---

## 참조 스펙 → 요구사항 → VCRM → Roofline 계보

| 단계 | 산출물 | 핵심 지표 |
| :--- | :--- | :--- |
| **1. Reference Spec Catalog** | [docs/references/SPEC_CATALOG.md](docs/references/SPEC_CATALOG.md) | Active **10개** (MiniMax-M4, MSA2, MFlashKV, GLM-5.3, OCP HBF, SK hynix V9/V10, UCIe 4.0, ASAP7, GT2N, Interposer) + Excluded Audit **2개** (FreePDK3, PROBE3.0) |
| **2. Requirement Extraction & VCRM** | [docs/VCRM.md](docs/VCRM.md) | **18 Requirements** · Spec Coverage **100.0%** · M0 정량 검증 **11/11 PASS** (Margin % + `A/S/I/T` 4-method matrix) |
| **3. Hierarchical Multi-Tier Roofline** | [m0_roofline_report.md](docs/reports/m0_roofline_report.md) · [m0_roofline_chart.svg](docs/reports/m0_roofline_chart.svg) | MSA2 Core OI **`403.83 FLOP/B`** (**3.65×** vs GLM `110.70`, `compute_bound` @ B=1) · SFU **`896 FLOP/exp`** · MoE Prefill 32K OI **`1349.27`** (`compute_bound`) |

![Hierarchical Multi-Tier Roofline](docs/reports/m0_roofline_chart.svg)

---

## 3-Tier Memory Architecture DSE (`HBM4 × SK hynix HBF × NVMe SSD`)

`290`개 조합 탐색 결과(엄격 제약 통과 `44`개, Pareto 2D `5`개)와 전체 아키타입/스트라이핑 비교는 [m1_memory_dse_report.md](docs/reports/m1_memory_dse_report.md) 및 [openhbf_sip_v2_optimal.json](configs/hardware/openhbf_sip_v2_optimal.json) · [openhbf_sip_v2_compact.json](configs/hardware/openhbf_sip_v2_compact.json) 에서 확인할 수 있습니다.

| 목적 / 프로필 | 최적 구성 | B=1 | B=32 | B=64 | Sys W | BOM ($) | tok/s/$k | tok/s/W | 1M Sessions |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Flagship Optimal (종합/가성비)** | `4HBM4+6HBF-G3+2SSD-Gen5+Stripe` (`SiP-v2-Opt`) | **677.7** | 1,728 | **2,629** | 428 W | **$12,895** | **203.9** | 6.14 | 917 |
| **Compact Shoreline-Safe (4× HBF)** | `4HBM4+4HBF-G3+2SSD-Gen5+Stripe` (`SiP-v2-Cmp`) | 504.7 | 1,203 | 1,864 | 327 W | $11,156 | 167.1 | 5.70 | 903 |
| **Massive Agent (64 TB L3 SSD)** | `4HBM4+6HBF-G3+4SSD-Gen6+Stripe` | 677.7 | 1,728 | 2,629 | 457 W | $17,095 | 153.8 | 5.75 | **3,547** |
| **Low-Cost ≤B=32 (최소 원가)** | `2HBM4+6HBF-G2+0SSD-None+Stripe` | 356.4 | 962 | OVF | 302 W | **$7,877** | 122.2 (B32) | — | 41 |

- **아키타입 대비**: `HBM4+SSD` (`8× HBM4 + 8× Gen6 SSD`, `$22,003`)는 B=64 **`34 tok/s`** 에 그쳐 Flagship 대비 약 **77× 느림**; `Pure-HBM` (`2× HBM4`)은 1-패키지 용량 불가; `Tier-3`가 Zero Stall(`0.00 ms`)과 초대용량(917~3,547 세션)에서 Pareto 지배.
- **`RISK-001` Dual-Striping 효과**: Non-Routed FP8 가중치를 HBM4+HBF에 이중 스트라이핑하면 동일 BOM으로 B=1 속도가 **`+33.4%` (`SiP-v2-Cmp`) / `+51.0%` (`SiP-v2-Opt`)** 상승합니다.
- **Cold-Burst & 클러스터 대비**: 최악 Cold-Burst B=64에서는 `4× Gen5 SSD`(`$14,295`) 이상에서 `0.0 ms` stall을 달성하며, `Jalapeño-Class 10-Chip` (`~$80,000`, `5.5 kW`) 대비 Flagship은 **약 6.2× BOM 절감 / 12.8× 전력 절감**입니다.

![3-Tier Memory DSE Pareto Frontier](docs/reports/m1_memory_dse_pareto.svg)

---

## v3 Realistic OCP HBF v0.7.0 Physics (`Read-Disturb × 6.5 pJ/bit × 80 W/stk × Zipf`)

현실 2026 NAND 물리 전제(**`6.5 pJ/bit` read**, **`40 pJ/bit` refresh**, **스택당 `80 W` 열 상한**, **Read-Disturb Refresh**, **Zipf `α=1.1` Hot-Expert HBM4 캐시**) 하에서의 60개 조합 탐색 결과(생존 `29`개, 비스로틀링 Cool `6`개)는 [m1_v3_realistic_hbf_report.md](docs/reports/m1_v3_realistic_hbf_report.md) 및 [openhbf_sip_v3_realistic.json](configs/hardware/openhbf_sip_v3_realistic.json) 에서 확인할 수 있습니다.

- **Progressive Physics Audit (`4HBM4+6HBF-G3+2SSD-Gen5+Stripe`, B=64 1M)**:
  - `A` Optimistic v2 → `2,628.7 tok/s`, `410.8 W`, `19.99 yr` (RD 미반영)
  - `B` TLC + RD (`whole_block`) → `1,363.6 tok/s`, `627.0 W` (`80.0 W/stk`, `0.47×`), **`0.00 yr`** (~1~2일 내 마모 붕괴)
  - `C` Full-SLC + RD (`whole_block`) → `1,422.0 tok/s`, `630.4 W` (`0.49×`), `4.64 yr` (< 5년 미달)
  - `D` Full-SLC + **HBFresh (`4.2×`)** → `1,423.6 tok/s`, `630.5 W` (`0.49×`), **`18.57 yr`**
  - `E` Full-SLC + HBFresh + **Zipf (`r=90 GB`)** → **`2,646.3 tok/s`**, `720.9 W` (`80.3 W/stk`, `0.54×`), **`17.60 yr`** (Hot Hit `64.6%`)

| 역할 | Config ID | B=1 | B=64 | Pkg W | W/stk (Thr) | 수명 | BOM ($) | tok/s/$k |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Flagship (`SiP-v3-Real`)** | `4HBM4+6HBF-G2+2SSD-Gen5+dual_slc+Stripe` | 528.0 | **2,609.3** | 717.7 W | 80.1 W (`0.99×`) | **17.85 yr** | **$11,637** | **224.2** |
| **Unthrottled Cool SKU** | `4HBM4+6HBF-G1+2SSD-Gen5+dual_slc+Stripe` | 478.7 | 1,444.2 | **442.9 W** | **46.9 W (NO)** | **32.43 yr** | $11,008 | 131.2 |
| **Compact (4× HBF)** | `4HBM4+4HBF-G2+2SSD-Gen5+weight_only_slc+Stripe` | 499.1 | 1,746.1 | 501.3 W | 80.1 W (`0.93×`) | 20.03 yr | $10,318 | 169.2 |

![v3 Realistic OCP HBF v0.7.0 Physics Audit & DSE](docs/reports/m1_v3_realistic_hbf_chart.svg)

---

## M1 RTL 진행 현황 (`WI-M1-01` 완료 · Verilator 5.020 `-Wall` Clean)

- **공통 프리미티브 (`rtl/common/`)**: `openhbf_pkg.sv`, `sync_fifo.sv` (FWFT), `crc32c_256b.sv` (Castagnoli), `prio_arbiter_4vc.sv` (`VC0>VC1>VC2>VC3`, burst cap 16), `fp4_fp8_mac.sv` (FP4 E2M1 / FP8 E4M3 + 4-bit block scale)
- **UCIe 4.0 `UCIe.mem` D2D Adapter (`rtl/ucie/ucie_d2d_adapter.sv`)**: 4-VC TX/RX FIFOs, 선점형 ACK/NAK/Credit 주입, CRC-32C TX/RX, 64-entry Retry/Replay 버퍼, 6-state Link FSM (`RESET → SB_INIT → MB_TRAIN → LINK_ACTIVE ↔ RETRY_REPLAY / L1_LOWPWR`)
- **검증 (`verif/Makefile`)**:
  - `tb_ucie_d2d_adapter.cpp`: **6/6 PASS** (FSM Training, Strict VC Priority, 16-beat 4 KiB KV Burst, CRC-32C Single-Bit-Flip Lossless Retry/Replay `tx=85, rx=85, crc_err=1, replays=1`, Credit Flow Control Zero-HoL, L1 Low-Power + Sideband Wakeup)
  - `tb_fp4_fp8_mac.cpp`: **81,986/81,986** 전수 검증 PASS (FP4/FP8 × E4M3, 누적 및 포화)

---

## 디렉터리 구조

```text
.
├── .github/workflows/ci.yml      # 시뮬레이터(v1/v2/v3) + Ontology/VCRM 4-file 드리프트 + Verilator RTL CI
├── configs/
│   ├── models/                   # minimax_m4.json, glm_5_3.json
│   └── hardware/                 # openhbf_sip_v1_*.json, openhbf_sip_v2_*.json, openhbf_sip_v3_realistic.json, nvme_ssd_offload_ref.json
├── docs/
│   ├── ROADMAP.md                # M0 → M3 단계별 개발 로드맵
│   ├── TRACKER.md                # [자동 생성] Palantir-style Ontology 진행 현황 보드
│   ├── VCRM.md                   # [자동 생성] Verification Cross-Reference Matrix (A/S/I/T + Margin %)
│   ├── references/
│   │   └── SPEC_CATALOG.md       # [자동 생성] 참조 스펙 카탈로그 (Active 11 + Excluded 2)
│   ├── architecture/             # 01_system ~ 05_pdk_and_gds_strategy 스펙 문서
│   └── reports/                  # M0 시뮬레이션, Roofline, v2 DSE & v3 Realistic Physics 리포트 (MD/JSON/SVG)
├── ontology/
│   ├── schema.json               # v1.1.0: 10 Object Types · 12 Link Types · 4 Kinetic Actions
│   ├── data/                     # ReferenceSpecs(13), Milestones, Requirements(18), Chiplets, Blocks, Interfaces, WorkItems, Gates, Artifacts, ADR/Risks, Links
│   ├── vcrm.py                   # 라이브 M0/Roofline 지표 기반 VCRM 마진 & A/S/I/T 평가기
│   ├── engine.py                 # 그래프/DAG/스펙 커버리지/VCRM 검증, Rollup, Critical Path, Kinetic Action CLI
│   ├── render.py                 # 결정론적 TRACKER/SPEC_CATALOG/VCRM/snapshot.json 생성기
│   ├── sync_github.py            # GitHub Milestones / Labels / Issues 멱등(idempotent) 동기화 (verified 자동 Close)
│   └── tests/                    # Ontology · ReferenceSpec · VCRM unittest (9/9)
├── sim/arch_model/               # 순수 Python 3.12 표준 라이브러리 시뮬레이터, Roofline, v2 DSE & v3 Realistic Physics (19/19)
├── rtl/
│   ├── common/                   # openhbf_pkg, sync_fifo, crc32c_256b, prio_arbiter_4vc, fp4_fp8_mac
│   └── ucie/                     # ucie_d2d_adapter.sv (WI-M1-01 완료)
├── verif/                        # Makefile + Verilator C++ 테스트벤치 (tb_ucie_d2d_adapter, tb_fp4_fp8_mac)
└── phys/                         # [M2 예정] OpenROAD (ASAP7, GT2N) + 2.5D Interposer GDS
```

---

## Palantir-Style Ontology 진척 관리

단순 체크리스트 대신 **Semantic Layer(10 Object Types · 12 Typed Links) + Kinetic Layer(가드레일 Action) + Operational Board / VCRM / Spec Catalog** 구조로 Concept-to-GDS 전체 추적성을 관리합니다.

- **진행 현황 보드**: [docs/TRACKER.md](docs/TRACKER.md) · **VCRM**: [docs/VCRM.md](docs/VCRM.md) · **Spec Catalog**: [docs/references/SPEC_CATALOG.md](docs/references/SPEC_CATALOG.md) (CI에서 4-file 드리프트 자동 검증)
- **GitHub 추적**: [Milestones](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/milestones) & [Issues](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues) (`#1` `WI-M1-01` & `#6` `WI-M1-06` Closed; `#2` `WI-M1-02` & `#3` `WI-M1-03` Ready)
- **주요 명령어**:
  ```bash
  # Ontology 무결성·Spec 커버리지·VCRM 마진·M0 지표 검증 및 KPI 요약
  python3 -m ontology.engine --validate --summary

  # docs/TRACKER.md, SPEC_CATALOG.md, VCRM.md, ontology/snapshot.json 결정론적 재생성
  python3 -m ontology.render \
    --out-md docs/TRACKER.md \
    --out-specs docs/references/SPEC_CATALOG.md \
    --out-vcrm docs/VCRM.md \
    --out-snapshot ontology/snapshot.json

  # GitHub Milestones / Labels / Issues 멱등 동기화 (미리보기 / 반영 + verified 이슈 자동 close)
  python3 -m ontology.sync_github --dry-run
  python3 -m ontology.sync_github --apply

  # Kinetic Action 예시 (의존성/게이트 가드레일 통과 시에만 상태 전환)
  python3 -m ontology.engine --action transition --id WI-M1-02 --status in_progress --note "start HBF base die RTL" --save
  ```

---

## 빠른 실행 (외부 pip 의존성 없음)

```bash
# 전체 단위 테스트 실행 (시뮬레이터 + Roofline + DSE + v3 Physics 19/19, Ontology + VCRM 9/9)
python3 -m unittest discover -s sim/arch_model/tests -v
python3 -m unittest discover -s ontology/tests -v

# Verilator -Wall Lint 및 M1 RTL 시뮬레이션 (UCIe 4.0 D2D Adapter + FP4/FP8 MAC)
make -C verif clean lint sim_ucie sim_mac

# 전체 M0 벤치마크 스위트 및 리포트 생성
python3 -m sim.arch_model.run_sim --suite \
  --out-md docs/reports/m0_baseline_sim_report.md \
  --out-json docs/reports/m0_baseline_sim_report.json

# 계층형 다중 티어 Roofline 분석 및 Log-Log SVG 차트 생성
python3 -m sim.arch_model.roofline \
  --out-md docs/reports/m0_roofline_report.md \
  --out-json docs/reports/m0_roofline_report.json \
  --out-svg docs/reports/m0_roofline_chart.svg

# 3-Tier 메모리 조합(HBM4 x HBF x SSD) v2 DSE 탐색 및 Pareto 리포트/SVG 생성
python3 -m sim.arch_model.dse \
  --out-md docs/reports/m1_memory_dse_report.md \
  --out-json docs/reports/m1_memory_dse_report.json \
  --out-svg docs/reports/m1_memory_dse_pareto.svg

# v3 Realistic OCP HBF v0.7.0 물리 감사 & DSE 탐색 (리포트/SVG/Config 생성)
python3 -m sim.arch_model.dse_v3_physics \
  --write-config configs/hardware/openhbf_sip_v3_realistic.json

# 단일 구성 시뮬레이션 예시 (MiniMax-M4, SiP-v3-Real, Batch=64, 1M Context)
python3 -m sim.arch_model.run_sim \
  --model configs/models/minimax_m4.json \
  --hw configs/hardware/openhbf_sip_v3_realistic.json \
  --batch 64 --context 1048576
```

---

## 마일스톤 현황

- [x] **M0**: 아키텍처 스펙, MiniMax-M4/GLM-5.3 + SK hynix HBF/UCIe/PPA 시뮬레이터, GitHub CI 구축
- [ ] **M1** *(진행 중)*: `WI-M1-01` (`rtl/common/`, `ucie_d2d_adapter.sv`, Verilator) & `WI-M1-06` (v2/v3 DSE) 완료 · 다음: `WI-M1-02` (`hbf_base_die`) / `WI-M1-03` (`npu_tile`)
- [ ] **M2**: ASAP7 (7nm) + GT2N (2nm GAA/BSPDN) OpenROAD RTL-to-GDSII & 2.5D Interposer GDS 어셈블리
- [ ] **M3**: STA/Power/IR Signoff 역피드백 및 최종 릴리스 아티팩트 배포

## 라이선스

[Apache License 2.0](LICENSE)
