# RTL Directory (Planned for Milestone 1)

이 디렉터리는 Milestone 1(M1)에서 구현될 **Parameterized SystemVerilog RTL** 소스를 담기 위해 예약되어 있습니다.

## 예정 모듈 계층 구조

```text
rtl/
├── common/           # FP4(E2M1)/FP8(E4M3) 산술 코어, Sync/Async FIFO, CRC-16/32, Arbiter
├── ucie/             # UCIe 4.0 (UCIe.mem) 256B Flit Packer, D2D Adapter, RDI Interface, Sideband FSM
├── hbf_base_die/     # 7nm ASAP7 HBF Base Logic Die: Lookahead Coalescer, 16-ch TSV Scheduler, ECC-Lite, SRAM Cache
└── npu_tile/         # 2nm GT2N NPU Tile: Systolic Array(FP4/FP8), MSA2 Indexer/Top-K, Vector/SFU, DMA/NoC Bridge
```

인터페이스 및 프로토콜 규격은 아래 아키텍처 스펙 문서를 따릅니다:
- [01_system_architecture.md](../docs/architecture/01_system_architecture.md)
- [02_ucie_protocol_spec.md](../docs/architecture/02_ucie_protocol_spec.md)
- [03_hbf_base_die_spec.md](../docs/architecture/03_hbf_base_die_spec.md)
- [04_npu_tile_spec.md](../docs/architecture/04_npu_tile_spec.md)
