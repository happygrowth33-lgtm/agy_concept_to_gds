# OpenHBF-NPU Concept-to-GDS Ontology Progress Board

> 자동 생성 파일입니다 (`python3 -m ontology.render`). 직접 수정하지 말고 `ontology/data/*.json` 또는 Kinetic Action (`ontology.engine --action`) 을 통해 갱신하세요.
> 연계 뷰: [Reference Spec Catalog](references/SPEC_CATALOG.md) · [Verification Cross-Reference Matrix (VCRM)](VCRM.md) · [Roofline Report](reports/m0_roofline_report.md) ([SVG](reports/m0_roofline_chart.svg))

## 1. Program KPI Summary

| 지표 | 현황 | 비고 |
| :--- | :---: | :--- |
| **전체 진척도 (WorkItems)** | **8 / 18 (44.4%)** | `[####------]` |
| **참조 스펙 (ReferenceSpecs)** | **16 active / 2 excluded** | [SPEC_CATALOG.md](references/SPEC_CATALOG.md) |
| **요구사항 / VCRM (M0)** | **17 / 17 PASS** (28 total, 11 pending) | Spec Coverage **100.0%** · [VCRM.md](VCRM.md) |
| **검증 게이트 (Gates)** | **5 / 10** | CI 자동 검증 연동 |
| **활성 리스크 / ADR** | **3 open** (high:1, medium:1, low:1) / 6 ADRs | `decisions_risks.json` |
| **Ontology 그래프 규모** | **149 Objects / 334 Links** | 10 Types · 12 Link Types · 4 Actions |
| **즉시 착수 가능 (Ready Queue)** | **2 items** | `WI-M1-02`, `WI-M1-03` |
| **Live M0 기준치 (MiniMax-M4)** | **2.723T / 67.26B** | G2 b32 `650.2 tok/s` · Stall `0.0 ms` · pSLC `7.01 yrs` · NPU `400.8 mm2` |
| **Roofline 핵심 지표** | **MSA2 OI `403.83`** (3.65× GLM) | MoE Prefill 32K OI `1349.3` · SFU `896 FLOP/exp` · [Roofline](reports/m0_roofline_report.md) |

## 2. Palantir-Style Ontology Metamodel & Critical Path DAG

```mermaid
flowchart LR
    REF["ReferenceSpec<br/>(REF-*)"]
    MS["ProgramMilestone<br/>(MS-M0..M3)"]
    WI["WorkItem<br/>(WI-*)"]
    REQ["Requirement<br/>(REQ-*)"]
    GATE["VerificationGate<br/>(GATE-*)"]
    CHIP["Chiplet<br/>(CHIP-*)"]
    BLK["HardwareBlock<br/>(BLK-*)"]
    IFC["InterfaceContract<br/>(IFC-*)"]
    ART["Artifact<br/>(ART-*)"]
    DR["DecisionOrRisk<br/>(ADR/RISK-*)"]
    REQ -->|derived_from| REF
    IFC -->|derived_from| REF
    DR -->|derived_from| REF
    WI -->|belongs_to| MS
    WI -->|implements| REQ
    WI -->|targets| CHIP
    WI -->|targets| BLK
    WI -->|produces| ART
    WI -->|verified_by| GATE
    REQ -->|verified_by| GATE
    BLK -->|part_of| CHIP
    CHIP -->|connects_via| IFC
    BLK -->|governed_by| IFC
    DR -->|impacts| CHIP
    DR -->|impacts| REQ
```

### M1-M3 WorkItem Dependency DAG

```mermaid
flowchart TD
    WI_M1_01["WI-M1-01 [verified]"]
    WI_M1_02["**WI-M1-02 [ready]**"]
    WI_M1_03["WI-M1-03 [ready]"]
    WI_M1_04["**WI-M1-04 [planned]**"]
    WI_M1_05["WI-M1-05 [planned]"]
    WI_M1_06["WI-M1-06 [verified]"]
    WI_M2_01["WI-M2-01 [planned]"]
    WI_M2_02["**WI-M2-02 [planned]**"]
    WI_M2_03["**WI-M2-03 [planned]**"]
    WI_M2_04["**WI-M2-04 [planned]**"]
    WI_M3_01["**WI-M3-01 [planned]**"]
    WI_M3_02["**WI-M3-02 [planned]**"]
    WI_M1_01 --> WI_M1_02
    WI_M1_01 --> WI_M1_03
    WI_M1_02 --> WI_M1_04
    WI_M1_03 --> WI_M1_04
    WI_M1_04 --> WI_M1_05
    WI_M1_04 --> WI_M2_01
    WI_M1_04 --> WI_M2_02
    WI_M2_02 --> WI_M2_03
    WI_M2_01 --> WI_M2_04
    WI_M2_03 --> WI_M2_04
    WI_M1_06 --> WI_M3_01
    WI_M2_04 --> WI_M3_01
    WI_M1_05 --> WI_M3_02
    WI_M3_01 --> WI_M3_02
```

## 3. Milestone Progress (M0 -> M3)

| Milestone | 상태 | 진척도 | 진행 막대 | Verified / Ready / WIP / Planned | GitHub Milestone |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **M0: Architecture Spec & HBF/PPA Simulator** | `completed` | 100.0% | `[##########]` | 6 / 0 / 0 / 0 | [#1](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/milestone/1) |
| **M1: Parameterized SV RTL & Verilator Co-Sim** | `in_progress` | 33.3% | `[###-------]` | 2 / 2 / 0 / 2 | [#2](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/milestone/2) |
| **M2: Multi-PDK OpenROAD GDSII (ASAP7 + GT2N + Interposer)** | `planned` | 0.0% | `[----------]` | 0 / 0 / 0 / 4 | [#3](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/milestone/3) |
| **M3: STA/Power Signoff & v1.0 Release** | `planned` | 0.0% | `[----------]` | 0 / 0 / 0 / 2 | [#4](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/milestone/4) |

## 4. Next Up: Ready-to-Execute Queue & Critical Path

- **Critical Path (7 steps)**: `WI-M1-02` -> `WI-M1-04` -> `WI-M2-02` -> `WI-M2-03` -> `WI-M2-04` -> `WI-M3-01` -> `WI-M3-02`

| WorkItem | Priority | Milestone | Domain | Title | Dependencies | GitHub |
| :--- | :---: | :---: | :---: | :--- | :--- | :---: |
| `WI-M1-02` | **P0** | `MS-M1` | `hbf_ctrl` | Implement 7nm HBF Base Logic Die RTL & SK hynix 16-Hi Behavioral NAND | `WI-M1-01` | [#2](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/2) |
| `WI-M1-03` | **P0** | `MS-M1` | `npu_compute` | Implement Parameterized 2nm NPU Tile RTL (FP4/FP8 SA, Indexer, SFU) | `WI-M1-01` | [#3](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/3) |

## 5. Full WorkItem Register

### M0: Architecture Spec & HBF/PPA Simulator

| ID | Prio | Status | Title | Reqs | Gates | Deps | GitHub |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| `WI-M0-01` | P0 | `verified` | Freeze OpenHBF-NPU System, UCIe 4.0, HBF, NPU & Multi-PDK Specs | `REQ-MOD-001, REQ-UCI-002` | `GATE-M0-ONTOLOGY` | `-` | - |
| `WI-M0-02` | P0 | `verified` | Define MiniMax-M4, GLM-5.3 & Hardware SKU JSON Configs | `REQ-HBF-001, REQ-MOD-001, REQ-MOD-002` | `GATE-M0-SIM-UNIT` | `WI-M0-01` | - |
| `WI-M0-03` | P0 | `verified` | Implement Pure-Python HBF/UCIe/Endurance/PPA Simulator & Tests | `REQ-END-001, REQ-LAT-001, REQ-MEM-001, REQ-PPA-001, REQ-ROOF-001, REQ-ROOF-002, REQ-ROOF-003` | `GATE-M0-SIM-UNIT` | `WI-M0-02` | - |
| `WI-M0-04` | P0 | `verified` | Generate M0 Baseline Report & Enable GitHub Actions CI | `REQ-LAT-001` | `GATE-M0-ROOFLINE, GATE-M0-SIM-SUITE` | `WI-M0-03` | - |
| `WI-M0-05` | P0 | `verified` | Implement Palantir-Style Concept-to-GDS Ontology Engine & Board | `-` | `GATE-M0-ONTOLOGY` | `WI-M0-04` | - |
| `WI-M0-06` | P1 | `verified` | Sync M0-M3 Milestones & M1-M3 WorkItems to GitHub Issues | `-` | `GATE-M0-ONTOLOGY` | `WI-M0-05` | - |

### M1: Parameterized SV RTL & Verilator Co-Sim

| ID | Prio | Status | Title | Reqs | Gates | Deps | GitHub |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| `WI-M1-01` | P0 | `verified` | Implement Common SV Primitives & UCIe 4.0 D2D Adapter RTL | `REQ-UCI-001` | `GATE-M1-RTL-LINT` | `WI-M0-01` | [#1](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/1) |
| `WI-M1-02` | P0 | `ready` | Implement 7nm HBF Base Logic Die RTL & SK hynix 16-Hi Behavioral NAND | `REQ-END-001, REQ-END-002, REQ-HBF-001, REQ-HBF-002, REQ-HBF-003, REQ-HBF-004, REQ-LAT-001, REQ-PWR-001, REQ-PWR-002` | `GATE-M1-RTL-LINT` | `WI-M1-01` | [#2](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/2) |
| `WI-M1-03` | P0 | `ready` | Implement Parameterized 2nm NPU Tile RTL (FP4/FP8 SA, Indexer, SFU) | `REQ-MOD-001, REQ-MOD-003, REQ-NPU-001` | `GATE-M1-RTL-LINT` | `WI-M1-01` | [#3](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/3) |
| `WI-M1-04` | P0 | `planned` | Build Verilator + Python Golden Chiplet Co-Sim Harness | `REQ-MOD-003, REQ-RTL-001` | `GATE-M1-COSIM` | `WI-M1-02, WI-M1-03` | [#4](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/4) |
| `WI-M1-05` | P1 | `planned` | Enable Verilator Lint & Co-Sim Regression in GitHub Actions CI | `-` | `GATE-M1-COSIM` | `WI-M1-04` | [#5](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/5) |
| `WI-M1-06` | P1 | `verified` | Evaluate Dual-Striped Non-Routed Weights & 4x HBM4 Option in Sim | `REQ-END-002, REQ-MEM-001, REQ-MEM-002, REQ-MEM-003, REQ-MEM-004, REQ-PWR-001, REQ-PWR-002` | `GATE-M0-SIM-SUITE` | `WI-M0-04` | [#6](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/6) |

### M2: Multi-PDK OpenROAD GDSII (ASAP7 + GT2N + Interposer)

| ID | Prio | Status | Title | Reqs | Gates | Deps | GitHub |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| `WI-M2-01` | P0 | `planned` | Harden HBF Base Logic Die Macro on ASAP7 (7nm FinFET) + KLayout DRC | `REQ-GDS-001, REQ-PHY-001` | `GATE-M2-ASAP7-GDS` | `WI-M1-04` | [#7](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/7) |
| `WI-M2-02` | P1 | `planned` | Validate NPU Tile Macro End-to-End Flow on ASAP7 (7nm FinFET) | `REQ-GDS-001` | `GATE-M2-ASAP7-GDS` | `WI-M1-04` | [#8](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/8) |
| `WI-M2-03` | P0 | `planned` | Harden NPU Tile Macro on GT2N (2nm GAAFET Nanosheet + BSPDN) | `REQ-GDS-002` | `GATE-M2-GT2N-GDS` | `WI-M2-02` | [#9](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/9) |
| `WI-M2-04` | P0 | `planned` | Assemble 2.5D Silicon Interposer SiP GDSII & Visual Floorplan PNG | `REQ-PKG-001` | `GATE-M2-INTERPOSER` | `WI-M2-01, WI-M2-03` | [#10](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/10) |

### M3: STA/Power Signoff & v1.0 Release

| ID | Prio | Status | Title | Reqs | Gates | Deps | GitHub |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| `WI-M3-01` | P0 | `planned` | Back-Annotate ASAP7/GT2N Physical PPA into sim/arch_model | `REQ-PPA-001` | `GATE-M3-SIGNOFF` | `WI-M1-06, WI-M2-04` | [#11](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/11) |
| `WI-M3-02` | P0 | `planned` | Close Timing/Power Signoff Reports & Publish v1.0 Release Bundle | `REQ-PKG-001` | `GATE-M3-SIGNOFF` | `WI-M1-05, WI-M3-01` | [#12](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/issues/12) |

## 6. Chiplet & HardwareBlock 6-Stage Readiness Matrix

| Chiplet | Block ID | Block Name | Spec | RTL | Verif | ASAP7 7nm | GT2N 2nm | Signoff |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `CHIP-HBF-BASE-7NM` | `BLK-HBF-CACHE` | Base-Die SRAM Page Cache (16 MB Arch) | DONE | TODO | TODO | TODO | N/A | TODO |
| `CHIP-HBF-BASE-7NM` | `BLK-HBF-COAL` | MFlashKV Lookahead Prefetch Coalescer | DONE | TODO | TODO | TODO | N/A | TODO |
| `CHIP-HBF-BASE-7NM` | `BLK-HBF-ECC` | Pipelined BCH/LDPC-Lite ECC Engine (4 KiB) | DONE | TODO | TODO | TODO | N/A | TODO |
| `CHIP-HBF-BASE-7NM` | `BLK-HBF-SCHED` | 16-Channel TSV Multi-Plane Scheduler & FTL-Lite | DONE | TODO | TODO | TODO | N/A | TODO |
| `CHIP-HBF-BASE-7NM` | `BLK-UCIE-EP` | HBF UCIe 4.0 Endpoint & VC Demux | DONE | WIP | TODO | TODO | N/A | TODO |
| `CHIP-INTERPOSER-2P5D` | `BLK-INT-BUMP` | 2.5D Interposer UCIe-A Micro-Bump & D2D Channels | DONE | N/A | N/A | N/A | N/A | TODO |
| `CHIP-NPU-2NM` | `BLK-NPU-DMA` | Async DMA, Scratchpad SRAM & NoC Bridge | DONE | TODO | TODO | TODO | TODO | TODO |
| `CHIP-NPU-2NM` | `BLK-NPU-IDX` | HW MSA2 Lookahead Indexer & Top-K | DONE | TODO | TODO | TODO | TODO | TODO |
| `CHIP-NPU-2NM` | `BLK-NPU-SA` | Mixed-Precision FP4/FP8 Systolic Array | DONE | TODO | TODO | TODO | TODO | TODO |
| `CHIP-NPU-2NM` | `BLK-NPU-VPU` | Vector / SFU (RMSNorm, Partial RoPE, Softmax, SwiGLU, Router) | DONE | TODO | TODO | TODO | TODO | TODO |
| `CHIP-NPU-2NM` | `BLK-UCIE-ADAPT` | UCIe 4.0 D2D Adapter (256B Flit, Retry, Credit FSM) | DONE | DONE | DONE | TODO | TODO | TODO |

## 7. Requirement Traceability Matrix (RTM — Full VCRM: [docs/VCRM.md](VCRM.md))

| Req ID | Source Spec | Category | Verdict (Margin) | Target | Live M0 Measured | Implementing | Gate |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `REQ-END-001` | `REF-SKH-NAND` | Reliability | `PASS` (+133.7%) | >= 3.0 years lifetime (50k P/E, WAF 1.3, 500 GB pSLC) | 7.01 yrs pSLC (vs 0.22 yrs TLC direct) | `BLK-HBF-SCHED, WI-M0-03, WI-M1-02` | `GATE-M0-SIM-UNIT` |
| `REQ-END-002` | `REF-HBFRESH` | Reliability | `PASS` (+257.0%) | >= 5.0 years realistic lifetime at B=64 1M (Full-SLC 100k P/E + HBFresh 4.2x vs TLC 0.00 yr) | 17.85 yrs SiP-v3-Real (vs TLC 0.00 yr, SLC WB 4.64 yr) | `BLK-HBF-SCHED, WI-M1-02, WI-M1-06` | `GATE-M0-SIM-UNIT` |
| `REQ-GDS-001` | `REF-PDK-ASAP7` | Physical | `PENDING` (-) | ORFS Synthesize->CTS->Route complete + KLayout asap7.lydrc report | - | `WI-M2-01, WI-M2-02` | `GATE-M2-ASAP7-GDS` |
| `REQ-GDS-002` | `REF-PDK-GT2N` | Physical | `PENDING` (-) | OpenROAD/LambdaPDK GT2N M0-M13 + BM1-BM4 flow complete | - | `WI-M2-03` | `GATE-M2-GT2N-GDS` |
| `REQ-HBF-001` | `REF-OCP-HBF` | Memory | `PASS` (0.0%) | G2 >= 6.4 TB/s & G3 >= 12.0 TB/s aggregate sustained BW (4 stacks) | G2 6.4 TB/s, G3 12.0 TB/s (4x 512 GB, 1024 planes) | `WI-M0-02, WI-M1-02` | `GATE-M0-SIM-SUITE` |
| `REQ-HBF-002` | `REF-OCP-HBF` | Protocol | `PENDING` (-) | 64 B-4 KiB no-crossing read, 4 KiB seq write w/ Page-0 auto-erase, MAXPEC/AVGPEC CSR, Table 12/13 error codes | - | `BLK-HBF-SCHED, WI-M1-02` | `GATE-M1-COSIM` |
| `REQ-HBF-003` | `REF-HBFOUND` | RTL/Scheduling | `PENDING` (-) | Per-bank retained-WL/block state tracking + cohort-gated DALS reorder across 16 ch x 16 banks in hbf_tsv_scheduler | - | `BLK-HBF-COAL, BLK-HBF-SCHED, WI-M1-02` | `GATE-M1-COSIM` |
| `REQ-HBF-004` | `REF-HBF-DES` | RTL/QoS | `PENDING` (-) | VC0 KV read preempts VC2/refresh program via Program Suspend with bounded max-suspend write-progress guarantee | - | `BLK-HBF-CACHE, BLK-HBF-SCHED, WI-M1-02` | `GATE-M1-COSIM` |
| `REQ-LAT-001` | `REF-MFLASHKV` | Performance | `PASS` (+100.0%) | KV stall <= 0.05 ms at Batch=32, 1M ctx on HBF pSLC tR=12 us | G2/G3: 0.00 ms / 0.00 ms (vs NVMe-Ref 1.91 ms) | `BLK-HBF-COAL, BLK-NPU-IDX, WI-M0-03, WI-M0-04, WI-M1-02` | `GATE-M0-SIM-SUITE` |
| `REQ-MEM-001` | `REF-OCP-HBF` | Memory | `PASS` (+100.0%) | Batch=16 fits HBM4 (<=128 GB), Weight Zone (<=1548 GB), KV Zone (<=500 GB) | Batch=16 PASS (HBM 68.5/128 GB, HBF Wt 1509.3/1548 GB, KV 283.5/500 GB); Batch=32 KV overflow | `WI-M0-03, WI-M1-06` | `GATE-M0-SIM-UNIT` |
| `REQ-MEM-002` | `REF-JEDEC-HBM4` | Memory | `PASS` (+70.0%) | Dual-striping B=1 gain >= 30% on 4x HBM4 (256 GB) + 6x HBF; SiP-v3-Real B=1 >= 500 tok/s | +51.0% B=1 (448.9 -> 677.7 tok/s); SiP-v3-Real B=1 528.0 tok/s | `WI-M1-06` | `GATE-M0-SIM-SUITE` |
| `REQ-MEM-003` | `REF-PCIE-NVME` | Memory | `PASS` (+83.4%) | >= 500 resident 1M-ctx sessions via L3 NVMe SSD spill; B=64 stall <= 0.05 ms; reticle <= 4.0x | 917 sessions @ 2x Gen5 SSD (3547 @ 4x Gen6); B=64 stall 0.00 ms, reticle 3.54-3.57x | `WI-M1-06` | `GATE-M0-SIM-SUITE` |
| `REQ-MEM-004` | `REF-HBF-SUCKS` | Performance | `PASS` (+30.5%) | SiP-v3-Real B=64 >= 2,000 tok/s with Zipf (alpha=1.1, r=90 GB) hot-expert hit >= 50% & 0.00 ms stall | 2609.3 tok/s (B=64), hot hit 64.6%, $11,637 (224.2 tok/s/$k) | `WI-M1-06` | `GATE-M0-SIM-UNIT` |
| `REQ-MOD-001` | `REF-MINIMAX-M4` | Model | `PASS` (+1.6%) | Total 2.68-2.78T, Active 64-68B, KV block = 4096 B, 1M KV = 17.0 GiB | 2.723T / 67.26B, 4096 B block, 17.00 GiB @ 1M | `WI-M0-01, WI-M0-02, WI-M1-03` | `GATE-M0-SIM-UNIT` |
| `REQ-MOD-002` | `REF-GLM-5-3` | Model | `PASS` (+3.4%) | Total 0.72-0.77T, Active 38-43B | 0.745T / 40.50B | `WI-M0-02` | `GATE-M0-SIM-UNIT` |
| `REQ-MOD-003` | `REF-MINIMAX-M4` | Model | `PENDING` (-) | FP4 E2M1 + 16-elem shared scale & FP8 E4M3 MAC match Python golden | - | `BLK-NPU-SA, WI-M1-03, WI-M1-04` | `GATE-M1-COSIM` |
| `REQ-NPU-001` | `REF-MSA2` | RTL/Compute | `PENDING` (-) | Parameterized npu_tile_top (SYSTOLIC_N=8): HW m=2 Indexer (no exp), Top-K, Partial RoPE, Online Softmax, SwiGLU, Router | - | `BLK-NPU-DMA, BLK-NPU-IDX, BLK-NPU-VPU, WI-M1-03` | `GATE-M1-COSIM` |
| `REQ-PHY-001` | `REF-PDK-ASAP7` | Physical | `PENDING` (-) | Avoid one-site filler gaps or document waived markers in M2 DRC report | - | `WI-M2-01` | `GATE-M2-ASAP7-GDS` |
| `REQ-PKG-001` | `REF-PDK-INTERPOSER` | Package | `PENDING` (-) | Unified NPU + 4x HBF + 2x HBM4 GDSII + updated M3 PPA report | - | `WI-M2-04, WI-M3-02` | `GATE-M2-INTERPOSER` |
| `REQ-PPA-001` | `REF-PDK-GT2N` | Physical | `PASS` (+53.3%) | NPU <= 858 mm2 (2nm GT2N); HBF Base Die <= 154 mm2; Pkg <= 750 W | NPU 390.6-400.8 mm2; HBF Base 32.9-38.4 mm2/ea; Pkg 211.5-270.8 W | `WI-M0-03, WI-M3-01` | `GATE-M0-SIM-SUITE` |
| `REQ-PWR-001` | `REF-HBF-SUCKS` | Power/Thermal | `PASS` (+4.3%) | Total package power <= 750.0 W at B=64 1M under realistic 6.5 pJ/bit read + 40 pJ/bit refresh | 717.7 W SiP-v3-Real (Cool G1 442.9 W) | `WI-M1-02, WI-M1-06` | `GATE-M0-SIM-UNIT` |
| `REQ-PWR-002` | `REF-OCP-HBF` | Power/Thermal | `PASS` (+0.5%) | Steady-state HBF stack power <= 80.5 W/stack (closed-loop throttle); Cool G1 SKU unthrottled (<65 W/stk) | 80.13 W/stk @ 0.99x (Cool G1 46.9 W/stk unthrottled) | `WI-M1-02, WI-M1-06` | `GATE-M0-SIM-UNIT` |
| `REQ-ROOF-001` | `REF-MSA2` | Roofline | `PASS` (+5.6%) | OI >= 382.4 FLOP/B (>= 3.5x GLM-5.3 MLA_DSA_Core OI) | 403.83 FLOP/B vs GLM 110.70 (3.65x), HBM4 ridge 382.35 | `WI-M0-03` | `GATE-M0-ROOFLINE` |
| `REQ-ROOF-002` | `REF-MSA2` | Roofline | `PASS` (+522.7%) | Prefill 32K OI >= 216.7 FLOP/B (G3 FP4 ridge) | Prefill 32K OI=1349.27 FLOP/B (2600 TFLOPS); Decode B=32 G3 82.2 vs NVMe 0.31 TFLOPS (261.3x) | `WI-M0-03` | `GATE-M0-ROOFLINE` |
| `REQ-ROOF-003` | `REF-MSA2` | Roofline | `PASS` (0.0%) | >= 896 FLOP/exp | 896 FLOP/exp (vs GLM-5.3 1024 FLOP/exp) | `BLK-NPU-VPU, WI-M0-03` | `GATE-M0-ROOFLINE` |
| `REQ-RTL-001` | `REF-MFLASHKV` | RTL | `PENDING` (-) | 100% golden match across npu_tile <-> ucie_adapter <-> hbf_base_die <-> NAND model | - | `WI-M1-04` | `GATE-M1-COSIM` |
| `REQ-UCI-001` | `REF-UCIE-4` | Interconnect | `PENDING` (-) | 256B Flit pack/unpack, CRC-32C, VC0>VC1>VC2>VC3 arbitration, lossless retry | Verilator 5.020 -Wall clean: 6/6 UCIe tests (FSM, VC0>VC1>VC2>VC3, 16-beat 4KiB, CRC-32C retry/replay, zero-HoL credits, L1 wake) | `BLK-UCIE-ADAPT, BLK-UCIE-EP, WI-M1-01` | `GATE-M1-RTL-LINT` |
| `REQ-UCI-002` | `REF-UCIE-4` | Interconnect | `PASS` (+32.3%) | Shoreline per side <= 26.0 mm (G3: 16x x64 @ 1.1 mm = 17.6 mm) | G3: 17.6 mm/side (16x x64 @ 1.1 mm); G2: 8.8 mm/side | `WI-M0-01` | `GATE-M0-SIM-SUITE` |

## 8. Architecture Decisions (ADR) & Active Risks

| ID | Kind | Status | Severity | Title | Impacted | Rationale / Mitigation |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| `ADR-001` | ADR | `accepted` | **info** | Select MiniMax-M4 as Primary Workload (GLM-5.3 Secondary) | `BLK-NPU-IDX, REQ-LAT-001` | M0 simulation confirms 0.00 ms KV stall on MiniMax-M4 vs 0.96-1.01 ms exposed stall on GLM-5.3 on identical HBF hardware. |
| `ADR-002` | ADR | `accepted` | **info** | Adopt Tiered Memory (SRAM + 2x HBM4 + 4x SK hynix HBF 16-Hi) | `CHIP-HBF-NAND-16HI, CHIP-HBM4` | HBM4 absorbs hot weights, index cache, layer 0-1 pinned KV, and LRU hot KV pool; HBF holds 1.5 TB FP4 MoE experts and cold 1M KV. |
| `ADR-003` | ADR | `accepted` | **info** | Heterogeneous Open PDKs: ASAP7 (7nm) + GT2N (2nm GAA/BSPDN) | `CHIP-HBF-BASE-7NM, CHIP-NPU-2NM` | Both ASAP7 and GT2N have open BSD-3-Clause standard cell libraries usable in OpenROAD. |
| `ADR-004` | ADR | `accepted` | **info** | Dual-Zone NAND Partition (TLC Weight Zone + pSLC 4 KiB KV Zone) | `REQ-END-001` | Extends sustained 5,000 tok/s lifetime from 0.22 yr (TLC direct, WAF 2.5) to 7.01 yr. |
| `ADR-005` | ADR | `accepted` | **info** | UCIe 4.0 UCIe.mem 256B Flit with Custom HBF Opcodes | `REQ-UCI-001` | Aligns 16 beats x 256B = 4,096 B exact MSA2 KV block size and prevents head-of-line blocking. |
| `ADR-006` | ADR | `accepted` | **info** | Adopt SiP-v3-Real (4HBM4+6HBF-G2+2SSD-Gen5, Full-SLC + HBFresh + Zipf) | `CHIP-HBF-NAND-16HI, CHIP-HBM4, REQ-END-001` | Delivers 2,609.3 tok/s (B=64 1M), 717.7 W pkg (80.1 W/stk @ 0.99x), 17.85 yr life, 0.000 ms stall, and $11,637 BOM (224.2 tok/s/$k, $1,258 cheaper than throttled G3). |
| `RISK-001` | RISK | `closed` | **high** | 2x HBM4 (4 TB/s) Bandwidth Imbalance vs 4x HBF Grade-3 (12 TB/s) | `CHIP-HBM4, WI-M1-06` | Resolved by WI-M1-06: Dual-Striping non-routed FP8 weights across HBM4+HBF + 4x HBM4 upgrade boosts B=1 by +33.4% (SiP-v2-Cmp) to +51.0% (SiP-v2-Opt). |
| `RISK-002` | RISK | `closed` | **medium** | 1M-Context KV Zone Overflow Above ~28 Concurrent Sessions | `CHIP-HBF-NAND-16HI, REQ-MEM-001` | Resolved by WI-M1-06: Tier-3 L3 NVMe SSD spill + 6x HBF scaling supports 917-3,547 concurrent 1M-context sessions with 0.00 ms stall. |
| `RISK-003` | RISK | `mitigating` | **medium** | GT2N 2nm PDK Has 72 Std Cells & Single TT Corner (No Full SRAM Macro) | `CHIP-NPU-2NM, WI-M2-03` | Validate npu_tile_macro on mature ASAP7 first (WI-M2-02) and keep GT2N tapeout macro parameterized (SYSTOLIC_N=8). |
| `RISK-004` | RISK | `open` | **low** | MiniMax-M4 Exact Open-Weight MoE Dimensions Not Yet Published | `REQ-MOD-001` | Keep model dimensions isolated in configs/models/minimax_m4.json for single-file update once safetensors config.json ships. |
| `RISK-005` | RISK | `open` | **high** | HBF Read-Disturb Wear (TLC 0.00 yr) & 6.5 pJ/bit Thermal Throttling | `REQ-END-001, WI-M1-02` | Mitigated at architecture level by SiP-v3-Real (Full-SLC + HBFresh 4.2x + Zipf HBM4 cache, 17.85 yr, G2 @ 0.99x). Track MAXPEC/AVGPEC & host-managed refresh scheduler in WI-M1-02 base-die RTL. |
