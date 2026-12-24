# OpenHBF v3 Realistic OCP HBF v0.7.0 Physics Audit & DSE

## 1. 물리 모델 전제 (OCP HBF v0.7.0 + HBFresh)

- **NAND Read / Refresh 에너지**: `6.5 pJ/bit` (Read) / `40.0 pJ/bit` (Refresh Program)
- **Read-Disturb Refresh**: TLC (`3k P/E`, `768 pg/blk`, `R=10^5`, `whole_block`) vs Full-SLC (`100k P/E`, `256 pg/blk`, `R=10^6`, `tR=5 µs` / `7 µs` weight)
- **HBFresh 선택적 리프레시**: `selective_hbfresh` (`4.2×` P/E 마모 절감, `arXiv:2611.36929`)
- **열 제한 (Thermal Ceiling)**: 스택당 `80.0 W` 정상 상태 (`_bw_scale` 3-회 수렴 루프)
- **Zipf MoE Hot-Expert 캐시**: `alpha=1.1`, `4HBM4` 시 `r=90 GB` / `6HBM4` 시 `r=200 GB` HBM4 예약
- **생존 조건**: B=64 1M 적재, Shoreline PASS, Reticle `≤ 4.0×`, Pkg Power `≤ 750 W`, HBF `≤ 80.5 W/stk`, 수명 `≥ 5.0 yr`, KV Stall `≤ 0.05 ms`

평가 조합 **60개** 중 **29개** 생존 (`dual_slc`: 15, 비스로틀링 Cool: 6).

## 2. Progressive Physics Audit (`4HBM4+6HBF-G3+2SSD-Gen5+Stripe`, B=64 1M)

| 단계 | 구성 | Cell / Refresh | B=64 TPS | Pkg W | W/stk | Thr (ratio) | 수명 (yr) | 병목 | RD Erase/d | Hot Hit | BOM ($) |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| A | Optimistic v2 (no RD, nominal W) | `dual_zone_tlc_pslc` / `selective_hbfresh` | 2,628.7 | 410.8 | 31.8 | NO | **19.99** | `kv_write` | 0.0 | 0.0% | $12,895 |
| B | Realistic TLC + RD (whole_block) | `dual_zone_tlc_pslc` / `whole_block` | 1,363.6 | 627.0 | 80.0 | YES (0.47) | **0.00** | `read_disturb` | 3399.7 | 0.0% | $12,895 |
| C | Full-SLC + RD (whole_block) | `full_slc` / `whole_block` | 1,422.0 | 630.4 | 80.0 | YES (0.49) | **4.64** | `read_disturb` | 58.1 | 0.0% | $12,895 |
| D | Full-SLC + HBFresh (4.2x) | `full_slc` / `selective_hbfresh` | 1,423.6 | 630.5 | 80.0 | YES (0.49) | **18.57** | `read_disturb` | 13.8 | 0.0% | $12,895 |
| E | Full-SLC + HBFresh + Zipf (r=90 GB) | `full_slc` / `selective_hbfresh` | 2,646.3 | 720.9 | 80.3 | YES (0.54) | **17.60** | `read_disturb` | 13.9 | 64.6% | $12,895 |

## 3. v3 대표 우승 구성

| 역할 | Config ID | B=1 TPS | B=64 TPS | GLM B=32 | Pkg W | W/stk | Thr | 수명 (yr) | Stall (ms) | Reticle | BOM ($) | tok/s/$k |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Flagship (`SiP-v3-Real`) | `4HBM4+6HBF-G2+2SSD-Gen5+dual_slc+Stripe` | 528.0 | **2,609.3** | 2,832.8 | 717.7 | 80.1 | YES (0.99) | 17.85 | 0.000 | 3.54× | $11,637 | **224.2** |
| Unthrottled Cool SKU | `4HBM4+6HBF-G1+2SSD-Gen5+dual_slc+Stripe` | 478.7 | **1,444.2** | 1,564.5 | 442.9 | 46.9 | NO | 32.43 | 0.000 | 3.53× | $11,008 | **131.2** |
| Compact Low-Power (4× HBF) | `4HBM4+4HBF-G2+2SSD-Gen5+weight_only_slc+Stripe` | 499.1 | **1,746.1** | 887.6 | 501.3 | 80.1 | YES (0.93) | 20.03 | 0.000 | 3.53× | $10,318 | **169.2** |

## 4. 상위 생존 구성 (Top 10 by `tok/s/$k`)

| Config ID | KV Mode | B=64 TPS | Pkg W | W/stk | Thr | 수명 (yr) | BOM ($) | tok/s/$k |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `4HBM4+6HBF-G2+2SSD-Gen5+weight_only_slc+Stripe` | `weight_only_slc` | 2,609.8 | 717.7 | 80.1 | Y (0.99) | 20.02 | $11,637 | 224.3 |
| `4HBM4+6HBF-G2+2SSD-Gen5+dual_slc+Stripe` | `dual_slc` | 2,609.3 | 717.7 | 80.1 | Y (0.99) | 17.85 | $11,637 | 224.2 |
| `4HBM4+6HBF-G3+2SSD-Gen5+dual_slc+Stripe` | `dual_slc` | 2,646.3 | 720.9 | 80.3 | Y (0.54) | 17.60 | $12,895 | 205.2 |
| `4HBM4+6HBF-G2+4SSD-Gen5+weight_only_slc+Stripe` | `weight_only_slc` | 2,609.8 | 717.7 | 80.1 | Y (0.99) | 20.02 | $13,037 | 200.2 |
| `4HBM4+6HBF-G2+4SSD-Gen5+dual_slc+Stripe` | `dual_slc` | 2,609.3 | 717.7 | 80.1 | Y (0.99) | 17.85 | $13,037 | 200.1 |
| `4HBM4+6HBF-G3+4SSD-Gen5+weight_only_slc+Stripe` | `weight_only_slc` | 2,646.9 | 720.9 | 80.3 | Y (0.54) | 19.73 | $14,295 | 185.2 |
| `4HBM4+6HBF-G3+4SSD-Gen5+dual_slc+Stripe` | `dual_slc` | 2,646.3 | 720.9 | 80.3 | Y (0.54) | 17.60 | $14,295 | 185.1 |
| `4HBM4+4HBF-G2+2SSD-Gen5+weight_only_slc+Stripe` | `weight_only_slc` | 1,746.1 | 501.3 | 80.1 | Y (0.93) | 20.03 | $10,318 | 169.2 |
| `4HBM4+4HBF-G2+2SSD-Gen5+dual_slc+Stripe` | `dual_slc` | 1,745.7 | 501.3 | 80.1 | Y (0.93) | 17.86 | $10,318 | 169.2 |
| `4HBM4+6HBF-G2+4SSD-Gen6+weight_only_slc+Stripe` | `weight_only_slc` | 2,609.8 | 717.7 | 80.1 | Y (0.99) | 20.02 | $15,837 | 164.8 |

## 5. 핵심 통찰

- **TLC Read-Disturb 붕괴**: 현실 `6.5 pJ/bit` + `R=10^5` TLC 환경에서는 `whole_block` 리프레시 마모로 수명이 **0.00 yr (약 1~2일)** 수준으로 붕괴한다.
- **Full-SLC + HBFresh 필수**: Full-SLC (`R=10^6`, `100k P/E`)만으로도 `4.64 yr`로 5년 기준에 미달하며, **HBFresh 선택적 리프레시 (`4.2×`)**를 결합해야 **17~20 yr** 수준을 확보한다.
- **G2/G1이 현실 전력 예산에서 경쟁력 확보**: `6.5 pJ/bit`에서 G2 (`1.6 TB/s/stk`)와 G3 (`3.0 TB/s/stk`) 모두 `80 W/stack` 열 상한에 클램프된다. 따라서 G2/G1 기반 `SiP-v3-Real`이 G3 대비 대역폭 낭비 없이 BOM을 크게 절감하고, Zipf Hot-Expert 캐시로 HBF 트래픽을 흡수해 B=64 처리량을 유지한다.
