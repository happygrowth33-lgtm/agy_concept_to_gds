# OpenHBF-NPU Reference Specification Catalog

> 자동 생성 파일입니다 (`python3 -m ontology.render --out-specs docs/references/SPEC_CATALOG.md`).
> 원본 데이터: `ontology/data/reference_specs.json` · 다운스트림 연결: [VCRM](../VCRM.md) · [TRACKER](../TRACKER.md)

- **Active Specs**: **16** (AI Model / Memory / Interconnect / Open PDK)
- **Excluded Audit Specs**: **2** (오픈소스 RTL→GDS 경로 제외 사유 기록)

## 1. Active Reference Specifications

| Spec ID | Category | Authority | Title | Source / Org | Date | Clauses | Downstream Lineage |
| :--- | :---: | :---: | :--- | :--- | :---: | :---: | :--- |
| `REF-GLM-5-3` | `AI Model` | `vendor_disclosure` | [GLM-5.2 / GLM-5.3 Open-Weight MoE Architecture Reference](https://inferencex.semianalysis.com/model/glm-5-3) | Z.ai / Zhipu AI & SemiAnalysis InferenceX | `2026-08-14` | 3 | `ADR-001`, `REQ-MOD-002` |
| `REF-HBF-DES` | `Memory System` | `primary_paper` | [A Discrete-Event Simulation Framework for High-Bandwidth Flash (OCP v0.7.0)](https://arxiv.org/abs/2612.04793) | HBF-DES Authors (arXiv:2612.04793v2) | `2026-12-05` | 2 | `REQ-HBF-004`, `RISK-005` |
| `REF-HBF-SUCKS` | `Memory System` | `primary_paper` | [HBF Sucks? A Full-Stack Characterization of High-Bandwidth Flash for KV-Centric LLM Serving](https://arxiv.org/abs/2608.11668) | Li et al., PKU/FDU (arXiv:2608.11668v5) | `2026-12-06` | 2 | `ADR-006`, `REQ-MEM-004`, `REQ-PWR-001`, `RISK-005` |
| `REF-HBFOUND` | `Memory System` | `primary_paper` | [HBFound: Rebuilding the Foundations of HBF for Next-Generation AI Infrastructure](https://arxiv.org/abs/2612.39128) | Xu, Li et al., HKUST (arXiv:2612.39128v1) | `2026-12-23` | 2 | `REQ-HBF-003`, `RISK-005` |
| `REF-HBFRESH` | `Memory System` | `primary_paper` | [HBFresh: Selective Refresh Management for LLM Inference on High-Bandwidth Flash](https://arxiv.org/abs/2611.36929) | Zhu, Hu, Sun, Sun (arXiv:2611.36929) | `2026-11-27` | 2 | `ADR-006`, `REQ-END-002`, `RISK-005` |
| `REF-JEDEC-HBM4` | `Memory Spec` | `industry_spec` | [JEDEC JESD270-4 High Bandwidth Memory (HBM4) Standard](https://www.jedec.org/standards-documents/docs/jesd270-4) | JEDEC Solid State Technology Association | `2025-04-16` | 2 | `ADR-002`, `ADR-006`, `IFC-HBM4-2048B`, `REQ-MEM-002`, `REQ-MEM-004` |
| `REF-MFLASHKV` | `Memory System` | `primary_paper` | [MFlashKV: LLM Model and Storage Infrastructure Co-Design](https://github.com/MiniMax-AI/MFlashKV) | MiniMax-AI/MFlashKV (arXiv:2612.09588) | `2026-12-05` | 3 | `REQ-LAT-001`, `REQ-MEM-001`, `REQ-MEM-003`, `REQ-RTL-001` |
| `REF-MINIMAX-M4` | `AI Model` | `primary_paper` | [MiniMax-M4: Scaling Model Intelligence Under Compute Constraints](https://arxiv.org/html/2612.11484v1) | MiniMax Team (arXiv:2612.11484v1) | `2026-12-07` | 5 | `ADR-001`, `IFC-TILE-NOC`, `REQ-LAT-001`, `REQ-MOD-001`, `REQ-MOD-003`, `REQ-NPU-001`, `RISK-004` |
| `REF-MSA2` | `AI Model` | `primary_paper` | [MiniMax Sparse Attention 2 (MSA2) Specification & Roofline Equations](https://arxiv.org/html/2612.11484v1) | MiniMax (Lai et al., arXiv:2612.07395 / M4 §2.1, §3.1) | `2026-12-04` | 4 | `REQ-MEM-002`, `REQ-MOD-001`, `REQ-NPU-001`, `REQ-ROOF-001`, `REQ-ROOF-002`, `REQ-ROOF-003`, `RISK-001` |
| `REF-OCP-HBF` | `Memory Spec` | `industry_spec` | [OCP High Bandwidth Flash (HBF) High-Level Base Die Specification v0.7.0](https://news.skhynix.com/en/hbf-at-fms-2026/) | OCP / SK hynix, Sandisk (Ballapuram & Lee, 130 pp) | `2026-08-03` | 4 | `ADR-002`, `ADR-006`, `IFC-TSV-16CH`, `REQ-END-001`, `REQ-END-002`, `REQ-HBF-001`, `REQ-HBF-002`, `REQ-MEM-001`, `REQ-PWR-002`, `REQ-ROOF-002`, `REQ-RTL-001`, `RISK-002`, `RISK-005` |
| `REF-PCIE-NVME` | `Storage Spec` | `industry_spec` | [PCIe 5.0/6.0 & NVMe 2.1/2.3 (OCP Datacenter NVMe v2.6) Storage Spec](https://nvmexpress.org/specifications/) | PCI-SIG / NVM Express / OCP | `2026-08-14` | 2 | `ADR-006`, `REQ-MEM-003`, `RISK-002` |
| `REF-PDK-ASAP7` | `Open PDK` | `open_pdk_repo` | [ASAP7 7nm FinFET Predictive PDK & OpenROAD-flow-scripts Platform](https://github.com/The-OpenROAD-Project/asap7) | Arizona State Univ. / The-OpenROAD-Project (BSD-3-Clause) | `2026-10-26` | 3 | `ADR-003`, `REQ-GDS-001`, `REQ-PHY-001`, `REQ-PPA-001` |
| `REF-PDK-GT2N` | `Open PDK` | `open_pdk_repo` | [GT2N: Open-Source 2nm GAA Nanosheet PDK with BPR/BSPDN](https://github.com/siliconcompiler/lambdapdk) | Georgia Tech Naeemi Group (ISCAS 2026) / LambdaPDK | `2026-10-01` | 3 | `ADR-003`, `REQ-GDS-002`, `REQ-PPA-001`, `RISK-003` |
| `REF-PDK-INTERPOSER` | `Open PDK` | `open_pdk_repo` | [ZeroASIC Open Interposer PDK (Multi-Layer Bump Assembly)](https://github.com/siliconcompiler/lambdapdk) | ZeroASIC / SiliconCompiler LambdaPDK (Apache-2.0) | `2024-06-01` | 1 | `REQ-PKG-001` |
| `REF-SKH-NAND` | `Memory Spec` | `vendor_disclosure` | [SK hynix V9 (321-Layer) & V10 (375-Layer) 4D NAND CBA Disclosures](https://news.skhynix.com/en/hbf-at-fms-2026/) | SK hynix Newsroom / FMS 2026 / Pascari X201P Teardown | `2026-12-01` | 3 | `ADR-004`, `IFC-TSV-16CH`, `REQ-END-001`, `REQ-HBF-001` |
| `REF-UCIE-4` | `Interconnect Spec` | `industry_spec` | [UCIe 4.0 Specification (UCIe.mem & 64 GT/s Co-Optimized Profile)](https://www.uciexpress.org/specifications) | UCIe Consortium | `2026-11-12` | 3 | `ADR-005`, `IFC-RDI-256B`, `IFC-UCIE-MEM`, `REQ-PKG-001`, `REQ-UCI-001`, `REQ-UCI-002` |

## 2. Excluded Reference Specifications (Audit Log)

| Spec ID | Title | Date | Excluded Reason | Linked ADR |
| :--- | :--- | :---: | :--- | :--- |
| `REF-PDK-FREEPDK3` | FreePDK3 3nm Predictive PDK (Excluded) | `2023-01-01` | Does not include standard cell Liberty/LEF/GDS libraries; cannot run OpenROAD/Yosys RTL-to-GDSII. | `ADR-003` |
| `REF-PDK-PROBE3` | PROBE3.0 3nm FinFET DTCO Framework (Excluded) | `2024-03-21` | Academic DTCO pathfinding framework relying on commercial tools (e.g., Calibre LVS/PEX), not a turnkey open-source OpenROAD PDK. | `ADR-003` |

## 3. Extracted Normative Clauses & Requirement Lineage

### `REF-GLM-5-3` — GLM-5.2 / GLM-5.3 Open-Weight MoE Architecture Reference

- **Authority / Date**: `vendor_disclosure` · `2026-08-14` · Z.ai / Zhipu AI & SemiAnalysis InferenceX
- **Source URL**: <https://inferencex.semianalysis.com/model/glm-5-3>
- **Derived Objects**: Reqs=`REQ-MOD-002` | Interfaces=- | ADR/Risk=`ADR-001`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **Config Backbone** | 744B total / ~40B active MoE, 78 layers (3 dense + 75 MoE), hidden_size=6144, vocab=154880. |
| **Attention MLA+DSA** | H_q=64, kv_lora=512 + rope=64 (576-dim latent), top-2048 sparse attention, IndexShare 4-layer reuse, no KV lookahead (m=0). |
| **MoE & MTP** | 256 routed + 1 shared expert (top-8, FFN=2048), dense FFN=12288, MTP acceptance ~5 tokens. |

### `REF-HBF-DES` — A Discrete-Event Simulation Framework for High-Bandwidth Flash (OCP v0.7.0)

- **Authority / Date**: `primary_paper` · `2026-12-05` · HBF-DES Authors (arXiv:2612.04793v2)
- **Source URL**: <https://arxiv.org/abs/2612.04793>
- **Derived Objects**: Reqs=`REQ-HBF-004` | Interfaces=- | ADR/Risk=`RISK-005`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **§II-A OCP v0.7.0 Hardware Rules** | Models 16 ch x 16 banks x 256 B flits, 64 B-4 KiB no-crossing reads, 4 KiB sequential non-posted auto-erase writes, direct local DLU striping, matching peak user BW within 0.32%. |
| **§IV Write Interference & Program Suspend** | A 0.3% write stream degrades p99 read latency by 15x unless Program Suspend is combined with guaranteed write forward progress. |

### `REF-HBF-SUCKS` — HBF Sucks? A Full-Stack Characterization of High-Bandwidth Flash for KV-Centric LLM Serving

- **Authority / Date**: `primary_paper` · `2026-12-06` · Li et al., PKU/FDU (arXiv:2608.11668v5)
- **Source URL**: <https://arxiv.org/abs/2608.11668>
- **Derived Objects**: Reqs=`REQ-MEM-004`, `REQ-PWR-001` | Interfaces=- | ADR/Risk=`ADR-006`, `RISK-005`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **Near-Term Roadmap (HBF-1/2)** | Full-stack characterization on HBF-1 (2028) & HBF-2 (2030) for KV-centric multi-turn / prefix-reuse LLM serving. |
| **Read Energy & Thermal Ceiling** | Realistic 6-8 pJ/bit NAND read energy (~6.5 pJ/bit nominal, ~40 pJ/bit refresh) imposes an ~80 W/stack steady-state thermal ceiling; hot/cold HBM+HBF tiering cuts node read power and restores throughput. |

### `REF-HBFOUND` — HBFound: Rebuilding the Foundations of HBF for Next-Generation AI Infrastructure

- **Authority / Date**: `primary_paper` · `2026-12-23` · Xu, Li et al., HKUST (arXiv:2612.39128v1)
- **Source URL**: <https://arxiv.org/abs/2612.39128>
- **Derived Objects**: Reqs=`REQ-HBF-003` | Interfaces=- | ADR/Risk=`RISK-005`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **§III-A History-Aware Read Classes** | Silicon characterization of >200L SLC 3D NAND yields 250 ns (same-WL), 350 ns (same-block), and 4-6 us (5 us rep, cross-block) read latency via retained WL precharge; access history shifts completion time 5-8x. |
| **§IV-B DALS & Block-Local Layout** | Device-Aware Locality Scheduling (DALS) in base die with cohort-fill reorder gates + LLM-aware layout boosts HBF bandwidth up to 2.72x over FIFO (placement shifts BW up to 24x). |

### `REF-HBFRESH` — HBFresh: Selective Refresh Management for LLM Inference on High-Bandwidth Flash

- **Authority / Date**: `primary_paper` · `2026-11-27` · Zhu, Hu, Sun, Sun (arXiv:2611.36929)
- **Source URL**: <https://arxiv.org/abs/2611.36929>
- **Derived Objects**: Reqs=`REQ-END-002` | Interfaces=- | ADR/Risk=`ADR-006`, `RISK-005`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **§3 SLC Read-Disturb (4.2x)** | SLC read-disturb simulation shows a block serves median 4.2x the 1M-read whole-block interval before its first page needs refresh. |
| **§3-§5 Markov Selective Refresh** | Markov model of per-page placement + read-disturb history with 5% free-block reserve and plane-striped refresh reduces page programs 18.75%-60.6%, erases 56.7%-73.8%, and worst-case latency 73 ms -> 17 ms. |

### `REF-JEDEC-HBM4` — JEDEC JESD270-4 High Bandwidth Memory (HBM4) Standard

- **Authority / Date**: `industry_spec` · `2025-04-16` · JEDEC Solid State Technology Association
- **Source URL**: <https://www.jedec.org/standards-documents/docs/jesd270-4>
- **Derived Objects**: Reqs=`REQ-MEM-002`, `REQ-MEM-004` | Interfaces=`IFC-HBM4-2048B` | ADR/Risk=`ADR-002`, `ADR-006`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **Interface & Channels** | 2,048-bit interface (2x HBM3), 32 independent channels (64 pseudo-channels), logic base die. |
| **Bandwidth & Stacking** | Up to 8 Gb/s/pin (~2.0 TB/s per stack), 4-Hi to 16-Hi stacking up to 64 GB/stack (256 GB / 6.8 TB/s eff @ 4x HBM4). |

### `REF-MFLASHKV` — MFlashKV: LLM Model and Storage Infrastructure Co-Design

- **Authority / Date**: `primary_paper` · `2026-12-05` · MiniMax-AI/MFlashKV (arXiv:2612.09588)
- **Source URL**: <https://github.com/MiniMax-AI/MFlashKV>
- **Derived Objects**: Reqs=`REQ-LAT-001`, `REQ-MEM-001`, `REQ-MEM-003`, `REQ-RTL-001` | Interfaces=- | ADR/Risk=-

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **§2 Page-Aligned KV** | Compressed index stays in HBM; each missing 16-token KV block maps to one exact 4 KiB flash read. |
| **§3 Exact-LRU & Async I/O** | Shared exact-LRU HBM hot KV pool per accelerator + batched asynchronous flash reads without per-I/O CPU work. |
| **§4 Latency Target** | 48-52% lower TPOT and 1.5-1.8x throughput vs speculative prefetching baseline (Janus). |

### `REF-MINIMAX-M4` — MiniMax-M4: Scaling Model Intelligence Under Compute Constraints

- **Authority / Date**: `primary_paper` · `2026-12-07` · MiniMax Team (arXiv:2612.11484v1)
- **Source URL**: <https://arxiv.org/html/2612.11484v1>
- **Derived Objects**: Reqs=`REQ-LAT-001`, `REQ-MOD-001`, `REQ-MOD-003`, `REQ-NPU-001` | Interfaces=`IFC-TILE-NOC` | ADR/Risk=`ADR-001`, `RISK-004`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **§1 Abstract & Overview** | 2.74T total / 66B active native multimodal MoE, 1M-token context window, 68 attention layers. |
| **§2.1 MSA2 Integration** | All 68 attention layers adopt MSA2 with 2-layer indexer lookahead (m=2); layers 0-1 omit lookahead. |
| **§2.2 Vision Encoder** | MiniMax ViT-H backbone (~631M params), dynamic-resolution 3D RoPE. |
| **§2.4.2 QAT** | Routed MoE experts use 1D block-scaled FP4; attention & shared experts use FP8 E4M3; indexer Q/K use block-scaled FP4. |
| **§2.4.3 Draft Model** | 5-layer dense DSpark speculative draft model trained jointly with detached gradients. |

### `REF-MSA2` — MiniMax Sparse Attention 2 (MSA2) Specification & Roofline Equations

- **Authority / Date**: `primary_paper` · `2026-12-04` · MiniMax (Lai et al., arXiv:2612.07395 / M4 §2.1, §3.1)
- **Source URL**: <https://arxiv.org/html/2612.11484v1>
- **Derived Objects**: Reqs=`REQ-MEM-002`, `REQ-MOD-001`, `REQ-NPU-001`, `REQ-ROOF-001`, `REQ-ROOF-002`, `REQ-ROOF-003` | Interfaces=- | ADR/Risk=`RISK-001`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **§2.1 Eq.(1)-(2)** | Shared-KV MQA: H_q=128, H_kv=1, d_h=256 (64 RoPE + 192 rotary-free V), B_k=16 tokens, k=128 blocks (2,048 tokens) -> 4,096 B FP8 block. |
| **§2.1 Eq.(3)-(6)** | Compressed multi-head indexer: H_I=16, d_I=128, 4x key pooling, max-dot scoring (no exp()), lookahead taps x'_{n-2}. |
| **§3.1 Eq.(11)-(12)** | G = H_q / H_kv = 128 yields F_MMA/IO = 2*G*(d_k+d_v)/s_KV (~404 FLOP/B exact with Q/O terms). |
| **§3.1 Eq.(13)** | Head dimension 256 (d_k=256, d_v=192) yields F_MMA/N_exp = 2*(256+192) = 896 FLOP/exp to amortize SFU softmax. |

### `REF-OCP-HBF` — OCP High Bandwidth Flash (HBF) High-Level Base Die Specification v0.7.0

- **Authority / Date**: `industry_spec` · `2026-08-03` · OCP / SK hynix, Sandisk (Ballapuram & Lee, 130 pp)
- **Source URL**: <https://news.skhynix.com/en/hbf-at-fms-2026/>
- **Derived Objects**: Reqs=`REQ-END-001`, `REQ-END-002`, `REQ-HBF-001`, `REQ-HBF-002`, `REQ-MEM-001`, `REQ-PWR-002`, `REQ-ROOF-002`, `REQ-RTL-001` | Interfaces=`IFC-TSV-16CH` | ADR/Risk=`ADR-002`, `ADR-006`, `RISK-002`, `RISK-005`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **Stack Capacity & Speed Grades** | 8-Hi/16-Hi up to 512 GB/cube; 16 channels x 16 banks over UCIe-A x64 + AXI (AoU), 256 B flits, 48/96/192 GB/s per channel (0.384 / 1.536 / 3.072 TB/s per cube). |
| **Read/Write Semantics (§5.4)** | Read 64 B-4 KiB (no 4 KiB page crossing, 2 cache buffers/bank); Write 4 KiB non-posted sequential in block with Page-0 auto-erase; direct local address & DLU striping (no internal GC). |
| **Cell Mode & PEC (§9)** | Cell mode declared Product Specific (no mandatory SLC); exposes MAXPEC/AVGPEC endurance registers (§9), per-command error codes (Tables 12/13), CSR/MMIO thermal throttling, host-managed Read-Disturb refresh. |
| **Table 33 Retention** | 85°C 24h powered retention with non-persistent power-off retention ('equivalent to HBM'). |

### `REF-PCIE-NVME` — PCIe 5.0/6.0 & NVMe 2.1/2.3 (OCP Datacenter NVMe v2.6) Storage Spec

- **Authority / Date**: `industry_spec` · `2026-08-14` · PCI-SIG / NVM Express / OCP
- **Source URL**: <https://nvmexpress.org/specifications/>
- **Derived Objects**: Reqs=`REQ-MEM-003` | Interfaces=- | ADR/Risk=`ADR-006`, `RISK-002`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **PCIe Gen5 x4 / Gen6 x4** | Gen5 x4 ~14 GB/s (8-30.72 TB, ~20 W); Gen6 x4 64 GT/s PAM4/FLIT/FEC ~28 GB/s seq read, ~6.8M IOPS (16-61.44 TB, ~25 W; Micron 9650 / Samsung PM1763 / Kioxia CM10). |
| **NVMe 2.1/2.3 FDP** | Flexible Data Placement (FDP) reduces GC overhead and stabilizes tail latency for L3 cold-KV / agent context spill (917-3,547 1M-ctx sessions). |

### `REF-PDK-ASAP7` — ASAP7 7nm FinFET Predictive PDK & OpenROAD-flow-scripts Platform

- **Authority / Date**: `open_pdk_repo` · `2026-10-26` · Arizona State Univ. / The-OpenROAD-Project (BSD-3-Clause)
- **Source URL**: <https://github.com/The-OpenROAD-Project/asap7>
- **Derived Objects**: Reqs=`REQ-GDS-001`, `REQ-PHY-001`, `REQ-PPA-001` | Interfaces=- | ADR/Risk=`ADR-003`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **Cell Libraries** | ~200 7.5-track std cells (RVT/LVT/SLVT) + FakeRAM SRAM wrappers supported in ORFS. |
| **DRC Deck** | KLayout asap7.lydrc verification available; ORFS issue #4742 notes 0.5 nm FILLERxp5 edge-gate GATE.S.1 quirk. |
| **Project Role** | Signoff PDK for 7nm HBF Base Logic Die and initial validation baseline for NPU Tile macro. |

### `REF-PDK-GT2N` — GT2N: Open-Source 2nm GAA Nanosheet PDK with BPR/BSPDN

- **Authority / Date**: `open_pdk_repo` · `2026-10-01` · Georgia Tech Naeemi Group (ISCAS 2026) / LambdaPDK
- **Source URL**: <https://github.com/siliconcompiler/lambdapdk>
- **Derived Objects**: Reqs=`REQ-GDS-002`, `REQ-PPA-001` | Interfaces=- | ADR/Risk=`ADR-003`, `RISK-003`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **Device & Metal Stack** | 3-stack GAA nanosheet, 2 widths (13/31 nm) x 5 Vt, 14 frontside metals (M0-M13) + 4 backside metals (BM1-BM4). |
| **Library Coverage** | 72 standard cells per width/Vt flavor at single TT corner (0.7V, 25C); OpenROAD BSPDN routing supported. |
| **Project Role** | Target advanced-node PDK for NPU Compute Tile macro (M2 Stage 2B). |

### `REF-PDK-INTERPOSER` — ZeroASIC Open Interposer PDK (Multi-Layer Bump Assembly)

- **Authority / Date**: `open_pdk_repo` · `2024-06-01` · ZeroASIC / SiliconCompiler LambdaPDK (Apache-2.0)
- **Source URL**: <https://github.com/siliconcompiler/lambdapdk>
- **Derived Objects**: Reqs=`REQ-PKG-001` | Interfaces=- | ADR/Risk=-

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **Stackup & Bumps** | 3ML/4ML/5ML interposer stackups for chiplet integration; paired with KLayout script for 25-38 um UCIe-A micro-bumps. |

### `REF-SKH-NAND` — SK hynix V9 (321-Layer) & V10 (375-Layer) 4D NAND CBA Disclosures

- **Authority / Date**: `vendor_disclosure` · `2026-12-01` · SK hynix Newsroom / FMS 2026 / Pascari X201P Teardown
- **Source URL**: <https://news.skhynix.com/en/hbf-at-fms-2026/>
- **Derived Objects**: Reqs=`REQ-END-001`, `REQ-HBF-001` | Interfaces=`IFC-TSV-16CH` | ADR/Risk=`ADR-004`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **V9 321L 4D TLC** | 16 KB page, 4-plane baseline, tR reduced 45 us -> 34 us via PDS/APR/PLRR, program BW 194 MB/s. |
| **V10 375L 4D NAND** | Unveiled at FMS 2026; 2.5x performance-per-watt improvement optimized for AI data center efficiency. |
| **HBF Core Die Mode** | Dual-zone adaptation: pSLC KV zone (~12 us 4 KiB read, 50k P/E) + TLC weight zone (~20 us cache-read pipelined). |

### `REF-UCIE-4` — UCIe 4.0 Specification (UCIe.mem & 64 GT/s Co-Optimized Profile)

- **Authority / Date**: `industry_spec` · `2026-11-12` · UCIe Consortium
- **Source URL**: <https://www.uciexpress.org/specifications>
- **Derived Objects**: Reqs=`REQ-PKG-001`, `REQ-UCI-001`, `REQ-UCI-002` | Interfaces=`IFC-RDI-256B`, `IFC-UCIE-MEM` | ADR/Risk=`ADR-005`

| Clause | Extracted Fact / Quantitative Basis |
| :--- | :--- |
| **Physical Layer** | Mainband 4-64 GT/s (x64 + 4 redundant data lanes, CKP/CKN/TRACK/VALID), Sideband 800 MT/s always-on. |
| **UCIe.mem Protocol** | Standardized on-package memory link between SoCs and memory logic dies targeting up to 2.5 TB/s/mm shoreline density. |
| **Co-Optimized Profile** | Streamlines link init/negotiation for co-designed chiplets with CRC/retry reliability and health monitoring. |
