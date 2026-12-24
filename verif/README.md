# Verification Directory (Planned for Milestone 1)

이 디렉터리는 Milestone 1(M1)에서 구축될 **Verilator RTL 시뮬레이션 및 Python Golden Model Co-Simulation** 테스트벤치를 위해 예약되어 있습니다.

## 예정 검증 구성

- **Unit Testbenches**: UCIe 256B Flit pack/unpack, CRC 및 retry 복구, 4 KiB KV coalescing, multi-plane scheduler 경합 처리, FP4/FP8 Systolic MAC 정확도.
- **System Chiplet Co-Sim**: `npu_tile` ↔ `ucie_d2d_adapter` ↔ `hbf_base_die` ↔ `skhynix_nand_16hi_behav` 전체 링크를 연결하여 `MSA2` 2-layer lookahead prefetch (`HBF_KV_PREFETCH_BATCH`) 및 MoE expert streaming (`HBF_EXPERT_STREAM_RD`) 동작을 검증.
- **Tooling**: Verilator 5.x (lint + cycle-accurate C++ harness), Icarus Verilog 호환성 확인(선택), GitHub Actions 자동 회귀 테스트.
