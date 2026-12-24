# OpenHBF-NPU Verification Cross-Reference Matrix (VCRM)

> 자동 생성 파일입니다 (`python3 -m ontology.render --out-vcrm docs/VCRM.md`).
> 계보(Lineage): [SPEC_CATALOG](references/SPEC_CATALOG.md) → **Requirement Extraction** → **VCRM (A/S/I/T)** → [Roofline Report](reports/m0_roofline_report.md)

## 1. VCRM Verification Summary

| 지표 | 현황 | 비고 |
| :--- | :---: | :--- |
| **총 요구사항 (Requirements)** | **18** | Spec Coverage **100.0%** (18/18) |
| **M0 정량 검증 (Analysis)** | **11 / 11 PASS** | FAIL: `0` · M1-M3 Pending: `7` |
| **A — Analysis (M0)** | PASS `12` / PLAN `0` / FAIL `0` | N/A `6` |
| **S — Sim/Co-Sim (M1)** | PASS `1` / PLAN `4` / FAIL `0` | N/A `13` |
| **I — Inspection/GDS (M2)** | PASS `0` / PLAN `6` / FAIL `0` | N/A `12` |
| **T — Test/Signoff (M3)** | PASS `0` / PLAN `4` / FAIL `0` | N/A `14` |

> **A/S/I/T 검증 방식**: `A` Analysis (M0 시뮬레이션/Roofline), `S` Simulation (M1 Verilator Co-Sim), `I` Inspection (M2 OpenROAD/KLayout GDS/DRC), `T` Test/Signoff (M3 역주석 및 릴리스 검증).

## 2. Full Requirement Verification Cross-Reference Matrix

| Req ID | Prio | Source Spec & Clause | Extraction Rationale | Target | Live Measured | Margin | Verdict | A | S | I | T | Gate |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `REQ-END-001` | **P0** | `REF-SKH-NAND`<br/>V9/V10 Dual-Zone pSLC Mode | Continuous decode KV appends wear out direct TLC in <0.5 yr; pSLC partition + append-only ring is mandatory. | >= 3.0 years lifetime (50k P/E, WAF 1.3, 500 GB pSLC) | 7.01 yrs pSLC (vs 0.22 yrs TLC direct) | +133.7% | **`PASS`** | PASS | - | - | - | `GATE-M0-SIM-UNIT` |
| `REQ-GDS-001` | **P0** | `REF-PDK-ASAP7`<br/>Cell Libraries & asap7.lydrc | Hardens 7nm HBF Base Logic Die and provides mature reference flow prior to 2nm GT2N. | ORFS Synthesize->CTS->Route complete + KLayout asap7.lydrc report | - | - | **`PENDING`** | - | - | PLAN | - | `GATE-M2-ASAP7-GDS` |
| `REQ-GDS-002` | **P0** | `REF-PDK-GT2N`<br/>Device & Metal Stack (M0-M13, BM1-BM4) | Demonstrates real 2nm GAA nanosheet + backside power delivery implementation for NPU Compute Tile. | OpenROAD/LambdaPDK GT2N M0-M13 + BM1-BM4 flow complete | - | - | **`PENDING`** | - | - | PLAN | - | `GATE-M2-GT2N-GDS` |
| `REQ-HBF-001` | **P0** | `REF-OCP-HBF`<br/>Stack Capacity & Bandwidth Grades | 4x 512 GB stacks deliver 2,048 GB capacity and 1,024 concurrent planes supporting Grade-2 (6.4 TB/s) & Grade-3 (12.0 TB/s). | G2 >= 6.4 TB/s & G3 >= 12.0 TB/s aggregate sustained BW (4 stacks) | G2 6.4 TB/s, G3 12.0 TB/s (4x 512 GB, 1024 planes) | 0.0% | **`PASS`** | PASS | PLAN | - | - | `GATE-M0-SIM-SUITE` |
| `REQ-LAT-001` | **P0** | `REF-MFLASHKV`<br/>§3 Exact-LRU & Async I/O | 2-layer lookahead window hides 12 us SK hynix pSLC 4 KiB read latency behind prior MoE/Attention compute. | KV stall <= 0.05 ms at Batch=32, 1M ctx on HBF pSLC tR=12 us | G2/G3: 0.00 ms / 0.00 ms (vs NVMe-Ref 1.91 ms) | +100.0% | **`PASS`** | PASS | PLAN | - | - | `GATE-M0-SIM-SUITE` |
| `REQ-MEM-001` | **P0** | `REF-OCP-HBF`<br/>Stack Capacity & MFlashKV §2 | HBM4 must fit non-routed weights+index+pinned KV; HBF must fit 1.5 TB FP4 MoE experts and cold 1M KV pool. | Batch=16 fits HBM4 (<=128 GB), Weight Zone (<=1548 GB), KV Zone (<=500 GB) | Batch=16 PASS (HBM 68.5/128 GB, HBF Wt 1509.3/1548 GB, KV 283.5/500 GB); Batch=32 KV overflow | +100.0% | **`PASS`** | PASS | - | - | - | `GATE-M0-SIM-UNIT` |
| `REQ-MOD-001` | **P0** | `REF-MINIMAX-M4`<br/>§1, §2.1 Eq.(1)-(2) | Exact model scale and 4 KiB FP8 KV block alignment define NPU buffer sizes, HBF sub-page granularity, and UCIe flit beat count. | Total 2.68-2.78T, Active 64-68B, KV block = 4096 B, 1M KV = 17.0 GiB | 2.723T / 67.26B, 4096 B block, 17.00 GiB @ 1M | +1.6% | **`PASS`** | PASS | - | - | - | `GATE-M0-SIM-UNIT` |
| `REQ-MOD-002` | **P2** | `REF-GLM-5-3`<br/>Config Backbone / MLA+DSA | Secondary non-lookahead model (m=0) ensures hardware evaluation is not over-fitted to MiniMax-M4. | Total 0.72-0.77T, Active 38-43B | 0.745T / 40.50B | +3.4% | **`PASS`** | PASS | - | - | - | `GATE-M0-SIM-UNIT` |
| `REQ-MOD-003` | **P0** | `REF-MINIMAX-M4`<br/>§2.4.2 QAT | Routed MoE experts require 1D block-scaled FP4; attention/shared experts require FP8 E4M3 with FP32 accumulation. | FP4 E2M1 + 16-elem shared scale & FP8 E4M3 MAC match Python golden | - | - | **`PENDING`** | - | PLAN | - | PLAN | `GATE-M1-COSIM` |
| `REQ-PHY-001` | **P2** | `REF-PDK-ASAP7`<br/>DRC Deck (ORFS #4742) | Prevents false-positive or unexplained GATE.S.1 markers caused by 0.5 nm shorter gate in FILLERxp5. | Avoid one-site filler gaps or document waived markers in M2 DRC report | - | - | **`PENDING`** | - | - | PLAN | - | `GATE-M2-ASAP7-GDS` |
| `REQ-PKG-001` | **P0** | `REF-PDK-INTERPOSER`<br/>Stackup & UCIe-A Micro-Bumps | Integrates 2nm NPU + 4x 7nm HBF + 2x HBM4 into unified SiP GDSII and closes M3 PPA back-annotation. | Unified NPU + 4x HBF + 2x HBM4 GDSII + updated M3 PPA report | - | - | **`PENDING`** | - | - | PLAN | PLAN | `GATE-M2-INTERPOSER` |
| `REQ-PPA-001` | **P0** | `REF-PDK-GT2N`<br/>2nm GAA Die & ASAP7 Footprint | NPU chiplet must stay below 858 mm2 EUV reticle limit; HBF base die must fit under 11x14 mm NAND stack. | NPU <= 858 mm2 (2nm GT2N); HBF Base Die <= 154 mm2; Pkg <= 750 W | NPU 390.6-400.8 mm2; HBF Base 32.9-38.4 mm2/ea; Pkg 211.5-270.8 W | +53.3% | **`PASS`** | PASS | - | PLAN | - | `GATE-M0-SIM-SUITE` |
| `REQ-ROOF-001` | **P0** | `REF-MSA2`<br/>§3.1 Eq.(11)-(12) | Shared-KV MQA (G=128) must push Sparse Attention OI above HBM4 FP8 ridge (382.35 FLOP/B) even at batch=1. | OI >= 382.4 FLOP/B (>= 3.5x GLM-5.3 MLA_DSA_Core OI) | 403.83 FLOP/B vs GLM 110.70 (3.65x), HBM4 ridge 382.35 | +5.6% | **`PASS`** | PASS | - | - | - | `GATE-M0-ROOFLINE` |
| `REQ-ROOF-002` | **P0** | `REF-MSA2`<br/>§2.4.2 & OCP HBF BW Scaling | Confirms FP4 MoE streaming transitions from HBF memory-bound decode to compute-bound prefill and beats NVMe by >100x. | Prefill 32K OI >= 216.7 FLOP/B (G3 FP4 ridge) | Prefill 32K OI=1349.27 FLOP/B (2600 TFLOPS); Decode B=32 G3 82.2 vs NVMe 0.31 TFLOPS (261.3x) | +522.7% | **`PASS`** | PASS | - | - | - | `GATE-M0-ROOFLINE` |
| `REQ-ROOF-003` | **P1** | `REF-MSA2`<br/>§3.1 Eq.(13) | Enlarged head dims (d_k=256, d_v=192) amortize non-matrix exponential SFU cost under low-precision MMA. | >= 896 FLOP/exp | 896 FLOP/exp (vs GLM-5.3 1024 FLOP/exp) | 0.0% | **`PASS`** | PASS | - | - | - | `GATE-M0-ROOFLINE` |
| `REQ-RTL-001` | **P0** | `REF-MFLASHKV`<br/>§3 GPU-Driven Async Transport | Confirms zero-CPU autonomous prefetch and multi-plane NAND read semantics before physical tapeout. | 100% golden match across npu_tile <-> ucie_adapter <-> hbf_base_die <-> NAND model | - | - | **`PENDING`** | - | PLAN | - | PLAN | `GATE-M1-COSIM` |
| `REQ-UCI-001` | **P0** | `REF-UCIE-4`<br/>Physical Layer & UCIe.mem | 16 beats x 256B = 4 KiB exact KV block; VC priority prevents head-of-line blocking during MoE bursts. | 256B Flit pack/unpack, CRC-32C, VC0>VC1>VC2>VC3 arbitration, lossless retry | Verilator 5.020 -Wall clean: 6/6 UCIe tests (FSM, VC0>VC1>VC2>VC3, 16-beat 4KiB, CRC-32C retry/replay, zero-HoL credits, L1 wake) | - | **`PENDING`** | PASS | PASS | - | PLAN | `GATE-M1-RTL-LINT` |
| `REQ-UCI-002` | **P1** | `REF-UCIE-4`<br/>UCIe.mem Density (2.5 TB/s/mm) | Ensures 16x (G2) to 32x (G3) x64 modules fit physically on West/East edges of 22x26 mm NPU die. | Shoreline per side <= 26.0 mm (G3: 16x x64 @ 1.1 mm = 17.6 mm) | G3: 17.6 mm/side (16x x64 @ 1.1 mm); G2: 8.8 mm/side | +32.3% | **`PASS`** | PASS | - | PLAN | - | `GATE-M0-SIM-SUITE` |

## 3. Roofline-Linked Requirements Snapshot

자세한 계층형 다중 티어 Roofline 분석과 Log-Log 차트는 [m0_roofline_report.md](reports/m0_roofline_report.md) 및 [m0_roofline_chart.svg](reports/m0_roofline_chart.svg) 를 참조하세요.

| Requirement | 핵심 Roofline 근거 | 실측값 |
| :--- | :--- | :--- |
| `REQ-ROOF-001` | MSA2 Sparse Attention Core (G=128) vs HBM4 FP8 Ridge (382.35) | **`403.83` FLOP/B** (GLM `110.70` 대비 **3.65×**) |
| `REQ-ROOF-002` | MoE FP4 Prefill 32K vs G3 FP4 Ridge (216.67) & Decode vs NVMe | Prefill OI **`1349.27`**, Decode B=32 `82.2` vs `0.31` TFLOPS (**261.3×**) |
| `REQ-ROOF-003` | SFU Softmax Ratio (MSA2 Eq.13) | **`896` FLOP/exp** |
| `RISK-001` | `MSA2_QKV_O_Proj` Decode B=1 (HBM4 BW 병목) | **`27.2` TFLOPS** (피크 대비 `2.1%`) |
