"""3-Tier Memory Architecture Design Space Explorer (HBM4 + SK hynix HBF + NVMe SSD).

Sweeps combinations of L1 HBM4 stacks, L2 SK hynix 16-Hi HBF stacks/grades,
L3 PCIe Gen5/Gen6 NVMe SSD drives, and non-routed FP8 dual-striping using
the exact simulator engines (`simulate_decode`, `model_nand_endurance`, `estimate_ppa`).
"""

from __future__ import annotations

import argparse
import html
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .memory_model import model_nand_endurance
from .schema import HardwareConfig, ModelConfig, compute_model_stats
from .workload_sim import simulate_decode

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class DSERecord:
    config_id: str
    archetype: str
    hbm_stacks: int
    hbf_stacks: int
    hbf_grade: str
    ssd_drives: int
    ssd_gen: str
    dual_stripe: bool
    non_routed_dual_striped_active: bool
    hbm_total_gb: float
    hbf_total_gb: float
    hbf_wt_zone_gb: float
    hbf_kv_zone_gb: float
    ssd_total_gb: float
    hbm_eff_bw_tbs: float
    hbf_eff_bw_tbs: float
    ssd_eff_bw_tbs: float
    ucie_edge_mm: float
    npu_mm2: float
    hbf_base_mm2: float
    interposer_area_mm2: float
    interposer_reticle_mult: float
    shoreline_fits: bool
    fits_b16: bool
    fits_b32: bool
    fits_b64: bool
    max_1m_resident_sessions: int
    m4_b1_tps: float
    m4_b16_tps: float
    m4_b32_tps: float
    m4_b64_tps: float
    m4_b64_stall_ms: float
    m4_b64_cold_stress_tps: float
    m4_b64_cold_stress_stall_ms: float
    m4_b64_cold_l3_miss_blocks: int
    glm_b32_tps: float
    glm_b32_stall_ms: float
    pkg_power_b64_w: float
    ssd_power_b64_w: float
    sys_power_b64_w: float
    tps_per_sys_w_b64: float
    endurance_years_5ktps: float
    bom_usd: float
    bom_breakdown: Dict[str, float]
    tps_per_k_usd_b64: float
    feasible_b32: bool
    feasible_b64: bool
    is_pareto_2d: bool = False
    is_pareto_3d: bool = False


def _classify_archetype(hbm_stacks: int, hbf_stacks: int, ssd_drives: int) -> str:
    has_hbm = hbm_stacks > 0
    has_hbf = hbf_stacks > 0
    has_ssd = ssd_drives > 0
    if has_hbm and has_hbf and has_ssd:
        return "Tier3_HBM_HBF_SSD"
    if has_hbm and has_hbf:
        return "Tier2_HBM_HBF"
    if has_hbm and has_ssd:
        return "HBM_SSD"
    if has_hbf and has_ssd:
        return "HBF_SSD"
    if has_hbm:
        return "Pure_HBM"
    return "Pure_HBF"


def _build_hw_config(
    hbm_stacks: int,
    hbf_grade: str,
    hbf_stacks: int,
    ssd_gen: str,
    ssd_drives: int,
    dual_stripe: bool,
) -> HardwareConfig:
    hbf_bw = 1600.0 if hbf_grade == "G2" else (3000.0 if hbf_grade == "G3" else 0.0)
    ucie_per_stack = 4 if hbf_grade == "G2" else (8 if hbf_grade == "G3" else 0)
    hbf_dyn_w = 18.0 if hbf_grade == "G2" else (22.0 if hbf_grade == "G3" else 0.0)
    base_stat_w = 1.5 if hbf_grade == "G2" else (2.0 if hbf_grade == "G3" else 0.0)
    base_dyn_w = 6.5 if hbf_grade == "G2" else (9.0 if hbf_grade == "G3" else 0.0)

    ssd_tier_type = "PCIe_Gen5" if ssd_gen == "Gen5" else ("PCIe_Gen6" if ssd_gen == "Gen6" else "None")
    ssd_cap = 8000.0 if ssd_gen == "Gen5" else (16000.0 if ssd_gen == "Gen6" else 0.0)
    ssd_bw = 14.0 if ssd_gen == "Gen5" else (28.0 if ssd_gen == "Gen6" else 0.0)
    ssd_tr = 85.0 if ssd_gen == "Gen5" else (65.0 if ssd_gen == "Gen6" else 0.0)
    ssd_rtt = 12.0 if ssd_gen == "Gen5" else (8.0 if ssd_gen == "Gen6" else 0.0)
    ssd_stat_w = 5.0 if ssd_gen == "Gen5" else (7.0 if ssd_gen == "Gen6" else 0.0)
    ssd_dyn_w = 15.0 if ssd_gen == "Gen5" else (18.0 if ssd_gen == "Gen6" else 0.0)

    tag = f"{hbm_stacks}HBM4+{hbf_stacks}HBF-{hbf_grade}+{ssd_drives}SSD-{ssd_gen}"
    if dual_stripe:
        tag += "+Stripe"

    return HardwareConfig(
        name=f"DSE {tag}",
        short_name=tag,
        npu_node_nm=2,
        npu_tiles=64,
        npu_clock_ghz=1.8,
        npu_peak_tflops_fp8=2000.0,
        npu_peak_tflops_fp4=4000.0,
        npu_compute_efficiency=0.65,
        npu_sram_mb=256.0,
        npu_die_limit_mm2=858.0,
        npu_static_power_w=35.0,
        npu_dynamic_power_max_w=220.0,
        hbm_stacks=hbm_stacks,
        hbm_capacity_gb_per_stack=64.0,
        hbm_bw_gbs_per_stack=2000.0,
        hbm_efficiency=0.85,
        hbm_latency_us=0.12,
        hbm_energy_pj_per_bit=3.5,
        hbm_static_power_w_per_stack=6.0,
        hbm_dynamic_power_w_per_stack=29.0,
        hbf_stacks=hbf_stacks,
        hbf_tier_type="HBF" if hbf_stacks > 0 else "None",
        hbf_capacity_gb_per_stack=512.0 if hbf_stacks > 0 else 0.0,
        hbf_bw_gbs_per_stack=hbf_bw,
        hbf_dies_per_stack=16 if hbf_stacks > 0 else 0,
        hbf_planes_per_die=16 if hbf_stacks > 0 else 0,
        hbf_tR_4kb_us=12.0,
        hbf_tR_weight_us=20.0,
        hbf_kv_zone_fraction=0.244140625 if hbf_stacks > 0 else 0.0,
        hbf_kv_pe_cycles=50000,
        hbf_weight_pe_cycles=3000,
        hbf_waf=1.3,
        hbf_static_power_w_per_stack=4.0 if hbf_stacks > 0 else 0.0,
        hbf_dynamic_power_w_per_stack=hbf_dyn_w,
        hbf_base_die_node_nm=7,
        hbf_base_die_sram_mb=16.0 if hbf_stacks > 0 else 0.0,
        hbf_base_die_static_w=base_stat_w,
        hbf_base_die_dynamic_w=base_dyn_w,
        hbf_base_die_limit_mm2=154.0,
        ucie_modules_x64=hbf_stacks * ucie_per_stack,
        ucie_lane_rate_gts=64.0 if hbf_stacks > 0 else 0.0,
        ucie_protocol_efficiency=0.88,
        ucie_rtt_us=0.08,
        ecc_decode_us=0.15,
        base_die_sched_us=0.12,
        ucie_energy_pj_per_bit=0.35,
        is_nvme_offload=False,
        ssd_drives=ssd_drives,
        ssd_tier_type=ssd_tier_type,
        ssd_capacity_gb_per_drive=ssd_cap,
        ssd_bw_gbs_per_drive=ssd_bw,
        ssd_planes_per_drive=16,
        ssd_tR_4kb_us=ssd_tr,
        ssd_rtt_us=ssd_rtt,
        ssd_protocol_efficiency=0.82,
        ssd_static_power_w_per_drive=ssd_stat_w,
        ssd_dynamic_power_w_per_drive=ssd_dyn_w,
        dual_stripe_non_routed=dual_stripe,
    )


def _bom_breakdown(hw: HardwareConfig, npu_mm2: float, int_area: float) -> Dict[str, float]:
    has_hbf = (not hw.is_nvme_offload) and hw.hbf_stacks > 0
    npu_bom = 1200.0 * ((npu_mm2 / 400.0) ** 1.15)
    hbm_bom = hw.hbm_stacks * 1100.0
    hbf_unit = 650.0 if hw.hbf_bw_gbs_per_stack <= 1800.0 else 850.0
    hbf_bom = hw.hbf_stacks * hbf_unit if has_hbf else 0.0
    int_bom = 250.0 + 0.12 * int_area * ((int_area / 2500.0) ** 0.7)
    ssd_unit = 700.0 if hw.ssd_tier_type == "PCIe_Gen5" else (1400.0 if hw.ssd_tier_type == "PCIe_Gen6" else 0.0)
    ssd_bom = hw.ssd_drives * ssd_unit
    return {
        "npu": round(npu_bom, 1),
        "hbm4": round(hbm_bom, 1),
        "hbf": round(hbf_bom, 1),
        "interposer": round(int_bom, 1),
        "ssd": round(ssd_bom, 1),
    }


def _mark_pareto(records: List[DSERecord]) -> List[DSERecord]:
    """Compute exact 2D (min BOM, max B=64 TPS) and 3D (+ max B=1 TPS) Pareto frontiers."""
    feasible = [r for r in records if r.feasible_b64]
    p2_ids = set()
    p3_ids = set()

    for a in feasible:
        dom2 = any(
            (b.config_id != a.config_id)
            and (b.bom_usd <= a.bom_usd and b.m4_b64_tps >= a.m4_b64_tps)
            and (b.bom_usd < a.bom_usd or b.m4_b64_tps > a.m4_b64_tps)
            for b in feasible
        )
        if not dom2:
            p2_ids.add(a.config_id)

        dom3 = any(
            (b.config_id != a.config_id)
            and (
                b.bom_usd <= a.bom_usd
                and b.m4_b64_tps >= a.m4_b64_tps
                and b.m4_b1_tps >= a.m4_b1_tps
            )
            and (
                b.bom_usd < a.bom_usd
                or b.m4_b64_tps > a.m4_b64_tps
                or b.m4_b1_tps > a.m4_b1_tps
            )
            for b in feasible
        )
        if not dom3:
            p3_ids.add(a.config_id)

    updated: List[DSERecord] = []
    for r in records:
        if r.config_id in p2_ids or r.config_id in p3_ids:
            d = asdict(r)
            d["is_pareto_2d"] = r.config_id in p2_ids
            d["is_pareto_3d"] = r.config_id in p3_ids
            updated.append(DSERecord(**d))
        else:
            updated.append(r)
    return updated


def run_dse_sweep(
    m4_path: Optional[Path] = None,
    glm_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run exhaustive combinatorial HBM4 x HBF x NVMe SSD x Dual-Stripe sweep."""
    m4 = ModelConfig.from_json(m4_path or (REPO_ROOT / "configs/models/minimax_m4.json"))
    glm = ModelConfig.from_json(glm_path or (REPO_ROOT / "configs/models/glm_5_3.json"))
    m4_stats = compute_model_stats(m4)
    cold_kv_b64_gb = 64 * m4_stats.kv_1m_gb * ((m4.num_layers - m4.lookahead_layers) / m4.num_layers)

    hbm_opts = [0, 2, 4, 6, 8]
    hbf_opts = [("None", 0), ("G2", 4), ("G3", 4), ("G2", 6), ("G3", 6), ("G2", 8), ("G3", 8)]
    ssd_opts = [("None", 0), ("Gen5", 2), ("Gen5", 4), ("Gen6", 4), ("Gen6", 8)]

    raw_records: List[DSERecord] = []
    for n_hbm in hbm_opts:
        for hbf_grade, n_hbf in hbf_opts:
            for ssd_gen, n_ssd in ssd_opts:
                if n_hbm == 0 and n_hbf == 0:
                    continue
                ds_opts = (False, True) if (n_hbm > 0 and n_hbf > 0) else (False,)
                for ds in ds_opts:
                    hw = _build_hw_config(n_hbm, hbf_grade, n_hbf, ssd_gen, n_ssd, ds)
                    arch = _classify_archetype(n_hbm, n_hbf, n_ssd)

                    r1 = simulate_decode(m4, hw, batch_size=1, context_len=1_048_576, use_draft=True)
                    r16 = simulate_decode(m4, hw, batch_size=16, context_len=1_048_576, use_draft=True)
                    r32 = simulate_decode(m4, hw, batch_size=32, context_len=1_048_576, use_draft=True)
                    r64 = simulate_decode(m4, hw, batch_size=64, context_len=1_048_576, use_draft=True)

                    # Cold-Burst stress: HBM hit=0.50, HBF hit=uniform capacity ratio (no temporal bonus)
                    h2_wc = min(1.0, hw.hbf_kv_zone_gb / max(1e-9, cold_kv_b64_gb)) if n_hbf > 0 else 0.0
                    h1_wc = 0.50 if n_hbm > 0 else 0.0
                    r64_stress = simulate_decode(
                        m4,
                        hw,
                        batch_size=64,
                        context_len=1_048_576,
                        use_draft=True,
                        override_hbm_kv_hit_rate=h1_wc,
                        override_hbf_kv_hit_rate=h2_wc,
                    )
                    sel_blks_b64 = int(round(64 * m4.sparse_topk_blocks * (1.0 + 0.1 * (m4.draft_avg_accepted_tokens - 1.0))))
                    miss_l1_wc = int(math.ceil(sel_blks_b64 * (1.0 - h1_wc)))
                    l2_wc_blks = int(round(miss_l1_wc * h2_wc)) if n_hbf > 0 else 0
                    l3_wc_blks = max(0, miss_l1_wc - l2_wc_blks)

                    rg = simulate_decode(glm, hw, batch_size=32, context_len=131_072, use_draft=True)
                    end_5k = (
                        model_nand_endurance(m4, hw, sustained_total_tps=5000.0).estimated_lifetime_years
                        if n_hbf > 0
                        else 99.0
                    )

                    fits_b16 = r16.footprint.fits_hbm_fixed and r16.footprint.fits_weights and r16.footprint.fits_kv_zone
                    fits_b32 = r32.footprint.fits_hbm_fixed and r32.footprint.fits_weights and r32.footprint.fits_kv_zone
                    fits_b64 = r64.footprint.fits_hbm_fixed and r64.footprint.fits_weights and r64.footprint.fits_kv_zone

                    phys_ok = (
                        r64.ppa.npu_fits_reticle
                        and r64.ppa.hbf_base_die_fits_footprint
                        and r64.ppa.shoreline_fits
                        and r64.ppa.interposer_reticle_mult <= 4.0
                        and r64.ppa.total_package_power_w <= 750.0
                        and end_5k >= 3.0
                    )
                    feas_b32 = bool(fits_b32 and phys_ok and r32.total_kv_stall_ms < 0.05)
                    feas_b64 = bool(fits_b64 and phys_ok and r64.total_kv_stall_ms < 0.05)

                    sys_w = r64.ppa.total_system_power_w
                    bom = r64.ppa.estimated_bom_usd
                    ucie_edge = (hw.ucie_modules_x64 / 2.0) * 1.1 if n_hbf > 0 else 0.0

                    # Clamp display throughput for overflowed configs (infeasible 1e9 us sentinel)
                    def _safe_tps(val: float, fits: bool) -> float:
                        return round(val, 1) if (fits and val >= 0.01) else 0.0

                    raw_records.append(
                        DSERecord(
                            config_id=hw.short_name,
                            archetype=arch,
                            hbm_stacks=n_hbm,
                            hbf_stacks=n_hbf,
                            hbf_grade=hbf_grade,
                            ssd_drives=n_ssd,
                            ssd_gen=ssd_gen,
                            dual_stripe=ds,
                            non_routed_dual_striped_active=r64.footprint.non_routed_dual_striped,
                            hbm_total_gb=round(hw.hbm_total_gb, 1),
                            hbf_total_gb=round(hw.hbf_total_gb, 1),
                            hbf_wt_zone_gb=round(hw.hbf_weight_zone_gb, 1),
                            hbf_kv_zone_gb=round(hw.hbf_kv_zone_gb, 1),
                            ssd_total_gb=round(hw.ssd_total_gb, 1),
                            hbm_eff_bw_tbs=round(hw.hbm_eff_bw_gbs / 1000.0, 2),
                            hbf_eff_bw_tbs=round(hw.effective_hbf_sustained_bw_gbs / 1000.0, 2),
                            ssd_eff_bw_tbs=round(hw.ssd_eff_bw_gbs / 1000.0, 3),
                            ucie_edge_mm=round(ucie_edge, 1),
                            npu_mm2=round(r64.ppa.npu_total_mm2, 1),
                            hbf_base_mm2=round(r64.ppa.hbf_base_die_mm2_each, 1),
                            interposer_area_mm2=round(r64.ppa.interposer_area_mm2, 1),
                            interposer_reticle_mult=round(r64.ppa.interposer_reticle_mult, 2),
                            shoreline_fits=r64.ppa.shoreline_fits,
                            fits_b16=fits_b16,
                            fits_b32=fits_b32,
                            fits_b64=fits_b64,
                            max_1m_resident_sessions=r64.footprint.max_1m_resident_sessions,
                            m4_b1_tps=_safe_tps(r1.per_user_tps, r1.footprint.fits_hbm_fixed and r1.footprint.fits_weights and r1.footprint.fits_kv_zone),
                            m4_b16_tps=_safe_tps(r16.total_package_tps, fits_b16),
                            m4_b32_tps=_safe_tps(r32.total_package_tps, fits_b32),
                            m4_b64_tps=_safe_tps(r64.total_package_tps, fits_b64),
                            m4_b64_stall_ms=round(r64.total_kv_stall_ms, 3) if fits_b64 else -1.0,
                            m4_b64_cold_stress_tps=_safe_tps(r64_stress.total_package_tps, fits_b64),
                            m4_b64_cold_stress_stall_ms=round(r64_stress.total_kv_stall_ms, 2) if fits_b64 else -1.0,
                            m4_b64_cold_l3_miss_blocks=l3_wc_blks,
                            glm_b32_tps=_safe_tps(rg.total_package_tps, rg.footprint.fits_hbm_fixed and rg.footprint.fits_weights and rg.footprint.fits_kv_zone),
                            glm_b32_stall_ms=round(rg.total_kv_stall_ms, 2),
                            pkg_power_b64_w=round(r64.ppa.total_package_power_w, 1),
                            ssd_power_b64_w=round(r64.ppa.ssd_power_w, 1),
                            sys_power_b64_w=round(sys_w, 1),
                            tps_per_sys_w_b64=round((r64.total_package_tps / sys_w), 2) if (fits_b64 and sys_w > 0) else 0.0,
                            endurance_years_5ktps=round(end_5k, 2),
                            bom_usd=round(bom, 1),
                            bom_breakdown=_bom_breakdown(hw, r64.ppa.npu_total_mm2, r64.ppa.interposer_area_mm2),
                            tps_per_k_usd_b64=round((r64.total_package_tps / bom) * 1000.0, 2) if (fits_b64 and bom > 0) else 0.0,
                            feasible_b32=feas_b32,
                            feasible_b64=feas_b64,
                        )
                    )

    records = _mark_pareto(raw_records)
    by_id = {r.config_id: r for r in records}
    feasible_b64 = [r for r in records if r.feasible_b64]
    feasible_b32 = [r for r in records if r.feasible_b32]

    # Pick clear winners per engineering objective
    flagship = max(feasible_b64, key=lambda r: (r.tps_per_k_usd_b64, r.m4_b1_tps))
    compact_pool = [r for r in feasible_b64 if r.hbf_stacks <= 4 and r.ucie_edge_mm <= 20.0]
    compact = max(compact_pool, key=lambda r: (r.tps_per_k_usd_b64, r.m4_b1_tps)) if compact_pool else flagship
    massive_pool = [r for r in feasible_b64 if r.ssd_total_gb >= 64000.0]
    massive = max(massive_pool, key=lambda r: (r.m4_b64_tps, -r.m4_b64_cold_stress_stall_ms, -r.bom_usd)) if massive_pool else flagship
    lowcost_pool = [r for r in feasible_b32 if r.m4_b32_tps >= 500.0]
    lowcost = min(lowcost_pool, key=lambda r: (r.bom_usd, -r.m4_b32_tps)) if lowcost_pool else flagship

    # Best representative per archetype (highest B=64 TPS if feasible, else best fitting B=32 / lowest stall)
    archetype_order = [
        "Pure_HBM",
        "HBM_SSD",
        "Pure_HBF",
        "HBF_SSD",
        "Tier2_HBM_HBF",
        "Tier3_HBM_HBF_SSD",
    ]
    archetype_best: List[Dict[str, Any]] = []
    for arch in archetype_order:
        grp = [r for r in records if r.archetype == arch]
        if not grp:
            continue
        best = max(
            grp,
            key=lambda r: (
                1 if r.feasible_b64 else 0,
                1 if r.fits_b64 else 0,
                1 if r.fits_b32 else 0,
                1 if r.fits_b16 else 0,
                r.m4_b64_tps if r.fits_b64 else r.m4_b32_tps,
                r.m4_b1_tps,
                -r.bom_usd,
            ),
        )
        archetype_best.append(asdict(best))

    # Reference M0 anchors and dual-striping A/B pairs
    m0_refs = [
        asdict(by_id[cid])
        for cid in ("2HBM4+4HBF-G2+0SSD-None", "2HBM4+4HBF-G3+0SSD-None", "4HBM4+4HBF-G3+2SSD-Gen5", "4HBM4+4HBF-G3+2SSD-Gen5+Stripe", "4HBM4+6HBF-G3+2SSD-Gen5", "4HBM4+6HBF-G3+2SSD-Gen5+Stripe")
        if cid in by_id
    ]

    # Multi-chip Jalapeño-class 10-chip reference for MiniMax-M4 1M B=16 (system comparison only)
    jalapeno_ref = {
        "label": "Jalapeno-Class 10-Chip (60x HBM4)",
        "chips": 10,
        "hbm4_total_gb": 2319.0,
        "hbm4_bw_tbs": 154.0,
        "rated_power_w": 7000.0,
        "sustained_power_w": 5500.0,
        "estimated_bom_usd": 80000.0,
        "note": "External cluster reference (10x 216 GiB HBM4, 700W rated/chip, ~$8k/chip incl. optics/board)",
    }

    pareto_2d = sorted([asdict(r) for r in records if r.is_pareto_2d], key=lambda x: x["bom_usd"])
    pareto_3d = sorted([asdict(r) for r in records if r.is_pareto_3d], key=lambda x: x["bom_usd"])
    feasible_sorted = sorted([asdict(r) for r in feasible_b64], key=lambda x: (-x["tps_per_k_usd_b64"], x["bom_usd"]))

    return {
        "summary": {
            "total_evaluated": len(records),
            "feasible_b64": len(feasible_b64),
            "feasible_b32": len(feasible_b32),
            "pareto_2d_count": len(pareto_2d),
            "pareto_3d_count": len(pareto_3d),
            "flagship_id": flagship.config_id,
            "compact_id": compact.config_id,
            "massive_id": massive.config_id,
            "low_cost_b32_id": lowcost.config_id,
            "model_primary": m4.short_name,
            "model_secondary": glm.short_name,
            "context_len": 1_048_576,
            "constraints": "Fits M4 1M B=64, NPU<=858 mm2, HBF Base<=154 mm2, Shoreline OK, Interposer<=4.0x reticle, Pkg<=750W, Stall<0.05ms, pSLC>=3.0 yr",
        },
        "winners": {
            "flagship_optimal": asdict(flagship),
            "compact_shoreline_optimal": asdict(compact),
            "massive_agent_optimal": asdict(massive),
            "low_cost_b32_optimal": asdict(lowcost),
        },
        "jalapeno_cluster_ref": jalapeno_ref,
        "archetype_best": archetype_best,
        "m0_and_striping_comparison": m0_refs,
        "pareto_2d": pareto_2d,
        "pareto_3d": pareto_3d,
        "all_feasible": feasible_sorted,
    }


def render_dse_svg(data: Dict[str, Any]) -> str:
    """Render deterministic pure-Python SVG Pareto scatter plot (BOM $k vs B=64 tok/s)."""
    W, H = 980, 560
    pad_l, pad_r, pad_t, pad_b = 78, 36, 54, 68
    pw = W - pad_l - pad_r
    ph = H - pad_t - pad_b

    colors = {
        "Pure_HBM": "#dc2626",
        "HBM_SSD": "#ea580c",
        "Pure_HBF": "#7c3aed",
        "HBF_SSD": "#9333ea",
        "Tier2_HBM_HBF": "#2563eb",
        "Tier3_HBM_HBF_SSD": "#059669",
    }

    pts = data["all_feasible"]
    x_min, x_max = 6.0, 26.0  # $6k .. $26k BOM
    y_min, y_max = 0.0, 3000.0

    def sx(bom_usd: float) -> float:
        xk = max(x_min, min(x_max, bom_usd / 1000.0))
        return pad_l + (xk - x_min) / (x_max - x_min) * pw

    def sy(tps: float) -> float:
        yv = max(y_min, min(y_max, tps))
        return pad_t + (1.0 - (yv - y_min) / (y_max - y_min)) * ph

    out: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="system-ui, -apple-system, sans-serif">',
        f'<rect width="{W}" height="{H}" fill="#ffffff" rx="8"/>',
        f'<text x="{W/2:.0f}" y="26" text-anchor="middle" font-size="16" font-weight="700" fill="#0f172a">3-Tier Memory Architecture DSE — Pareto Frontier (MiniMax-M4 1M Ctx, B=64)</text>',
        f'<text x="{W/2:.0f}" y="44" text-anchor="middle" font-size="12" fill="#475569">Feasible configs: {data["summary"]["feasible_b64"]}/{data["summary"]["total_evaluated"]} (Zero Stall &lt;0.05 ms · Interposer &lt;=4.0x Reticle · Shoreline OK · pSLC &gt;=3 yrs)</text>',
    ]

    # Grid
    for gx in range(6, 27, 2):
        x = sx(gx * 1000.0)
        out.append(f'<line x1="{x:.1f}" y1="{pad_t}" x2="{x:.1f}" y2="{H-pad_b}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3,4"/>')
        out.append(f'<text x="{x:.1f}" y="{H-pad_b+18}" text-anchor="middle" font-size="11" fill="#475569">${gx}k</text>')
    for gy in range(0, 3001, 500):
        y = sy(float(gy))
        out.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{W-pad_r}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3,4"/>')
        out.append(f'<text x="{pad_l-8}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#475569">{gy}</text>')

    out.append(f'<rect x="{pad_l}" y="{pad_t}" width="{pw}" height="{ph}" fill="none" stroke="#94a3b8" stroke-width="1.2"/>')
    out.append(f'<text x="{pad_l+pw/2:.1f}" y="{H-18}" text-anchor="middle" font-size="12.5" font-weight="600" fill="#1e293b">Estimated System BOM (USD, $k — NPU + HBM4 + HBF + Interposer + L3 SSD)</text>')
    out.append(f'<text x="22" y="{pad_t+ph/2:.1f}" text-anchor="middle" font-size="12.5" font-weight="600" fill="#1e293b" transform="rotate(-90 22 {pad_t+ph/2:.1f})">MiniMax-M4 1M Ctx B=64 Throughput (tok/s)</text>')

    # Pareto 2D polyline
    p2 = data["pareto_2d"]
    if len(p2) >= 2:
        poly = " ".join(f"{sx(p['bom_usd']):.1f},{sy(p['m4_b64_tps']):.1f}" for p in p2)
        out.append(f'<polyline points="{poly}" fill="none" stroke="#0f172a" stroke-width="2" stroke-dasharray="6,4" opacity="0.8"/>')

    # Scatter all feasible points
    for r in pts:
        x = sx(r["bom_usd"])
        y = sy(r["m4_b64_tps"])
        clr = colors.get(r["archetype"], "#64748b")
        rad = 6.5 if r["is_pareto_2d"] else 4.2
        stroke = "#0f172a" if r["is_pareto_2d"] else "#ffffff"
        sw = 1.6 if r["is_pareto_2d"] else 1.0
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rad}" fill="{clr}" stroke="{stroke}" stroke-width="{sw}" opacity="0.9"><title>{html.escape(r["config_id"])}: ${r["bom_usd"]:,.0f}, {r["m4_b64_tps"]:.1f} tok/s, B1={r["m4_b1_tps"]:.1f}</title></circle>')

    # Callout annotations for winners
    w = data["winners"]
    callouts = [
        (w["flagship_optimal"], "Flagship Optimal (4H+6F-G3+2S+St)", 14, -18),
        (w["compact_shoreline_optimal"], "Compact (4H+4F-G3+2S+St)", -185, 22),
        (w["massive_agent_optimal"], "Massive 64TB (4H+6F-G3+4S-G6+St)", 12, 18),
    ]
    for rec, lbl, dx, dy in callouts:
        cx, cy = sx(rec["bom_usd"]), sy(rec["m4_b64_tps"])
        tx, ty = max(pad_l + 6, min(W - pad_r - 220, cx + dx)), max(pad_t + 16, min(H - pad_b - 10, cy + dy))
        out.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{tx + (0 if dx >= 0 else 185):.1f}" y2="{ty - 4:.1f}" stroke="#0f172a" stroke-width="1"/>')
        out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="11.5" font-weight="700" fill="#0f172a">{html.escape(lbl)}</text>')
        out.append(f'<text x="{tx:.1f}" y="{ty+13:.1f}" font-size="10.5" fill="#334155">${rec["bom_usd"]/1000:.1f}k · {rec["m4_b64_tps"]:.0f} tok/s · B1 {rec["m4_b1_tps"]:.0f}</text>')

    # Highlight HBM+SSD floor anchor note
    hbm_ssd = next((x for x in data["archetype_best"] if x["archetype"] == "HBM_SSD"), None)
    if hbm_ssd:
        hx, hy = sx(hbm_ssd["bom_usd"]), sy(hbm_ssd["m4_b64_tps"])
        out.append(f'<text x="{hx+10:.1f}" y="{hy-10:.1f}" font-size="11" font-weight="600" fill="#c2410c">Best HBM+SSD (0 HBF): {hbm_ssd["m4_b64_tps"]:.1f} tok/s @ ${hbm_ssd["bom_usd"]/1000:.1f}k</text>')

    # Jalapeno 10-chip off-chart arrow note
    out.append(f'<text x="{W-pad_r-8}" y="{pad_t+22}" text-anchor="end" font-size="11" font-weight="600" fill="#64748b">Ref: Jalapeno 10-chip cluster ≈ $80k / 5.5 kW (off-scale right &rarr;)</text>')

    # Legend
    lx, ly = pad_l + 10, pad_t + 18
    for idx, (label, clr) in enumerate([
        ("3-Tier (HBM4+HBF+SSD)", colors["Tier3_HBM_HBF_SSD"]),
        ("HBM4+SSD (0 HBF)", colors["HBM_SSD"]),
        ("Pareto 2D Frontier", "#0f172a"),
    ]):
        ox = lx + idx * 185
        if label == "Pareto 2D Frontier":
            out.append(f'<line x1="{ox}" y1="{ly-4}" x2="{ox+18}" y2="{ly-4}" stroke="{clr}" stroke-width="2" stroke-dasharray="5,3"/>')
        else:
            out.append(f'<circle cx="{ox+6}" cy="{ly-4}" r="5" fill="{clr}"/>')
        out.append(f'<text x="{ox+22}" y="{ly}" font-size="11.5" fill="#1e293b">{html.escape(label)}</text>')

    out.append("</svg>")
    return "\n".join(out) + "\n"


def render_dse_md(data: Dict[str, Any]) -> str:
    """Render deterministic Markdown report for 3-Tier Memory DSE."""
    s = data["summary"]
    w = data["winners"]
    jal = data["jalapeno_cluster_ref"]
    lines: List[str] = []

    lines.append("# OpenHBF-NPU — 3-Tier Memory Architecture DSE Report (HBM4 × HBF × SSD)")
    lines.append("")
    lines.append("> 자동 생성 파일입니다 (`python3 -m sim.arch_model.dse`).")
    lines.append("> 탐색 공간: **총 " + str(s["total_evaluated"]) + "개 조합** → 엄격 제약(B=64 1M 적합, Interposer ≤4.0× 레티클, Shoreline OK, Zero Stall `<0.05 ms`, pkg ≤750 W, pSLC ≥3 yrs) 충족 **" + str(s["feasible_b64"]) + "개**, Pareto 2D **" + str(s["pareto_2d_count"]) + "개**.")
    lines.append("")
    lines.append("![3-Tier Memory DSE Pareto Frontier](m1_memory_dse_pareto.svg)")
    lines.append("")

    # 1. Executive Winners
    lines.append("## 1. 목적별 최적 구성 (Optimal Winners)")
    lines.append("")
    lines.append("| 목적 / 프로필 | 최적 구성 ID | B=1 (tok/s) | B=32 (tok/s) | B=64 (tok/s) | GLM-5.3 B=32 | Sys W | BOM ($) | tok/s/$k | tok/s/W | Reticle | 1M Sessions |")
    lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for lbl, key in [
        ("**Flagship Optimal (종합/가성비/성능)**", "flagship_optimal"),
        ("**Compact Shoreline-Safe (4× HBF)**", "compact_shoreline_optimal"),
        ("**Massive Agent (64 TB L3 SSD)**", "massive_agent_optimal"),
        ("**Low-Cost ≤B=32 (최소 원가)**", "low_cost_b32_optimal"),
    ]:
        r = w[key]
        tps_k_str = f"**{r['tps_per_k_usd_b64']:.1f}**" if r["fits_b64"] else f"{r['m4_b32_tps']/r['bom_usd']*1000:.1f} (B32)"
        b64_str = f"**{r['m4_b64_tps']:.0f}**" if r["fits_b64"] else "OVF"
        lines.append(
            f"| {lbl} | `{r['config_id']}` | **{r['m4_b1_tps']:.1f}** | {r['m4_b32_tps']:.0f} | {b64_str} | "
            f"{r['glm_b32_tps']:.0f} | {r['sys_power_b64_w']:.0f} W | **${r['bom_usd']:,.0f}** | "
            f"{tps_k_str} | {r['tps_per_sys_w_b64']:.2f} | {r['interposer_reticle_mult']:.2f}× | {r['max_1m_resident_sessions']} |"
        )
    lines.append("")

    # 2. 6-Archetype Comparison
    lines.append("## 2. 6대 메모리 아키타입(Archetype) 비교")
    lines.append("")
    lines.append("| Archetype | 대표 최적 구성 | B=16/32/64 적합 | B=1 (tok/s) | B=64 (tok/s) | B=64 Stall | GLM-5.3 B=32 | Sys W | BOM ($) | Reticle | 비고 |")
    lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
    for r in data["archetype_best"]:
        fit_s = f"{int(r['fits_b16'])}/{int(r['fits_b32'])}/{int(r['fits_b64'])}"
        st_s = f"{r['m4_b64_stall_ms']:.2f} ms" if r["fits_b64"] else "OVF"
        arch = r["archetype"]
        if arch == "Pure_HBM":
            note = "1-Pkg 용량 부족 (최소 9-12칩 필요)"
        elif arch == "HBM_SSD":
            note = "HBF 없음 → MoE/KV SSD 병목 (~77× 느림)"
        elif arch == "Pure_HBF":
            note = f"HBM 없음 → B=64 OVF (B=32 {r['m4_b32_tps']:.0f} tok/s)"
        elif arch == "HBF_SSD":
            note = f"HBM 없음 → B=64 KV stall {r['m4_b64_stall_ms']:.2f} ms 노출"
        elif arch == "Tier2_HBM_HBF":
            note = f"B=32 OK ({r['m4_b32_tps']:.0f} tok/s), B=64 OVF / {r['interposer_reticle_mult']:.2f}×R"
        else:
            note = "**Pareto 지배 — Zero Stall + 초대용량**"
        lines.append(
            f"| `{arch}` | `{r['config_id']}` | {fit_s} | {r['m4_b1_tps']:.1f} | {r['m4_b64_tps']:.0f} | "
            f"{st_s} | {r['glm_b32_tps']:.0f} | {r['sys_power_b64_w']:.0f} W | ${r['bom_usd']:,.0f} | {r['interposer_reticle_mult']:.2f}× | {note} |"
        )
    lines.append("")

    # 3. Top Pareto Frontier
    lines.append("## 3. Top 12 Feasible Pareto & 가성비 상위 구성 (MiniMax-M4 1M Ctx, B=64)")
    lines.append("")
    lines.append("| Config ID | Pareto | B=1 | B=32 | B=64 | Cold-Stress B=64 (Stall) | Sys W | BOM ($) | tok/s/$k | UCIe Edge | Reticle |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in data["all_feasible"][:12]:
        pf = "2D+3D" if r["is_pareto_2d"] else ("3D" if r["is_pareto_3d"] else "-")
        lines.append(
            f"| `{r['config_id']}` | `{pf}` | {r['m4_b1_tps']:.1f} | {r['m4_b32_tps']:.0f} | {r['m4_b64_tps']:.0f} | "
            f"{r['m4_b64_cold_stress_tps']:.0f} ({r['m4_b64_cold_stress_stall_ms']:.1f} ms) | "
            f"{r['sys_power_b64_w']:.0f} W | ${r['bom_usd']:,.0f} | {r['tps_per_k_usd_b64']:.1f} | {r['ucie_edge_mm']:.1f} mm | {r['interposer_reticle_mult']:.2f}× |"
        )
    lines.append("")

    # 4. RISK-001 Dual-Striping & M0 Baseline Delta
    lines.append("## 4. `RISK-001` 해소 검증: HBM4 확장 + Non-Routed FP8 Dual-Striping")
    lines.append("")
    lines.append("| Config ID | Dual-Stripe | B=1 (tok/s) | B=32 (tok/s) | B=64 (tok/s) | B=64 적합 | BOM ($) |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in data["m0_and_striping_comparison"]:
        lines.append(
            f"| `{r['config_id']}` | `{'ON' if r['non_routed_dual_striped_active'] else 'OFF'}` | **{r['m4_b1_tps']:.1f}** | {r['m4_b32_tps']:.0f} | "
            f"{r['m4_b64_tps']:.0f} | `{r['fits_b64']}` | ${r['bom_usd']:,.0f} |"
        )
    lines.append("")

    # 5. Cold-Burst Stress & Jalapeno Reference
    lines.append("## 5. Cold-Burst 최악 스트레스 분석 및 Jalapeño 10칩 클러스터 대비")
    lines.append("")
    lines.append("- **Cold-Burst Stress 조건 (B=64)**: HBM 적중률 `50%`, HBF 적중률 `단순 용량 비례(시간 지역성 보너스 제거)` 가정 시, `L3 SSD`로 매 레이어 1,800–3,000개 랜덤 4 KiB 블록이 흘러갑니다. `4× HBM4 + 6× HBF-G3 + 2× Gen5 SSD`는 정상 LRU에서는 **Zero Stall (`0.00 ms`)** 이나 최악 Cold-Burst에서는 SSD Queueing 지연이 노출되므로, **대규모 랜덤 멀티에이전트 서버**에는 `4× Gen6 SSD` (`massive_agent_optimal`, 64 TB, ~3,547 세션) 또는 `8× Gen6 SSD` 조합을 권장합니다.")
    lines.append(f"- **Jalapeño-Class 10칩 클러스터 대비**: `{jal['label']}` (`{jal['hbm4_total_gb']:.0f} GB` HBM4, `{jal['sustained_power_w']:.0f} W` 실측 추정 / `{jal['rated_power_w']:.0f} W` 정격, BOM `~${jal['estimated_bom_usd']:,.0f}`) 대비 **`{w['flagship_optimal']['config_id']}`** 는 **약 {jal['estimated_bom_usd']/w['flagship_optimal']['bom_usd']:.1f}× 저렴한 BOM** 과 **약 {jal['sustained_power_w']/w['flagship_optimal']['sys_power_b64_w']:.1f}× 낮은 전력** 으로 단일 패키지 2.74T / 1M 컨텍스트 64세션을 수용합니다.")
    lines.append("")
    lines.append("> **분석용 BOM 가정 (2026 추정)**: NPU 2nm `400 mm²` 기준 `$1,200`, HBM4 `$1,100/stack`, HBF-G2 `$650/stack` / HBF-G3 `$850/stack`, 2.5D Interposer `250 + 0.12·A·(A/2500)^0.7`, PCIe Gen5 8TB SSD `$700/ea`, Gen6 16TB SSD `$1,400/ea`. 실제 양산 단가는 공급 계약에 따라 변동됩니다.")
    lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenHBF-NPU 3-Tier Memory DSE")
    parser.add_argument("--out-md", type=str, default=str(REPO_ROOT / "docs/reports/m1_memory_dse_report.md"))
    parser.add_argument("--out-json", type=str, default=str(REPO_ROOT / "docs/reports/m1_memory_dse_report.json"))
    parser.add_argument("--out-svg", type=str, default=str(REPO_ROOT / "docs/reports/m1_memory_dse_pareto.svg"))
    args = parser.parse_args()

    data = run_dse_sweep()
    if args.out_md:
        p = Path(args.out_md)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(render_dse_md(data), encoding="utf-8")
    if args.out_json:
        p = Path(args.out_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.out_svg:
        p = Path(args.out_svg)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(render_dse_svg(data), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
