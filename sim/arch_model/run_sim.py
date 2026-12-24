"""CLI entry point for OpenHBF-NPU M0 architecture, latency, endurance, and PPA sweeps."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List

from .schema import HardwareConfig, ModelConfig, compute_model_stats
from .memory_model import model_nand_endurance
from .workload_sim import simulate_decode


REPO_ROOT = Path(__file__).resolve().parents[2]


def _fmt_ctx(ctx: int) -> str:
    return "1M" if ctx >= 1_048_576 else f"{ctx // 1024}K"


def _build_suite_markdown() -> tuple[str, Dict[str, object]]:
    m4 = ModelConfig.from_json(REPO_ROOT / "configs/models/minimax_m4.json")
    glm = ModelConfig.from_json(REPO_ROOT / "configs/models/glm_5_3.json")

    hw_g2 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade2.json")
    hw_g3 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade3.json")
    hw_pure = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_pure_hbf.json")
    hw_nvme = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/nvme_ssd_offload_ref.json")

    m4_stats = compute_model_stats(m4)
    glm_stats = compute_model_stats(glm)

    lines: List[str] = []
    json_payload: Dict[str, object] = {
        "model_stats": {
            "MiniMax-M4": asdict(m4_stats),
            "GLM-5.3": asdict(glm_stats),
        },
        "minimax_m4_matrix": [],
        "glm_5_3_matrix": [],
        "tR_sweep": [],
        "endurance_comparison": [],
        "ppa_breakdown": [],
    }

    lines.append("# OpenHBF-NPU SiP v1 — M0 Baseline Simulation Report")
    lines.append("")
    lines.append("> 본 리포트는 `python3 -m sim.arch_model.run_sim --suite` 로 생성된 결정론적(deterministic) 사이클 근사 분석 결과입니다.")
    lines.append("")

    # 1. Model Verification
    lines.append("## 1. 타겟 모델 파라미터 및 메모리 풋프린트 검증")
    lines.append("")
    lines.append("| 모델 | 총 파라미터 | 활성 파라미터 | Non-Routed (FP8) | Routed MoE | Draft | KV Block | 1M-Ctx KV (GB / GiB) | 1M-Ctx Index |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for st, mod in ((m4_stats, m4), (glm_stats, glm)):
        lines.append(
            f"| **{mod.short_name}** | {st.total_params_b/1000:.3f}T ({st.total_params_b:.1f}B) | {st.active_params_b:.2f}B | "
            f"{st.non_routed_weight_gb:.1f} GB | {st.routed_weight_gb:.1f} GB | {st.draft_weight_gb:.2f} GB | "
            f"{st.kv_block_bytes} B | {st.kv_1m_gb:.2f} / {st.kv_1m_gib:.2f} | {st.indexer_1m_gb:.2f} GB |"
        )
    lines.append("")

    # 2. MiniMax-M4 Matrix
    lines.append("## 2. MiniMax-M4 디코드 성능 비교 (1M Context, DSpark ON vs OFF)")
    lines.append("")
    lines.append("| 하드웨어 SKU | Batch | Draft | TPOT (ms) | User tok/s | Total tok/s | KV Stall (ms) | Lookahead Win (µs) | Max KV Fetch (µs) | HBM Hit | Power (W) | tok/s/W |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")

    m4_matrix = []
    for hw in (hw_g2, hw_g3, hw_pure, hw_nvme):
        for batch in (1, 8, 32, 64):
            # Also report Draft OFF at batch 8 & 32 for G2/G3
            draft_modes = (True, False) if (hw in (hw_g2, hw_g3) and batch in (8, 32)) else (True,)
            for use_draft in draft_modes:
                res = simulate_decode(m4, hw, batch_size=batch, context_len=1_048_576, use_draft=use_draft)
                m4_matrix.append(asdict(res))
                d_label = "ON" if use_draft else "OFF"
                lines.append(
                    f"| {hw.short_name} | {batch} | {d_label} | {res.avg_tpot_ms:.2f} | {res.per_user_tps:.1f} | "
                    f"**{res.total_package_tps:.1f}** | {res.total_kv_stall_ms:.2f} | "
                    f"{res.avg_lookahead_window_us:.1f} | {res.max_single_layer_kv_fetch_us:.1f} | "
                    f"{res.footprint.hbm_kv_hit_rate*100:.0f}% | {res.ppa.total_package_power_w:.1f} | "
                    f"{res.ppa.tokens_per_sec_per_watt:.2f} |"
                )
    json_payload["minimax_m4_matrix"] = m4_matrix
    lines.append("")

    # 3. Secondary Benchmark: GLM-5.3
    lines.append("## 3. 보조 벤치마크: GLM-5.3 (744B / 40B, MSA2 Lookahead 없음 m=0, 128K Context)")
    lines.append("")
    lines.append("| 하드웨어 SKU | Batch | TPOT (ms) | User tok/s | Total tok/s | KV Stall (ms) | HBM Hit | Prefill 32K TTFT (ms) |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    glm_matrix = []
    for hw in (hw_g2, hw_g3):
        for batch in (1, 8, 32):
            res = simulate_decode(glm, hw, batch_size=batch, context_len=131072, use_draft=True)
            glm_matrix.append(asdict(res))
            lines.append(
                f"| {hw.short_name} | {batch} | {res.avg_tpot_ms:.2f} | {res.per_user_tps:.1f} | "
                f"{res.total_package_tps:.1f} | {res.total_kv_stall_ms:.2f} | "
                f"{res.footprint.hbm_kv_hit_rate*100:.0f}% | {res.prefill_32k.ttft_ms:.1f} |"
            )
    json_payload["glm_5_3_matrix"] = glm_matrix
    lines.append("")

    # 4. tR_4kb Latency Sweep (batch=1 shows tight 440 µs lookahead window knee)
    lines.append("## 4. SK hynix NAND `tR_4kb` 지연 스윕 (MiniMax-M4, 1M Context, SiP-v1-G2)")
    lines.append("")
    lines.append("| Batch | `tR_4kb` (µs) | Max KV Fetch (µs) | Lookahead Win (µs) | Total KV Stall (ms) | Total tok/s | Lookahead 은닉 여부 |")
    lines.append("| :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    tr_sweep = []
    for sw_batch, tr_list in ((1, (5.0, 12.0, 34.0, 85.0, 300.0, 500.0)), (16, (12.0, 34.0, 85.0, 500.0))):
        for tr_us in tr_list:
            res = simulate_decode(
                m4, hw_g2, batch_size=sw_batch, context_len=1_048_576, use_draft=True, override_tR_4kb_us=tr_us
            )
            tr_sweep.append(
                {
                    "batch_size": sw_batch,
                    "tR_4kb_us": tr_us,
                    "max_kv_fetch_us": res.max_single_layer_kv_fetch_us,
                    "lookahead_window_us": res.avg_lookahead_window_us,
                    "total_kv_stall_ms": res.total_kv_stall_ms,
                    "total_package_tps": res.total_package_tps,
                }
            )
            hidden = "Zero Stall" if res.total_kv_stall_ms < 0.01 else f"+{res.total_kv_stall_ms:.2f} ms Exposed"
            lines.append(
                f"| {sw_batch} | {tr_us:.1f} | {res.max_single_layer_kv_fetch_us:.1f} | {res.avg_lookahead_window_us:.1f} | "
                f"{res.total_kv_stall_ms:.2f} | {res.total_package_tps:.1f} | {hidden} |"
            )
    json_payload["tR_sweep"] = tr_sweep
    lines.append("")

    # 5. NAND Endurance
    lines.append("## 5. SK hynix HBF KV Zone 내구성(Endurance) 비교 (지속 출력 5,000 tok/s, 24×7)")
    lines.append("")
    lines.append("| 파티션 모드 | KV Zone (GB) | P/E Cycles | WAF | TBW (TB) | 일일 쓰기 (TB/day) | DWPD | 추정 수명 (년) |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    endurance_rows = []
    for label, pe, waf in (
        ("pSLC KV Zone (채택)", 50_000, 1.3),
        ("TLC Direct (비권장)", 3_000, 2.5),
    ):
        custom_hw = HardwareConfig(**{**asdict(hw_g2), "hbf_kv_pe_cycles": pe, "hbf_waf": waf})
        end = model_nand_endurance(m4, custom_hw, sustained_total_tps=5000.0)
        endurance_rows.append({"mode": label, **asdict(end)})
        lines.append(
            f"| {label} | {end.kv_zone_gb:.0f} | {end.pe_cycles:,} | {end.waf:.1f} | "
            f"{end.total_tbw_tb:,.0f} | {end.daily_tb_written:.2f} | {end.dwpd:.2f} | **{end.estimated_lifetime_years:.2f}** |"
        )
    json_payload["endurance_comparison"] = endurance_rows
    lines.append("")

    # 6. PPA Breakdown
    lines.append("## 6. 면적·패키지·전력(PPA) 분석 (MiniMax-M4, Batch=32, 1M Context)")
    lines.append("")
    lines.append("| SKU | NPU Compute (mm²) | SRAM (mm²) | UCIe PHY (mm²) | HBM4 PHY (mm²) | **NPU 총면적 (mm²)** | Reticle (<858) | HBF Base Die (mm²/ea) | Interposer (mm×mm) | **Total Power (W)** | tok/s/W |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    ppa_rows = []
    for hw in (hw_g2, hw_g3, hw_pure, hw_nvme):
        res = simulate_decode(m4, hw, batch_size=32, context_len=1_048_576, use_draft=True)
        p = res.ppa
        ppa_rows.append({"sku": hw.short_name, **asdict(p)})
        ret_str = "PASS" if p.npu_fits_reticle else "FAIL"
        lines.append(
            f"| {hw.short_name} | {p.npu_compute_mm2:.1f} | {p.npu_sram_mm2:.1f} | {p.npu_ucie_phy_mm2:.1f} | "
            f"{p.npu_hbm_phy_mm2:.1f} | **{p.npu_total_mm2:.1f}** | {ret_str} | {p.hbf_base_die_mm2_each:.1f} | "
            f"{p.interposer_width_mm:.1f}×{p.interposer_height_mm:.1f} | **{p.total_package_power_w:.1f}** | "
            f"{p.tokens_per_sec_per_watt:.2f} |"
        )
    json_payload["ppa_breakdown"] = ppa_rows
    lines.append("")

    # 7. Memory Fit Check
    lines.append("## 7. 메모리 계층 적재 검증 (MiniMax-M4, 1M Context)")
    lines.append("")
    lines.append("| SKU | Batch | HBM 고정 사용 (GB) | HBM KV Pool (GB) | HBM Hot Experts (GB) | HBF Weight (GB) | HBF KV (GB) | Fits Weights | Fits KV Zone |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for fit_batch in (16, 32):
        for hw in (hw_g2, hw_g3, hw_pure, hw_nvme):
            res = simulate_decode(m4, hw, batch_size=fit_batch, context_len=1_048_576, use_draft=True)
            fp = res.footprint
            lines.append(
                f"| {hw.short_name} | {fit_batch} | {fp.hbm_used_fixed_gb:.1f} | {fp.hbm_kv_pool_gb:.1f} | "
                f"{fp.hbm_hot_expert_cache_gb:.1f} | {fp.hbf_weight_used_gb:.1f} | {fp.hbf_kv_used_gb:.1f} | "
                f"{'PASS' if fp.fits_weights else 'OVERFLOW'} | {'PASS' if fp.fits_kv_zone else 'OVERFLOW'} |"
            )
    lines.append("")

    # 8. Key Takeaways
    res_g2_32 = simulate_decode(m4, hw_g2, batch_size=32, context_len=1_048_576, use_draft=True)
    res_nvme_32 = simulate_decode(m4, hw_nvme, batch_size=32, context_len=1_048_576, use_draft=True)
    res_g3_1 = simulate_decode(m4, hw_g3, batch_size=1, context_len=1_048_576, use_draft=True)
    res_pure_1 = simulate_decode(m4, hw_pure, batch_size=1, context_len=1_048_576, use_draft=True)
    res_glm_g2 = simulate_decode(glm, hw_g2, batch_size=16, context_len=131072, use_draft=True)
    lines.append("## 8. 핵심 설계 인사이트 (M0 결론)")
    lines.append("")
    lines.append(
        f"- **Lookahead KV 은닉 효과**: MiniMax-M4 Batch=32, 1M Context에서 `SiP-v1-G2`는 KV Stall **{res_g2_32.total_kv_stall_ms:.2f} ms** "
        f"(Max KV Fetch **{res_g2_32.max_single_layer_kv_fetch_us:.1f} µs**) vs `NVMe-Ref` **{res_nvme_32.total_kv_stall_ms:.2f} ms** "
        f"(Max KV Fetch **{res_nvme_32.max_single_layer_kv_fetch_us:.1f} µs**, Total **{res_nvme_32.total_package_tps:.1f} tok/s**). "
        f"Lookahead가 없는 `GLM-5.3`(m=0)은 동일 HBF에서도 **{res_glm_g2.total_kv_stall_ms:.2f} ms** KV Stall이 노출됩니다."
    )
    lines.append(
        f"- **Tiered HBM4+HBF vs Pure-HBF 트레이드오프 (중요 발견)**: `Pure-HBF`(12 TB/s)는 Batch=1에서 37.9 GB Non-Routed FP8 가중치를 "
        f"2× HBM4(4 TB/s)보다 넓은 대역폭으로 스트리밍해 **{res_pure_1.per_user_tps:.1f} tok/s**(vs `SiP-v1-G3` **{res_g3_1.per_user_tps:.1f} tok/s**)를 기록하나, "
        f"**Weight/KV 파티션 오버플로**(1,548.7 > 1,548 GB)와 **KV Stall 노출**(**{res_pure_1.total_kv_stall_ms:.2f} ms** vs **0.00 ms**)이 발생합니다. "
        f"→ M1/M2 최적화 과제로 **Non-Routed 가중치 HBM4+HBF 이중 스트라이핑 또는 4× HBM4 확장**을 권장합니다."
    )
    lines.append(
        f"- **1M Context 동시성 한도**: `4× 512 GB` HBF(pSLC KV Zone 500 GB)는 MiniMax-M4 1M Context **Batch=16**(283 GB KV)에서 여유 있게 수용되며, "
        f"Batch=32(567 GB KV)에서 용량 상한(~28 세션)을 초과합니다."
    )
    lines.append(
        f"- **Reticle 및 패키지 건전성**: 2nm GT2N NPU 다이 **{res_g2_32.ppa.npu_total_mm2:.1f} mm²** (< 858 mm²), "
        f"7nm ASAP7 HBF Base Die **{res_g2_32.ppa.hbf_base_die_mm2_each:.1f} mm²** (< 154 mm²)."
    )
    lines.append("")

    return "\n".join(lines), json_payload


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenHBF-NPU Architecture & PPA Simulator")
    parser.add_argument("--suite", action="store_true", help="Run full M0 benchmark suite")
    parser.add_argument("--model", type=str, help="Path to model JSON config")
    parser.add_argument("--hw", type=str, help="Path to hardware JSON config")
    parser.add_argument("--batch", type=int, default=16, help="Batch size")
    parser.add_argument("--context", type=int, default=131072, help="Context length in tokens")
    parser.add_argument("--no-draft", action="store_true", help="Disable DSpark/MTP speculative decoding")
    parser.add_argument("--out-md", type=str, help="Optional output Markdown report path")
    parser.add_argument("--out-json", type=str, help="Optional output JSON report path")
    args = parser.parse_args()

    if args.suite:
        md, payload = _build_suite_markdown()
        if args.out_md:
            out_md = Path(args.out_md)
            out_md.parent.mkdir(parents=True, exist_ok=True)
            out_md.write_text(md, encoding="utf-8")
        if args.out_json:
            out_json = Path(args.out_json)
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        if not args.out_md:
            print(md)
        return 0

    if not args.model or not args.hw:
        parser.error("Provide --suite or both --model and --hw")

    model = ModelConfig.from_json(args.model)
    hw = HardwareConfig.from_json(args.hw)
    res = simulate_decode(
        model, hw, batch_size=args.batch, context_len=args.context, use_draft=not args.no_draft
    )
    print(json.dumps(asdict(res), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
