"""Hierarchical multi-tier Roofline model and pure-Python Log-Log SVG generator."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .schema import HardwareConfig, ModelConfig, compute_model_stats

REPO_ROOT = Path(__file__).resolve().parents[2]
L0_SRAM_BW_TBS = 64.0  # 64 tiles x 1 TB/s local SRAM aggregate


@dataclass(frozen=True)
class RooflineCeiling:
    tier: str
    bw_tbs: float
    ridge_fp4_flop_per_byte: float
    ridge_fp8_flop_per_byte: float


@dataclass(frozen=True)
class KernelRooflinePoint:
    model_name: str
    hw_name: str
    mode: str
    batch_size: int
    effective_tokens: float
    kernel: str
    precision: str
    memory_tier: str
    flops: float
    bytes_moved: float
    oi_flop_per_byte: float
    compute_roof_tflops: float
    bw_roof_tbs: float
    ridge_point: float
    attainable_tflops: float
    bound_type: str
    pct_of_compute_peak: float
    sfu_flops_per_exp: Optional[float] = None


@dataclass(frozen=True)
class RooflineAnalysis:
    model_name: str
    hw_name: str
    peak_fp4_tflops: float
    peak_fp8_tflops: float
    eff_fp4_tflops: float
    eff_fp8_tflops: float
    ceilings: List[RooflineCeiling]
    points: List[KernelRooflinePoint]


def _expected_unique_experts(num_experts: int, top_k: int, batch_tokens: float) -> float:
    if batch_tokens <= 0:
        return 0.0
    p_not_picked = max(0.0, 1.0 - (top_k / num_experts))
    return num_experts * (1.0 - (p_not_picked ** batch_tokens))


def compute_hardware_ceilings(hw: HardwareConfig) -> Tuple[float, float, List[RooflineCeiling]]:
    """Compute effective FP4/FP8 compute roofs and L0/L1/L2 bandwidth ceilings + ridge points."""
    eff_fp4 = hw.npu_peak_tflops_fp4 * hw.npu_compute_efficiency
    eff_fp8 = hw.npu_peak_tflops_fp8 * hw.npu_compute_efficiency

    ceilings: List[RooflineCeiling] = [
        RooflineCeiling(
            tier="L0_SRAM",
            bw_tbs=L0_SRAM_BW_TBS,
            ridge_fp4_flop_per_byte=eff_fp4 / L0_SRAM_BW_TBS,
            ridge_fp8_flop_per_byte=eff_fp8 / L0_SRAM_BW_TBS,
        )
    ]
    if hw.hbm_stacks > 0:
        hbm_tbs = max(1e-6, hw.hbm_eff_bw_gbs / 1000.0)
        ceilings.append(
            RooflineCeiling(
                tier="L1_HBM4",
                bw_tbs=hbm_tbs,
                ridge_fp4_flop_per_byte=eff_fp4 / hbm_tbs,
                ridge_fp8_flop_per_byte=eff_fp8 / hbm_tbs,
            )
        )
    if hw.hbf_stacks > 0:
        hbf_tbs = max(1e-6, hw.effective_hbf_sustained_bw_gbs / 1000.0)
        tier_name = "L2_NVMe" if hw.is_nvme_offload else "L2_HBF"
        ceilings.append(
            RooflineCeiling(
                tier=tier_name,
                bw_tbs=hbf_tbs,
                ridge_fp4_flop_per_byte=eff_fp4 / hbf_tbs,
                ridge_fp8_flop_per_byte=eff_fp8 / hbf_tbs,
            )
        )
    if hw.has_l3_ssd:
        ssd_tbs = max(1e-6, hw.ssd_eff_bw_gbs / 1000.0)
        ceilings.append(
            RooflineCeiling(
                tier="L3_NVMe_SSD",
                bw_tbs=ssd_tbs,
                ridge_fp4_flop_per_byte=eff_fp4 / ssd_tbs,
                ridge_fp8_flop_per_byte=eff_fp8 / ssd_tbs,
            )
        )
    return eff_fp4, eff_fp8, ceilings


def _make_point(
    model: ModelConfig,
    hw: HardwareConfig,
    mode: str,
    batch_size: int,
    eff_tokens: float,
    kernel: str,
    precision: str,
    memory_tier: str,
    flops: float,
    bytes_moved: float,
    compute_roof_tflops: float,
    bw_roof_tbs: float,
    sfu_flops_per_exp: Optional[float] = None,
) -> KernelRooflinePoint:
    oi = flops / max(1.0, bytes_moved)
    ridge = compute_roof_tflops / max(1e-6, bw_roof_tbs)
    bw_attainable = oi * bw_roof_tbs
    attainable = min(compute_roof_tflops, bw_attainable)
    bound = "compute_bound" if oi >= ridge else "memory_bound"
    pct_peak = (attainable / max(1e-6, compute_roof_tflops)) * 100.0
    return KernelRooflinePoint(
        model_name=model.short_name,
        hw_name=hw.short_name,
        mode=mode,
        batch_size=batch_size,
        effective_tokens=eff_tokens,
        kernel=kernel,
        precision=precision,
        memory_tier=memory_tier,
        flops=flops,
        bytes_moved=bytes_moved,
        oi_flop_per_byte=oi,
        compute_roof_tflops=compute_roof_tflops,
        bw_roof_tbs=bw_roof_tbs,
        ridge_point=ridge,
        attainable_tflops=attainable,
        bound_type=bound,
        pct_of_compute_peak=pct_peak,
        sfu_flops_per_exp=sfu_flops_per_exp,
    )


def analyze_roofline(
    model: ModelConfig,
    hw: HardwareConfig,
    context_len: int = 1_048_576,
    modes: Optional[List[Tuple[int, str, bool]]] = None,
) -> RooflineAnalysis:
    """Compute per-layer kernel Roofline points across decode batches and 32K prefill."""
    if modes is None:
        modes = [
            (1, "Decode B=1", True),
            (8, "Decode B=8", True),
            (32, "Decode B=32", True),
            (64, "Decode B=64", True),
            (128, "Decode B=128", True),
            (32768, "Prefill 32K", False),
        ]

    stats = compute_model_stats(model)
    eff_fp4, eff_fp8, ceilings = compute_hardware_ceilings(hw)
    bw_map = {c.tier: c.bw_tbs for c in ceilings}
    l2_tier = "L2_NVMe" if hw.is_nvme_offload else "L2_HBF"
    l1_tier = "L1_HBM4" if "L1_HBM4" in bw_map else l2_tier
    l1_bw = bw_map[l1_tier]
    l2_bw = bw_map[l2_tier]

    d = model.hidden_size
    selected_tokens = model.sparse_topk_blocks * model.kv_block_tokens
    attn_proj_params = stats.attn_params_per_layer_m * 1e6
    shared_params = stats.shared_expert_params_per_layer_m * 1e6
    expert_params = stats.routed_expert_params_m * 1e6
    expert_bytes = expert_params * model.routed_weight_bytes_per_param

    points: List[KernelRooflinePoint] = []

    for batch_size, mode_label, is_decode in modes:
        b_eff = batch_size * model.draft_avg_accepted_tokens if is_decode else float(batch_size)
        is_m4 = model.attention_type == "MSA2"

        # 1. QKV + O projection (FP8, L1 HBM4)
        proj_flops = 2.0 * attn_proj_params * b_eff
        proj_bytes = attn_proj_params * model.non_routed_weight_bytes_per_param + 2.0 * b_eff * d * model.non_routed_weight_bytes_per_param
        points.append(
            _make_point(
                model, hw, mode_label, batch_size, b_eff,
                "MSA2_QKV_O_Proj" if is_m4 else "MLA_QKV_O_Proj",
                "FP8", l1_tier, proj_flops, proj_bytes, eff_fp8, l1_bw,
            )
        )

        # 2. Sparse Attention Core (exact MSA2 paper Eq.(11)-(13) & GLM MLA DSA)
        s_q = model.qk_head_dim * model.kv_bytes_per_elem
        s_o = model.value_dim * model.kv_bytes_per_elem
        s_kv = model.num_kv_heads * model.head_dim * model.kv_bytes_per_elem
        core_flops = 2.0 * model.num_q_heads * b_eff * selected_tokens * (model.qk_head_dim + model.value_dim)
        core_io = model.num_q_heads * b_eff * (s_q + s_o) + model.num_kv_heads * b_eff * selected_tokens * s_kv
        sfu_ratio = 2.0 * (model.qk_head_dim + model.value_dim)
        points.append(
            _make_point(
                model, hw, mode_label, batch_size, b_eff,
                "MSA2_Sparse_Attn_Core" if is_m4 else "MLA_DSA_Core",
                "FP8", l1_tier, core_flops, core_io, eff_fp8, l1_bw,
                sfu_flops_per_exp=sfu_ratio,
            )
        )

        # 3. MiniMax-M4 Compressed Multi-Head Indexer (FP4, 1M ctx / 4x compression)
        if is_m4:
            idx_tokens = context_len / max(1, model.indexer_compress_ratio)
            idx_req_count = batch_size if is_decode else 1
            idx_flops = 2.0 * b_eff * model.indexer_heads * idx_tokens * model.indexer_dim
            idx_bytes = (
                idx_req_count * idx_tokens * model.indexer_dim * model.indexer_bytes_per_elem
                + b_eff * model.indexer_heads * model.indexer_dim * model.indexer_bytes_per_elem
            )
            points.append(
                _make_point(
                    model, hw, mode_label, batch_size, b_eff,
                    "MSA2_Compressed_Indexer",
                    "FP4", l1_tier, idx_flops, idx_bytes, eff_fp4, l1_bw,
                )
            )

            # 4. Shared Expert (FP8, L1 HBM4)
            sh_flops = 2.0 * b_eff * shared_params
            sh_bytes = shared_params * model.non_routed_weight_bytes_per_param + 2.0 * b_eff * d * model.non_routed_weight_bytes_per_param
            points.append(
                _make_point(
                    model, hw, mode_label, batch_size, b_eff,
                    "MoE_Shared_Expert",
                    "FP8", l1_tier, sh_flops, sh_bytes, eff_fp8, l1_bw,
                )
            )

        # 5. Routed MoE Experts (FP4 on MiniMax-M4, FP8 on GLM-5.3, L2 HBF)
        unique_exp = _expected_unique_experts(model.num_routed_experts, model.top_k_experts, b_eff)
        routed_prec = "FP4" if model.routed_weight_bytes_per_param < 0.8 else "FP8"
        routed_roof = eff_fp4 if routed_prec == "FP4" else eff_fp8
        routed_flops = 2.0 * b_eff * model.top_k_experts * expert_params
        act_bytes = 2.0 * b_eff * d * model.routed_weight_bytes_per_param
        routed_bytes = unique_exp * expert_bytes + act_bytes
        points.append(
            _make_point(
                model, hw, mode_label, batch_size, b_eff,
                "MoE_Routed_Experts_FP4" if routed_prec == "FP4" else "MoE_Routed_Experts_FP8",
                routed_prec, l2_tier, routed_flops, routed_bytes, routed_roof, l2_bw,
            )
        )

    return RooflineAnalysis(
        model_name=model.short_name,
        hw_name=hw.short_name,
        peak_fp4_tflops=hw.npu_peak_tflops_fp4,
        peak_fp8_tflops=hw.npu_peak_tflops_fp8,
        eff_fp4_tflops=eff_fp4,
        eff_fp8_tflops=eff_fp8,
        ceilings=ceilings,
        points=points,
    )


def build_roofline_suite() -> Dict[str, object]:
    m4 = ModelConfig.from_json(REPO_ROOT / "configs/models/minimax_m4.json")
    glm = ModelConfig.from_json(REPO_ROOT / "configs/models/glm_5_3.json")
    hw_g2 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade2.json")
    hw_g3 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade3.json")
    hw_nvme = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/nvme_ssd_offload_ref.json")

    analyses = [
        analyze_roofline(m4, hw_g2),
        analyze_roofline(m4, hw_g3),
        analyze_roofline(m4, hw_nvme),
        analyze_roofline(glm, hw_g2),
        analyze_roofline(glm, hw_g3),
    ]
    return {
        "context_len": 1_048_576,
        "l0_sram_bw_tbs": L0_SRAM_BW_TBS,
        "analyses": [asdict(a) for a in analyses],
    }


def render_roofline_svg(suite: Dict[str, object]) -> str:
    """Render a clean pure-Python Log-Log multi-tier Roofline SVG diagram."""
    w, h = 960, 540
    pad_l, pad_r, pad_t, pad_b = 76, 42, 54, 68
    pw = w - pad_l - pad_r
    ph = h - pad_t - pad_b

    x_min, x_max = 0.5, 10000.0
    y_min, y_max = 1.0, 5000.0
    lx_min, lx_max = math.log10(x_min), math.log10(x_max)
    ly_min, ly_max = math.log10(y_min), math.log10(y_max)

    def sx(oi: float) -> float:
        clamped = max(x_min, min(x_max, oi))
        return pad_l + (math.log10(clamped) - lx_min) / (lx_max - lx_min) * pw

    def sy(tf: float) -> float:
        clamped = max(y_min, min(y_max, tf))
        return pad_t + ph - (math.log10(clamped) - ly_min) / (ly_max - ly_min) * ph

    out: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="Inter, ui-sans-serif, system-ui, sans-serif">',
        '<rect width="100%" height="100%" fill="#0f172a" rx="12"/>',
        f'<text x="{w/2}" y="26" text-anchor="middle" fill="#f8fafc" font-size="16" font-weight="700">OpenHBF-NPU SiP v1 — Hierarchical Multi-Tier Roofline (Log-Log)</text>',
        f'<text x="{w/2}" y="44" text-anchor="middle" fill="#94a3b8" font-size="11.5">MiniMax-M4 (MSA2 FP4/FP8) vs GLM-5.3 (MLA/DSA FP8) · 2nm GT2N NPU · 2x HBM4 · 4x SK hynix HBF 16-Hi</text>',
    ]

    # Grid lines
    for xv in (0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000):
        px = sx(xv)
        major = xv in (1, 10, 100, 1000, 10000)
        out.append(
            f'<line x1="{px:.1f}" y1="{pad_t}" x2="{px:.1f}" y2="{pad_t+ph}" '
            f'stroke="{"#334155" if major else "#1e293b"}" stroke-width="{"1" if major else "0.7"}"/>'
        )
        if major or xv in (0.5, 5, 50, 500, 5000):
            lbl = f"{int(xv)}" if xv >= 1 else "0.5"
            out.append(f'<text x="{px:.1f}" y="{pad_t+ph+18}" text-anchor="middle" fill="#94a3b8" font-size="11">{lbl}</text>')

    for yv in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000):
        py = sy(yv)
        major = yv in (1, 10, 100, 1000)
        out.append(
            f'<line x1="{pad_l}" y1="{py:.1f}" x2="{pad_l+pw}" y2="{py:.1f}" '
            f'stroke="{"#334155" if major else "#1e293b"}" stroke-width="{"1" if major else "0.7"}"/>'
        )
        if major or yv in (5, 50, 500, 2000, 5000):
            out.append(f'<text x="{pad_l-8}" y="{py+4:.1f}" text-anchor="end" fill="#94a3b8" font-size="11">{yv}</text>')

    # Axis frame & labels
    out.append(f'<rect x="{pad_l}" y="{pad_t}" width="{pw}" height="{ph}" fill="none" stroke="#475569" stroke-width="1.2"/>')
    out.append(f'<text x="{pad_l+pw/2}" y="{h-20}" text-anchor="middle" fill="#e2e8f0" font-size="12.5" font-weight="600">Operational Intensity (FLOP / Byte, Log Scale)</text>')
    out.append(
        f'<text x="22" y="{pad_t+ph/2}" text-anchor="middle" fill="#e2e8f0" font-size="12.5" font-weight="600" '
        f'transform="rotate(-90 22 {pad_t+ph/2})">Attainable Performance (TFLOPS, Log Scale)</text>'
    )

    # Roof lines
    roof_specs = [
        ("L0 SRAM (64 TB/s)", 64.0, 2600.0, "#38bdf8", "4,4"),
        ("L2 HBF G3 (12.0 TB/s)", 12.0, 2600.0, "#34d399", ""),
        ("L2 HBF G2 (6.4 TB/s)", 6.4, 2600.0, "#10b981", "6,3"),
        ("L1 HBM4 (3.4 TB/s)", 3.4, 1300.0, "#fbbf24", ""),
        ("NVMe-Ref (0.046 TB/s)", 0.04592, 2600.0, "#f87171", "5,4"),
    ]
    for label, bw, cap, color, dash in roof_specs:
        pts = []
        for k in range(80):
            oi = 10 ** (lx_min + (lx_max - lx_min) * k / 79.0)
            tf = min(cap, oi * bw)
            if tf >= y_min * 0.95:
                pts.append(f"{sx(oi):.1f},{sy(tf):.1f}")
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        if len(pts) >= 2:
            out.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="2.1"{dash_attr}/>')

    # Compute roof labels on right
    out.append(f'<text x="{pad_l+pw-8}" y="{sy(2600)-7:.1f}" text-anchor="end" fill="#34d399" font-size="11" font-weight="600">Eff. FP4 Compute Roof: 2,600 TFLOPS (65%)</text>')
    out.append(f'<text x="{pad_l+pw-8}" y="{sy(1300)-7:.1f}" text-anchor="end" fill="#fbbf24" font-size="11" font-weight="600">Eff. FP8 Compute Roof: 1,300 TFLOPS (65%)</text>')
    out.append(f'<line x1="{pad_l}" y1="{sy(4000):.1f}" x2="{pad_l+pw}" y2="{sy(4000):.1f}" stroke="#64748b" stroke-width="1" stroke-dasharray="2,4"/>')
    out.append(f'<text x="{pad_l+8}" y="{sy(4000)-5:.1f}" fill="#94a3b8" font-size="10">Peak FP4: 4,000 TFLOPS</text>')

    # Slope labels near diagonal segments
    slope_labels = [
        ("L0 SRAM 64 TB/s", 4.5, 4.5 * 64.0 * 1.45, "#38bdf8"),
        ("HBF G3 12 TB/s", 16.0, 16.0 * 12.0 * 1.45, "#34d399"),
        ("HBF G2 6.4 TB/s", 15.0, 15.0 * 6.4 * 0.68, "#10b981"),
        ("HBM4 3.4 TB/s", 34.0, 34.0 * 3.4 * 0.65, "#fbbf24"),
        ("NVMe 46 GB/s", 220.0, 220.0 * 0.04592 * 1.55, "#f87171"),
    ]
    for txt, ox, oy, col in slope_labels:
        out.append(f'<text x="{sx(ox):.1f}" y="{sy(oy):.1f}" fill="{col}" font-size="10.5" font-weight="600" transform="rotate(-24 {sx(ox):.1f} {sy(oy):.1f})">{txt}</text>')

    # Plot selected kernel points (MiniMax-M4 on G3, MiniMax-M4 on NVMe B=32, GLM-5.3 on G3)
    def _find_analysis(m_name: str, h_name: str) -> Dict[str, object]:
        for a in suite["analyses"]:  # type: ignore[index]
            if a["model_name"] == m_name and a["hw_name"] == h_name:
                return a
        raise KeyError((m_name, h_name))

    m4_g3 = _find_analysis("MiniMax-M4", "SiP-v1-G3")
    glm_g3 = _find_analysis("GLM-5.3", "SiP-v1-G3")
    m4_nvme = _find_analysis("MiniMax-M4", "NVMe-Ref")

    highlights = [
        (m4_g3, "MSA2_Sparse_Attn_Core", "Decode B=1", "M4 MSA2 Core B=1 (OI=404)", "#22c55e", "circle", -12, -12),
        (m4_g3, "MSA2_QKV_O_Proj", "Decode B=1", "M4 QKV/O B=1", "#38bdf8", "circle", -14, 14),
        (m4_g3, "MSA2_QKV_O_Proj", "Decode B=32", "M4 QKV/O B=32", "#38bdf8", "circle", 8, -8),
        (m4_g3, "MoE_Routed_Experts_FP4", "Decode B=1", "M4 MoE B=1", "#a78bfa", "circle", 8, 4),
        (m4_g3, "MoE_Routed_Experts_FP4", "Decode B=32", "M4 MoE B=32", "#a78bfa", "circle", 8, -6),
        (m4_g3, "MoE_Routed_Experts_FP4", "Prefill 32K", "M4 MoE Prefill 32K", "#c084fc", "circle", -10, -12),
        (m4_g3, "MSA2_Compressed_Indexer", "Decode B=32", "M4 Indexer B=32", "#f472b6", "circle", 8, 12),
        (glm_g3, "MLA_DSA_Core", "Decode B=1", "GLM MLA Core B=1 (OI=111)", "#fb923c", "square", -8, -12),
        (glm_g3, "MoE_Routed_Experts_FP8", "Decode B=32", "GLM MoE B=32", "#fbbf24", "square", 8, 12),
        (m4_nvme, "MoE_Routed_Experts_FP4", "Decode B=32", "M4 MoE NVMe B=32", "#f87171", "diamond", 8, -6),
    ]

    for analysis, kname, mode, lbl, col, shape, dx, dy in highlights:
        pt = next(p for p in analysis["points"] if p["kernel"] == kname and p["mode"] == mode)  # type: ignore[index]
        cx, cy = sx(pt["oi_flop_per_byte"]), sy(pt["attainable_tflops"])
        if shape == "circle":
            out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.5" fill="{col}" stroke="#0f172a" stroke-width="1.4"/>')
        elif shape == "square":
            out.append(f'<rect x="{cx-5:.1f}" y="{cy-5:.1f}" width="10" height="10" fill="{col}" stroke="#0f172a" stroke-width="1.4"/>')
        else:
            out.append(f'<polygon points="{cx:.1f},{cy-6:.1f} {cx+6:.1f},{cy:.1f} {cx:.1f},{cy+6:.1f} {cx-6:.1f},{cy:.1f}" fill="{col}" stroke="#0f172a" stroke-width="1.4"/>')
        anchor = "end" if dx < 0 else "start"
        out.append(f'<text x="{cx+dx:.1f}" y="{cy+dy:.1f}" text-anchor="{anchor}" fill="#f1f5f9" font-size="10.2" font-weight="500">{lbl}</text>')

    # Legend bar
    ly = h - 42
    out.append(f'<circle cx="90" cy="{ly}" r="4.5" fill="#22c55e"/><text x="100" y="{ly+4}" fill="#cbd5e1" font-size="10.5">MiniMax-M4 (SiP-v1-G3)</text>')
    out.append(f'<rect x="255" y="{ly-4.5}" width="9" height="9" fill="#fb923c"/><text x="270" y="{ly+4}" fill="#cbd5e1" font-size="10.5">GLM-5.3 (SiP-v1-G3)</text>')
    out.append(f'<polygon points="415,{ly-5} 420,{ly} 415,{ly+5} 410,{ly}" fill="#f87171"/><text x="426" y="{ly+4}" fill="#cbd5e1" font-size="10.5">MiniMax-M4 (NVMe-Ref)</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def render_roofline_md(suite: Dict[str, object]) -> str:
    lines: List[str] = [
        "# OpenHBF-NPU SiP v1 — Hierarchical Multi-Tier Roofline Report",
        "",
        "> 자동 생성 파일입니다 (`python3 -m sim.arch_model.roofline`).",
        "",
        "![Hierarchical Multi-Tier Roofline](m0_roofline_chart.svg)",
        "",
        "## 1. 하드웨어 Roofline Ceilings & Ridge Points",
        "",
        "| SKU | Memory Tier | BW (TB/s) | Eff FP4 (TFLOPS) | FP4 Ridge (FLOP/B) | Eff FP8 (TFLOPS) | FP8 Ridge (FLOP/B) |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    seen = set()
    for a in suite["analyses"]:  # type: ignore[index]
        hw = a["hw_name"]
        if hw in seen:
            continue
        seen.add(hw)
        for c in a["ceilings"]:
            lines.append(
                f"| `{hw}` | `{c['tier']}` | {c['bw_tbs']:.3f} | {a['eff_fp4_tflops']:.0f} | "
                f"{c['ridge_fp4_flop_per_byte']:.2f} | {a['eff_fp8_tflops']:.0f} | {c['ridge_fp8_flop_per_byte']:.2f} |"
            )
    lines.append("")

    for m_name, hw_name in (("MiniMax-M4", "SiP-v1-G3"), ("MiniMax-M4", "SiP-v1-G2"), ("GLM-5.3", "SiP-v1-G3")):
        a = next(x for x in suite["analyses"] if x["model_name"] == m_name and x["hw_name"] == hw_name)  # type: ignore[index]
        lines.append(f"## 2. Kernel Roofline — {m_name} on `{hw_name}` (1M Context)")
        lines.append("")
        lines.append("| Mode | Kernel | Prec | Tier | OI (FLOP/B) | Ridge | Attainable (TFLOPS) | % Peak | Bound | SFU (FLOP/exp) |")
        lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
        for p in a["points"]:
            if p["mode"] in ("Decode B=1", "Decode B=8", "Decode B=32", "Decode B=64", "Prefill 32K"):
                sfu = f"{p['sfu_flops_per_exp']:.0f}" if p["sfu_flops_per_exp"] is not None else "-"
                lines.append(
                    f"| {p['mode']} | `{p['kernel']}` | {p['precision']} | `{p['memory_tier']}` | "
                    f"**{p['oi_flop_per_byte']:.2f}** | {p['ridge_point']:.2f} | {p['attainable_tflops']:.1f} | "
                    f"{p['pct_of_compute_peak']:.1f}% | `{p['bound_type']}` | {sfu} |"
                )
        lines.append("")

    lines.append("## 3. 핵심 Roofline 인사이트")
    lines.append("")
    m4_g3 = next(x for x in suite["analyses"] if x["model_name"] == "MiniMax-M4" and x["hw_name"] == "SiP-v1-G3")  # type: ignore[index]
    glm_g3 = next(x for x in suite["analyses"] if x["model_name"] == "GLM-5.3" and x["hw_name"] == "SiP-v1-G3")  # type: ignore[index]
    m4_core = next(p for p in m4_g3["points"] if p["kernel"] == "MSA2_Sparse_Attn_Core" and p["mode"] == "Decode B=1")
    glm_core = next(p for p in glm_g3["points"] if p["kernel"] == "MLA_DSA_Core" and p["mode"] == "Decode B=1")
    m4_moe_b32 = next(p for p in m4_g3["points"] if p["kernel"] == "MoE_Routed_Experts_FP4" and p["mode"] == "Decode B=32")
    m4_moe_pf = next(p for p in m4_g3["points"] if p["kernel"] == "MoE_Routed_Experts_FP4" and p["mode"] == "Prefill 32K")
    m4_qkv_b1 = next(p for p in m4_g3["points"] if p["kernel"] == "MSA2_QKV_O_Proj" and p["mode"] == "Decode B=1")
    lines.append(
        f"- **MSA2 G=128 의 압도적 산술 강도**: MiniMax-M4 `MSA2_Sparse_Attn_Core` 는 `OI = {m4_core['oi_flop_per_byte']:.2f} FLOP/B` 로 "
        f"HBM4 FP8 Ridge(`{m4_core['ridge_point']:.2f}`)를 넘어 **Decode B=1부터 `{m4_core['bound_type']}`** 를 달성합니다. "
        f"반면 GLM-5.3 `MLA_DSA_Core` 는 `OI = {glm_core['oi_flop_per_byte']:.2f} FLOP/B` 로 `{glm_core['bound_type']}` 에 머무릅니다 (**{m4_core['oi_flop_per_byte']/glm_core['oi_flop_per_byte']:.2f}× 우위**)."
    )
    lines.append(
        f"- **SFU Softmax 비율 (MSA2 Eq.13)**: `d_k=256, d_v=192` 구조에서 **`{m4_core['sfu_flops_per_exp']:.0f} FLOP/exp`** 를 확보해 지수함수(SFU) 병목을 완화합니다."
    )
    lines.append(
        f"- **MoE FP4 Decode → Prefill 전이**: `MoE_Routed_Experts_FP4` 는 Decode B=32에서 `OI = {m4_moe_b32['oi_flop_per_byte']:.2f} FLOP/B` (`{m4_moe_b32['bound_type']}`, HBF 대역폭 지배)이나, "
        f"Prefill 32K에서는 `OI = {m4_moe_pf['oi_flop_per_byte']:.1f} FLOP/B` 로 **`{m4_moe_pf['bound_type']}`** 영역에 진입합니다."
    )
    lines.append(
        f"- **RISK-001 Roofline 근거**: `MSA2_QKV_O_Proj` (Decode B=1)는 `OI = {m4_qkv_b1['oi_flop_per_byte']:.2f} FLOP/B` (`{m4_qkv_b1['attainable_tflops']:.1f} TFLOPS`, 피크 대비 `{m4_qkv_b1['pct_of_compute_peak']:.1f}%`)로 "
        f"2× HBM4(3.4 TB/s)에 묶여 있습니다 → `WI-M1-06`에서 이중 스트라이핑 / 4× HBM4 확장을 검토합니다."
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Hierarchical Multi-Tier Roofline reports & SVG")
    parser.add_argument("--out-md", type=str, default=str(REPO_ROOT / "docs/reports/m0_roofline_report.md"))
    parser.add_argument("--out-json", type=str, default=str(REPO_ROOT / "docs/reports/m0_roofline_report.json"))
    parser.add_argument("--out-svg", type=str, default=str(REPO_ROOT / "docs/reports/m0_roofline_chart.svg"))
    args = parser.parse_args()

    suite = build_roofline_suite()
    if args.out_json:
        p = Path(args.out_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(suite, indent=2) + "\n", encoding="utf-8")
    if args.out_svg:
        p = Path(args.out_svg)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(render_roofline_svg(suite), encoding="utf-8")
    if args.out_md:
        p = Path(args.out_md)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(render_roofline_md(suite), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
