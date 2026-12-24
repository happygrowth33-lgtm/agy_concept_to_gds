# OpenHBF-NPU Concept-to-GDS Roadmap

이 문서는 **MiniMax-M4 (2.74T / 66B Active, MSA2 + MFlashKV)** 및 **GLM-5.3 (744B / 40B Active, MLA + DSA)** 수준의 초대형 MoE 모델을 구동하기 위한 **SK hynix OCP HBF 16-Hi + UCIe 4.0 (`UCIe.mem`) + 2nm GT2N NPU Chiplet** 기반 **Concept-to-GDS** 프로젝트의 단계별 마일스톤 로드맵입니다.

---

## 전체 마일스톤 개요

```mermaid
flowchart LR
    M0["M0: Architecture & Sim<br/>(Specs, Python Model, CI)"] --> M1["M1: RTL & Co-Sim<br/>(SV RTL, Verilator)"]
    M1 --> M2["M2: Multi-PDK GDSII<br/>(ASAP7 7nm + GT2N 2nm<br/>+ 2.5D Interposer)"]
    M2 --> M3["M3: Signoff & Release<br/>(STA, IR, DRC, PPA)"]
```

| Milestone | 목표 | 핵심 산출물 | 검증 기준 |
| :--- | :--- | :--- | :--- |
| **M0** (현재) | Concept, 아키텍처 스펙 고정, 성능/메모리/수명/PPA 시뮬레이션, GitHub CI 구축 | `docs/architecture/*.md`, `configs/**`, `sim/arch_model/**`, `docs/reports/m0_baseline_sim_report.*`, `.github/workflows/ci.yml` | 단위 테스트 100% 통과, 파라미터 정합성 < 3%, GitHub `main` 푸시 및 CI Green |
| **M1** | UCIe 4.0 + HBF Base Die + NPU Tile Parameterized SystemVerilog RTL 및 Chiplet Co-Sim | `rtl/common/`, `rtl/ucie/`, `rtl/hbf_base_die/`, `rtl/npu_tile/`, `verif/` (Verilator + Python Golden Model) | Verilator 컴파일(lint-clean), 4 KiB KV prefetch / FP4 expert burst 트랜잭션 100% 비트 일치 |
| **M2** | 이기종 Open PDK RTL-to-GDSII 및 2.5D Interposer 어셈블리 | `phys/asap7/` (HBF Base Die + NPU 검증 매크로), `phys/gt2n/` (2nm GAA/BSPDN NPU Tile), `phys/interposer/` (SiP GDSII + PNG) | OpenROAD Synthesize→Floorplan→CTS→Route 완주, KLayout DRC 리포트 생성 |
| **M3** | Timing/Power/IR Signoff 및 최종 릴리스 아티팩트 | 다중 코너 STA 요약, Power/IR-drop 분석, 최종 GDS/LEF/Liberty 번들 및 문서화 | WNS/TNS 수렴, UCIe-A beachfront 및 reticle 한도 충족, Release 태그 발행 |

---

## 단계별 상세 계획

### M0 — Architecture Specification & Analytical Modeling
- [x] 프로젝트 목표 및 타겟 모델 확정 (**MiniMax-M4**, 보조 벤치마크 **GLM-5.3**)
- [x] Tiered Memory 계층 확정 (NPU On-Chip SRAM + 2× HBM4 + 4× SK hynix HBF 16-Hi, UCIe 4.0 `UCIe.mem`)
- [x] 이기종 Open PDK 전략 확정 (7nm ASAP7 HBF Base Logic Die + 2nm GT2N GAAFET/BSPDN NPU Tile + 2.5D Interposer)
- [x] 5대 아키텍처 스펙 문서 작성 (`docs/architecture/01..05_*.md`)
- [x] 순수 Python 3.12 표준 라이브러리 기반 성능·메모리·수명·PPA 시뮬레이터 구현 (`sim/arch_model/`)
- [x] M0 베이스라인 시뮬레이션 리포트 생성 및 GitHub Actions CI 자동화

### M1 — Parameterized SystemVerilog RTL & Verilator Co-Simulation
- `rtl/common/`: FP4(E2M1) 1D block-scaled & FP8(E4M3) 산술 프리미티브, Credit FIFO, Round-Robin Arbiter, CRC-16/32 생성기.
- `rtl/ucie/`: UCIe 4.0 `UCIe.mem` 256B Flit Pack/Unpack, D2D Adapter(Retry Buffer, Link FSM, Credit Flow Control), RDI 인터페이스 브리지.
- `rtl/hbf_base_die/`: MFlashKV Lookahead Prefetch Coalescer, 16-Channel TSV Multi-Plane Scheduler, Pipelined ECC-Lite, Base-Die SRAM Page Cache, SK hynix 16-Hi NAND Behavioral Model (`tR_4kb`, `tR_weight`, Plane Contention).
- `rtl/npu_tile/`: Mixed-Precision FP4/FP8 Systolic Array(`SYSTOLIC_N` 파라미터화), MSA2 Lookahead Indexer & Top-K Selector, Vector/SFU(RMSNorm/Partial RoPE/Online Softmax/SwiGLU/MoE Router), DMA & UCIe NoC Bridge.
- `verif/`: Verilator C++/Python co-sim testbench, Golden reference checker, 랜덤 스트레스 테스트 및 파형(FST/VCD) 검증.

### M2 — OpenROAD Multi-PDK RTL-to-GDSII & 2.5D Interposer Assembly
- **Stage 2A (ASAP7 7nm FinFET 검증 & HBF Base Logic Die Signoff)**:
  - OpenROAD-flow-scripts(Docker) 기반 `hbf_base_die_top`(축소 매크로/실제 컨트롤러 로직) 합성→P&R→GDSII.
  - `npu_tile_macro`를 ASAP7에서 우선 완주하여 타이밍/라우팅 건전성 확보.
- **Stage 2B (GT2N 2nm GAAFET Nanosheet + BSPDN)**:
  - `siliconcompiler/lambdapdk` GT2N 설정 기반 `npu_tile_macro` 2nm P&R, Backside PDN(BM1–BM4) + Frontside(M0–M13) 분석.
- **Stage 2C (2.5D Silicon Interposer GDS Assembly)**:
  - ZeroASIC Interposer PDK / KLayout Python 스크립트를 이용해 2nm NPU Chiplet, 4× 7nm HBF Base Die, 2× HBM4 footprint, UCIe-A micro-bump 채널 배선을 통합 SiP GDSII로 생성 및 시각화 PNG 출력.

### M3 — PPA Closure & Tapeout-Style Release Bundle
- ASAP7/GT2N 합성·배선 결과에서 추출한 실제 면적/전력/클럭 지표를 `sim/arch_model` PPA 파라미터에 역피드백(back-annotation).
- 시스템 성능·전력 효율(`tok/s/W`) 최종 검증 및 GitHub Release 패키지(`docs/reports/`, hardening GDS/LEF/LIB) 배포.
