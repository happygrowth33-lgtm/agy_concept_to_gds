# OpenHBF-NPU — 3-Tier Memory Architecture DSE Report (HBM4 × HBF × SSD)

> 자동 생성 파일입니다 (`python3 -m sim.arch_model.dse`).
> 탐색 공간: **총 290개 조합** → 엄격 제약(B=64 1M 적합, Interposer ≤4.0× 레티클, Shoreline OK, Zero Stall `<0.05 ms`, pkg ≤750 W, pSLC ≥3 yrs) 충족 **44개**, Pareto 2D **5개**.

![3-Tier Memory DSE Pareto Frontier](m1_memory_dse_pareto.svg)

## 1. 목적별 최적 구성 (Optimal Winners)

| 목적 / 프로필 | 최적 구성 ID | B=1 (tok/s) | B=32 (tok/s) | B=64 (tok/s) | GLM-5.3 B=32 | Sys W | BOM ($) | tok/s/$k | tok/s/W | Reticle | 1M Sessions |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Flagship Optimal (종합/가성비/성능)** | `4HBM4+6HBF-G3+2SSD-Gen5+Stripe` | **677.7** | 1728 | **2629** | 3918 | 428 W | **$12,895** | **203.9** | 6.14 | 3.57× | 917 |
| **Compact Shoreline-Safe (4× HBF)** | `4HBM4+4HBF-G3+2SSD-Gen5+Stripe` | **504.7** | 1203 | **1864** | 2859 | 327 W | **$11,156** | **167.1** | 5.70 | 3.55× | 903 |
| **Massive Agent (64 TB L3 SSD)** | `4HBM4+6HBF-G3+4SSD-Gen6+Stripe` | **677.7** | 1728 | **2629** | 3918 | 457 W | **$17,095** | **153.8** | 5.75 | 3.57× | 3547 |
| **Low-Cost ≤B=32 (최소 원가)** | `2HBM4+6HBF-G2+0SSD-None+Stripe` | **356.4** | 962 | OVF | 1954 | 302 W | **$7,877** | 122.2 (B32) | 0.00 | 3.14× | 41 |

## 2. 6대 메모리 아키타입(Archetype) 비교

| Archetype | 대표 최적 구성 | B=16/32/64 적합 | B=1 (tok/s) | B=64 (tok/s) | B=64 Stall | GLM-5.3 B=32 | Sys W | BOM ($) | Reticle | 비고 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `Pure_HBM` | `2HBM4+0HBF-None+0SSD-None` | 0/0/0 | 0.0 | 0 | OVF | 0 | 66 W | $3,665 | 1.36× | 1-Pkg 용량 부족 (최소 9-12칩 필요) |
| `HBM_SSD` | `8HBM4+0HBF-None+8SSD-Gen6` | 1/1/1 | 14.9 | 34 | 0.00 ms | 100 | 287 W | $22,003 | 3.46× | HBF 없음 → MoE/KV SSD 병목 (~77× 느림) |
| `Pure_HBF` | `0HBM4+8HBF-G3+0SSD-None` | 1/1/0 | 532.3 | 0 | OVF | 3664 | 428 W | $8,743 | 3.88× | HBM 없음 → B=64 OVF (B=32 2154 tok/s) |
| `HBF_SSD` | `0HBM4+8HBF-G3+8SSD-Gen6` | 1/1/1 | 532.3 | 3217 | 1.43 ms | 3664 | 521 W | $19,961 | 3.89× | HBM 없음 → B=64 KV stall 1.43 ms 노출 |
| `Tier2_HBM_HBF` | `8HBM4+8HBF-G3+0SSD-None+Stripe` | 1/1/0 | 1054.7 | 0 | OVF | 3832 | 569 W | $18,444 | 6.31× | B=32 OK (2607 tok/s), B=64 OVF / 6.31×R |
| `Tier3_HBM_HBF_SSD` | `4HBM4+6HBF-G3+2SSD-Gen5+Stripe` | 1/1/1 | 677.7 | 2629 | 0.00 ms | 3918 | 428 W | $12,895 | 3.57× | **Pareto 지배 — Zero Stall + 초대용량** |

## 3. Top 12 Feasible Pareto & 가성비 상위 구성 (MiniMax-M4 1M Ctx, B=64)

| Config ID | Pareto | B=1 | B=32 | B=64 | Cold-Stress B=64 (Stall) | Sys W | BOM ($) | tok/s/$k | UCIe Edge | Reticle |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `4HBM4+6HBF-G3+2SSD-Gen5+Stripe` | `2D+3D` | 677.7 | 1728 | 2629 | 1040 (148.8 ms) | 428 W | $12,895 | 203.9 | 26.4 mm | 3.57× |
| `4HBM4+6HBF-G3+2SSD-Gen5` | `-` | 448.9 | 1715 | 2613 | 1039 (148.4 ms) | 433 W | $12,895 | 202.7 | 26.4 mm | 3.57× |
| `4HBM4+6HBF-G3+4SSD-Gen5+Stripe` | `-` | 677.7 | 1728 | 2629 | 2630 (0.0 ms) | 446 W | $14,295 | 183.9 | 26.4 mm | 3.57× |
| `4HBM4+6HBF-G3+4SSD-Gen5` | `-` | 448.9 | 1715 | 2613 | 2614 (0.0 ms) | 451 W | $14,295 | 182.8 | 26.4 mm | 3.57× |
| `4HBM4+4HBF-G3+2SSD-Gen5+Stripe` | `2D+3D` | 504.7 | 1203 | 1864 | 615 (278.9 ms) | 327 W | $11,156 | 167.1 | 17.6 mm | 3.55× |
| `4HBM4+4HBF-G3+2SSD-Gen5` | `-` | 378.3 | 1197 | 1857 | 615 (278.5 ms) | 330 W | $11,156 | 166.5 | 17.6 mm | 3.55× |
| `4HBM4+6HBF-G3+4SSD-Gen6+Stripe` | `-` | 677.7 | 1728 | 2629 | 2630 (0.0 ms) | 457 W | $17,095 | 153.8 | 26.4 mm | 3.57× |
| `4HBM4+6HBF-G3+4SSD-Gen6` | `-` | 448.9 | 1715 | 2613 | 2614 (0.0 ms) | 462 W | $17,095 | 152.9 | 26.4 mm | 3.57× |
| `4HBM4+4HBF-G3+4SSD-Gen5+Stripe` | `-` | 504.7 | 1203 | 1864 | 1678 (15.2 ms) | 344 W | $12,556 | 148.5 | 17.6 mm | 3.55× |
| `4HBM4+4HBF-G3+4SSD-Gen5` | `-` | 378.3 | 1197 | 1857 | 1677 (14.9 ms) | 348 W | $12,556 | 147.9 | 17.6 mm | 3.55× |
| `4HBM4+6HBF-G2+2SSD-Gen5+Stripe` | `-` | 425.9 | 980 | 1530 | 1418 (13.3 ms) | 340 W | $11,637 | 131.5 | 13.2 mm | 3.54× |
| `4HBM4+6HBF-G2+2SSD-Gen5` | `-` | 338.4 | 976 | 1526 | 1417 (12.9 ms) | 342 W | $11,637 | 131.1 | 13.2 mm | 3.54× |

## 4. `RISK-001` 해소 검증: HBM4 확장 + Non-Routed FP8 Dual-Striping

| Config ID | Dual-Stripe | B=1 (tok/s) | B=32 (tok/s) | B=64 (tok/s) | B=64 적합 | BOM ($) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `2HBM4+4HBF-G2+0SSD-None` | `OFF` | **190.2** | 0 | 0 | `False` | $6,556 |
| `2HBM4+4HBF-G3+0SSD-None` | `OFF` | **246.4** | 0 | 0 | `False` | $7,397 |
| `4HBM4+4HBF-G3+2SSD-Gen5` | `OFF` | **378.3** | 1197 | 1857 | `True` | $11,156 |
| `4HBM4+4HBF-G3+2SSD-Gen5+Stripe` | `ON` | **504.7** | 1203 | 1864 | `True` | $11,156 |
| `4HBM4+6HBF-G3+2SSD-Gen5` | `OFF` | **448.9** | 1715 | 2613 | `True` | $12,895 |
| `4HBM4+6HBF-G3+2SSD-Gen5+Stripe` | `ON` | **677.7** | 1728 | 2629 | `True` | $12,895 |

## 5. Cold-Burst 최악 스트레스 분석 및 Jalapeño 10칩 클러스터 대비

- **Cold-Burst Stress 조건 (B=64)**: HBM 적중률 `50%`, HBF 적중률 `단순 용량 비례(시간 지역성 보너스 제거)` 가정 시, `L3 SSD`로 매 레이어 1,800–3,000개 랜덤 4 KiB 블록이 흘러갑니다. `4× HBM4 + 6× HBF-G3 + 2× Gen5 SSD`는 정상 LRU에서는 **Zero Stall (`0.00 ms`)** 이나 최악 Cold-Burst에서는 SSD Queueing 지연이 노출되므로, **대규모 랜덤 멀티에이전트 서버**에는 `4× Gen6 SSD` (`massive_agent_optimal`, 64 TB, ~3,547 세션) 또는 `8× Gen6 SSD` 조합을 권장합니다.
- **Jalapeño-Class 10칩 클러스터 대비**: `Jalapeno-Class 10-Chip (60x HBM4)` (`2319 GB` HBM4, `5500 W` 실측 추정 / `7000 W` 정격, BOM `~$80,000`) 대비 **`4HBM4+6HBF-G3+2SSD-Gen5+Stripe`** 는 **약 6.2× 저렴한 BOM** 과 **약 12.8× 낮은 전력** 으로 단일 패키지 2.74T / 1M 컨텍스트 64세션을 수용합니다.

> **분석용 BOM 가정 (2026 추정)**: NPU 2nm `400 mm²` 기준 `$1,200`, HBM4 `$1,100/stack`, HBF-G2 `$650/stack` / HBF-G3 `$850/stack`, 2.5D Interposer `250 + 0.12·A·(A/2500)^0.7`, PCIe Gen5 8TB SSD `$700/ea`, Gen6 16TB SSD `$1,400/ea`. 실제 양산 단가는 공급 계약에 따라 변동됩니다.
