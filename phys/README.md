# Physical Design Directory (Planned for Milestone 2)

이 디렉터리는 Milestone 2(M2)에서 실행될 **Multi-PDK OpenROAD RTL-to-GDSII 및 2.5D Interposer 어셈블리** 플로우를 위해 예약되어 있습니다.

## 예정 플로우 구성

```text
phys/
├── asap7/        # ASAP7 (7nm FinFET) — HBF Base Logic Die 및 NPU 검증 매크로 OpenROAD-flow-scripts + KLayout DRC
├── gt2n/         # GT2N (2nm GAAFET Nanosheet + BSPDN) — NPU Compute Tile OpenROAD/LambdaPDK 플로우
├── interposer/   # 2.5D Silicon Interposer — NPU + 4× HBF + 2× HBM4 + UCIe-A micro-bump GDSII 어셈블리
└── releases/     # 커밋 가능한 최종 스냅샷 (요약 리포트, 레이아웃 PNG, 선택적 소형 매크로 GDS)
```

자세한 PDK 전략 및 매크로 스케일링 원칙은 [05_pdk_and_gds_strategy.md](../docs/architecture/05_pdk_and_gds_strategy.md)를 참고하세요.
