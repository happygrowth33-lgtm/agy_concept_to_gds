# 05. 이기종 Open PDK 및 Multi-Die GDSII 전략

이 문서는 Milestone 2(M2)에서 오픈소스 EDA 툴체인(**Yosys · OpenROAD · KLayout**)을 활용해 실제 RTL-to-GDSII와 2.5D SiP 어셈블리를 완주하기 위한 **Open PDK 선정 근거, 3nm 제외 사유, 그리고 계층적 매크로 스케일링 전략**을 정의합니다.

---

## 1. Open PDK 현황 및 노드 선정

| 노드 | PDK 이름 | 출처 / 라이선스 | 표준셀 & EDA 지원 | 본 프로젝트 역할 |
| :---: | :--- | :--- | :--- | :--- |
| **7nm FinFET** | **ASAP7** | Arizona State Univ. / BSD-3-Clause | ~200 std cells (RVT/LVT/SLVT), FakeRAM, OpenROAD-flow-scripts 완벽 지원, KLayout `asap7.lydrc` | **① HBF Base Logic Die Signoff PDK**<br/>**② NPU Tile End-to-End 파이프라인 우선 검증** |
| **2nm GAAFET + BSPDN** | **GT2N** | Georgia Tech (ISCAS 2026) / BSD-3-Clause | 72 std cells (3-stack nanosheet, 2 widths × 5 Vt), 14 frontside(M0–M13) + 4 backside(BM1–BM4) metals, `siliconcompiler/lambdapdk` / OpenROAD | **NPU Compute Tile 첨단 노드 구현 PDK** (TT 0.7V, 25°C) |
| **2.5D Interposer** | **ZeroASIC Interposer PDK** | SiliconCompiler / Apache-2.0 | 3ML/4ML/5ML 스택업, micro-bump 셀 (`400–2000 µm` 또는 커스텀 KLayout 25–38 µm UCIe-A 스크립트) | **SiP 통합 GDSII 어셈블리** (NPU + 4× HBF + 2× HBM4 + D2D 채널) |
| ~~3nm~~ | ~~FreePDK3 / PROBE3.0~~ | 학술 예측 PDK | **오픈소스 RTL→GDS 불가** (아래 참고) | **미사용 (문서상 제외 명시)** |

### 왜 3nm Open PDK를 직접 RTL→GDS에 사용하지 않는가?
- **FreePDK3**: 레이아웃 디자인 룰 위주로 **표준셀(Standard Cell) Liberty/LEF/GDS 라이브러리가 포함되어 있지 않아** Yosys/OpenROAD 자동 합성·배선이 불가능합니다.
- **PROBE3.0**: 학술 DTCO pathfinding 프레임워크로 **상용 툴(Calibre 등)** 스크립트 기반이며 표준 OpenROAD 턴키 P&R 플랫폼으로 배포되지 않습니다.
- 따라서 실전 오픈소스 완주 가능성이 검증된 **ASAP7 (7nm FinFET)** 과 **GT2N (2nm GAAFET + BSPDN)** 의 이기종 조합이 가장 높은 기술적 현실성과 최신성을 제공합니다.

---

## 2. 이기종 Multi-PDK 실행 파이프라인 (Milestone 2)

```mermaid
flowchart LR
    RTL["M1 Verified SystemVerilog<br/>(npu_tile, hbf_base_die, ucie_adapter)"]

    subgraph P7["Stage 2A: ASAP7 (7nm FinFET)"]
        HBF_SYN["hbf_base_die_top + ucie_adapter<br/>ORFS Syn → Floorplan → CTS → Route"]
        NPU_VAL["npu_tile_macro (검증용)<br/>ASAP7 Reference GDS"]
        HBF_DRC["KLayout DRC (asap7.lydrc)"]
        HBF_SYN --> HBF_DRC
    end

    subgraph P2["Stage 2B: GT2N (2nm GAA/BSPDN)"]
        NPU_2N["npu_tile_macro<br/>OpenROAD / LambdaPDK<br/>M0–M13 + BM1–BM4 BSPDN"]
    end

    subgraph SIP["Stage 2C: 2.5D Interposer Assembly"]
        INT["KLayout Python / Interposer PDK<br/>NPU Chiplet + 4× HBF Base Die<br/>+ 2× HBM4 + UCIe-A Channels"]
    end

    RTL --> HBF_SYN
    RTL --> NPU_VAL
    RTL --> NPU_2N
    HBF_DRC --> INT
    NPU_2N --> INT
```

---

## 3. 컴퓨팅 자원 제약에 따른 계층적 매크로 스케일링

개발 VM(4 vCPU, 15 GB RAM) 및 GitHub Actions 환경에서 572 mm² 풀 칩렛 전체를 단일 플랫 넷리스트로 P&R 하는 것은 불가능합니다. 대신 실무 ASIC 방법론과 동일하게 **Hardened Sub-Macro 구현 + 결정론적 계층 스케일링**을 적용합니다.

| 블록 | 풀 아키텍처 스펙 | M2 실제 Tapeout 매크로 크기 | 예상 게이트 수 | 스케일링 방식 |
| :--- | :--- | :--- | :---: | :--- |
| `ucie_d2d_adapter` | x64 모듈, 64 GT/s, 64-flit retry | x64 D2D Adapter + 8-flit retry (파라미터화) | ~15K–30K | 실측 면적 × 링크 수 |
| `hbf_base_die_top` | 16-ch TSV, 16 MB SRAM, 256 planes | 4-ch TSV, 64 KB FakeRAM/RF, 64 planes | ~40K–80K | 로직 ×4 + SRAM 밀도 모델 |
| `npu_tile_macro` | `64×64` Systolic, 4 MB SRAM | `SYSTOLIC_N = 8` (8×8 FP4/FP8) + MSA2 Indexer (k=8) | ~50K–120K | MAC 면적 ×64 + SRAM 밀도 모델 |

> M2에서 얻은 ASAP7 / GT2N 실측 **cell area, critical path delay, dynamic/leakage power**는 M3에서 `sim/arch_model/ppa_model.py`의 기준 상수에 **역피드백(Back-Annotation)** 하여 시스템 PPA 정확도를 높입니다.
