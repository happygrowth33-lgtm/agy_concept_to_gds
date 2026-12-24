"""Tiered memory placement, SK hynix HBF fetch/stream timing, and NAND endurance models."""

from __future__ import annotations

import math
from typing import Tuple

from .schema import (
    EnduranceReport,
    HardwareConfig,
    MemoryFootprint,
    ModelConfig,
    compute_model_stats,
)


def compute_memory_footprint(
    model: ModelConfig,
    hw: HardwareConfig,
    context_len: int,
    concurrent_sessions: int,
    working_set_multiplier: float = 2.0,
) -> MemoryFootprint:
    """Place model weights, compressed indexer, and KV caches across HBM4 and HBF."""
    stats = compute_model_stats(model)

    ctx_scale = context_len / 1_048_576.0
    total_kv_gb = concurrent_sessions * stats.kv_1m_gb * ctx_scale
    total_idx_gb = concurrent_sessions * stats.indexer_1m_gb * ctx_scale

    # Pin first `m` layers (which have no lookahead window) in HBM4 when available
    pinned_layers = min(model.lookahead_layers, model.num_layers) if hw.hbm_stacks > 0 else 0
    pinned_kv_gb = total_kv_gb * (pinned_layers / model.num_layers)

    if hw.hbm_stacks > 0:
        hbm_fixed_gb = stats.non_routed_weight_gb + stats.draft_weight_gb + total_idx_gb + pinned_kv_gb
        hbm_spare_gb = max(0.0, hw.hbm_total_gb - hbm_fixed_gb)
        fits_hbm_fixed = hbm_fixed_gb <= hw.hbm_total_gb

        # Allocate spare HBM4 first to MFlashKV exact-LRU hot KV pool (up to working set * 4),
        # then any remaining capacity caches hot routed MoE experts.
        active_ws_gb = (
            concurrent_sessions
            * model.num_layers
            * model.sparse_topk_blocks
            * model.kv_block_bytes
            * working_set_multiplier
            / 1e9
        )
        active_ws_gb = min(active_ws_gb, max(0.0, total_kv_gb - pinned_kv_gb))

        # Target storing up to 35% of remaining KV or 2x active working set (whichever larger, bounded by spare)
        desired_kv_pool_gb = min(
            max(0.0, total_kv_gb - pinned_kv_gb),
            max(active_ws_gb * 2.0, (total_kv_gb - pinned_kv_gb) * 0.25),
        )
        hbm_kv_pool_gb = min(hbm_spare_gb, desired_kv_pool_gb)
        hbm_hot_expert_gb = min(stats.routed_weight_gb, max(0.0, hbm_spare_gb - hbm_kv_pool_gb))

        rem_weight_gb = max(0.0, stats.routed_weight_gb - hbm_hot_expert_gb)
        cold_kv_total_gb = max(0.0, total_kv_gb - pinned_kv_gb)

        if active_ws_gb <= 1e-9:
            hit_rate = 0.95 if cold_kv_total_gb <= hbm_kv_pool_gb else 0.0
        else:
            ratio = hbm_kv_pool_gb / active_ws_gb
            # Smooth LRU saturation model capped realistically at 0.92 for sparse long-context access
            hit_rate = min(0.92, max(0.0, 0.92 * (1.0 - math.exp(-1.15 * ratio))))

        hot_expert_fraction = (
            hbm_hot_expert_gb / stats.routed_weight_gb if stats.routed_weight_gb > 0 else 0.0
        )
        notes = "Tiered HBM4 + HBF (MFlashKV exact-LRU hot pool + hot expert caching)"
    else:
        # Pure-HBF mode: On-chip SRAM only, all weights and KV reside in HBF
        hbm_fixed_gb = 0.0
        hbm_kv_pool_gb = 0.0
        hbm_hot_expert_gb = 0.0
        rem_weight_gb = stats.non_routed_weight_gb + stats.draft_weight_gb + stats.routed_weight_gb
        cold_kv_total_gb = total_kv_gb + total_idx_gb
        # On-chip SRAM captures only minimal immediate temporal locality
        hit_rate = 0.0
        hot_expert_fraction = 0.0
        fits_hbm_fixed = True
        notes = "Pure-HBF + On-Chip SRAM (no HBM4)"

    # Optional non-routed FP8 dual-striping across HBM4 + HBF weight zone
    non_routed_dual_striped = False
    stripe_replica_gb = 0.0
    if (
        hw.dual_stripe_non_routed
        and hw.hbm_stacks > 0
        and hw.hbf_stacks > 0
        and not hw.is_nvme_offload
    ):
        total_nr_bw = hw.hbm_eff_bw_gbs + hw.effective_hbf_sustained_bw_gbs
        if total_nr_bw > 0:
            share = hw.effective_hbf_sustained_bw_gbs / total_nr_bw
            need_rep = stats.non_routed_weight_gb * share
            if rem_weight_gb + need_rep <= hw.hbf_weight_zone_gb:
                non_routed_dual_striped = True
                stripe_replica_gb = need_rep

    # Exact M0 2-tier path (preserved bit-for-bit when no L3 SSD and HBF stacks > 0)
    ssd_weight_used_gb = 0.0
    ssd_kv_used_gb = 0.0
    hbf_kv_hit_rate = 1.0
    fits_ssd_zone = True

    if hw.has_l3_ssd or hw.hbf_stacks == 0:
        if hw.hbf_stacks > 0 and not hw.is_nvme_offload:
            avail_hbf_wt_gb = max(0.0, hw.hbf_weight_zone_gb - stripe_replica_gb)
            hbf_weight_gb = min(rem_weight_gb, avail_hbf_wt_gb)
            ssd_weight_used_gb = max(0.0, rem_weight_gb - hbf_weight_gb)
            hbf_kv_gb = min(cold_kv_total_gb, hw.hbf_kv_zone_gb)
            ssd_kv_used_gb = max(0.0, cold_kv_total_gb - hbf_kv_gb)
            if ssd_kv_used_gb <= 1e-9:
                hbf_kv_hit_rate = 1.0
            else:
                cap_ratio = hw.hbf_kv_zone_gb / max(1e-9, cold_kv_total_gb)
                hbf_kv_hit_rate = min(
                    0.98, cap_ratio + (1.0 - cap_ratio) * 0.55 * (1.0 - math.exp(-2.0 * cap_ratio))
                )
            notes = (
                "3-Tier HBM4 + HBF + NVMe SSD"
                if hw.hbm_stacks > 0
                else "2-Tier HBF + NVMe SSD (no HBM4)"
            )
        else:
            hbf_weight_gb = 0.0
            hbf_kv_gb = 0.0
            hbf_kv_hit_rate = 0.0
            ssd_weight_used_gb = rem_weight_gb
            ssd_kv_used_gb = cold_kv_total_gb
            notes = "2-Tier HBM4 + NVMe SSD (no HBF)" if hw.has_l3_ssd else "Pure HBM4 (no HBF/SSD)"

        if hw.has_l3_ssd:
            ssd_total_used_gb = ssd_weight_used_gb + ssd_kv_used_gb
            fits_ssd_zone = ssd_total_used_gb <= hw.ssd_total_gb
            fits_weights = (ssd_weight_used_gb <= 1e-9) or fits_ssd_zone
            fits_kv_zone = (ssd_kv_used_gb <= 1e-9) or fits_ssd_zone
        else:
            fits_weights = ssd_weight_used_gb <= 1e-9
            fits_kv_zone = ssd_kv_used_gb <= 1e-9
    else:
        hbf_weight_gb = rem_weight_gb
        hbf_kv_gb = cold_kv_total_gb
        fits_weights = (hbf_weight_gb + stripe_replica_gb) <= hw.hbf_weight_zone_gb
        fits_kv_zone = hbf_kv_gb <= hw.hbf_kv_zone_gb

    if non_routed_dual_striped:
        notes += " + Dual-Striped NR"

    if hw.hbf_stacks > 0 or hw.has_l3_ssd:
        avail_kv_total_gb = hw.hbf_kv_zone_gb + max(0.0, hw.ssd_total_gb - ssd_weight_used_gb)
        max_1m_sessions = int(max(0.0, avail_kv_total_gb) / max(1e-9, stats.kv_1m_gb))
    else:
        avail_hbm_kv = max(
            0.0,
            hw.hbm_total_gb - stats.non_routed_weight_gb - stats.draft_weight_gb - stats.routed_weight_gb,
        )
        max_1m_sessions = int(avail_hbm_kv / max(1e-9, stats.kv_1m_gb))

    return MemoryFootprint(
        non_routed_weight_gb=stats.non_routed_weight_gb,
        routed_weight_gb=stats.routed_weight_gb,
        draft_weight_gb=stats.draft_weight_gb,
        total_kv_cache_gb=total_kv_gb,
        total_indexer_cache_gb=total_idx_gb,
        pinned_kv_gb=pinned_kv_gb,
        hbm_used_fixed_gb=hbm_fixed_gb,
        hbm_kv_pool_gb=hbm_kv_pool_gb,
        hbm_hot_expert_cache_gb=hbm_hot_expert_gb,
        hbf_weight_used_gb=hbf_weight_gb,
        hbf_kv_used_gb=hbf_kv_gb,
        hbm_kv_hit_rate=hit_rate,
        hot_expert_fraction=hot_expert_fraction,
        fits_weights=fits_weights,
        fits_kv_zone=fits_kv_zone,
        fits_hbm_fixed=fits_hbm_fixed,
        notes=notes,
        ssd_weight_used_gb=ssd_weight_used_gb,
        ssd_kv_used_gb=ssd_kv_used_gb,
        hbf_kv_hit_rate=hbf_kv_hit_rate,
        fits_ssd_zone=fits_ssd_zone,
        non_routed_dual_striped=non_routed_dual_striped,
        max_1m_resident_sessions=max_1m_sessions,
    )


def model_hbf_kv_fetch_us(
    num_blocks: int,
    block_bytes: int,
    hw: HardwareConfig,
    override_tR_4kb_us: float | None = None,
) -> Tuple[float, float, float, float]:
    """Model parallel random 4 KiB KV block reads across HBF planes or NVMe SSDs.

    Returns:
        (total_fetch_us, nand_sense_us, xfer_us, overhead_us)
    """
    if num_blocks <= 0:
        return (0.0, 0.0, 0.0, 0.0)

    tR_us = hw.hbf_tR_4kb_us if override_tR_4kb_us is None else override_tR_4kb_us
    total_planes = hw.total_planes
    rounds = math.ceil(num_blocks / total_planes)
    nand_sense_us = rounds * tR_us

    total_bytes = num_blocks * block_bytes
    eff_bw_gbs = max(1e-6, hw.effective_hbf_sustained_bw_gbs)
    # 1 GB/s = 1e9 B/s = 1e3 B/us
    xfer_us = total_bytes / (eff_bw_gbs * 1e3)
    overhead_us = hw.ucie_rtt_us + hw.ecc_decode_us + hw.base_die_sched_us

    # Sensing across pipelined planes overlaps partially with data transfer of prior rounds
    if rounds == 1:
        total_fetch_us = nand_sense_us + xfer_us + overhead_us
    else:
        total_fetch_us = max(nand_sense_us, xfer_us) + min(tR_us, xfer_us / rounds) + overhead_us

    return (total_fetch_us, nand_sense_us, xfer_us, overhead_us)


def model_hbf_expert_stream_us(
    unique_experts: float,
    expert_bytes: float,
    hw: HardwareConfig,
) -> float:
    """Model multi-plane striped FP4/FP8 MoE expert streaming from HBF."""
    if unique_experts <= 0.0 or expert_bytes <= 0.0:
        return 0.0

    total_bytes = unique_experts * expert_bytes
    eff_bw_gbs = max(1e-6, hw.effective_hbf_sustained_bw_gbs)
    # Experts are striped sequentially across many planes; only initial page sense is exposed.
    init_sense_us = hw.hbf_tR_weight_us * 0.25 if not hw.is_nvme_offload else hw.hbf_tR_weight_us
    xfer_us = total_bytes / (eff_bw_gbs * 1e3)
    overhead_us = hw.ucie_rtt_us + hw.ecc_decode_us
    return init_sense_us + xfer_us + overhead_us


def model_ssd_kv_fetch_us(
    num_blocks: int,
    block_bytes: int,
    hw: HardwareConfig,
) -> Tuple[float, float, float, float]:
    """Model parallel random 4 KiB KV block reads from L3 PCIe Gen5/Gen6 NVMe SSD tier."""
    if num_blocks <= 0:
        return (0.0, 0.0, 0.0, 0.0)
    if not hw.has_l3_ssd:
        return (1e9, 1e9, 0.0, 0.0)

    total_planes = hw.ssd_total_planes
    rounds = math.ceil(num_blocks / total_planes)
    nand_sense_us = rounds * hw.ssd_tR_4kb_us
    total_bytes = num_blocks * block_bytes
    eff_bw_gbs = max(1e-6, hw.ssd_eff_bw_gbs)
    xfer_us = total_bytes / (eff_bw_gbs * 1e3)
    overhead_us = hw.ssd_rtt_us + 3.0  # PCIe + NVMe controller + ECC
    if rounds == 1:
        total_fetch_us = nand_sense_us + xfer_us + overhead_us
    else:
        total_fetch_us = max(nand_sense_us, xfer_us) + min(hw.ssd_tR_4kb_us, xfer_us / rounds) + overhead_us
    return (total_fetch_us, nand_sense_us, xfer_us, overhead_us)


def model_ssd_expert_stream_us(
    unique_experts: float,
    expert_bytes: float,
    hw: HardwareConfig,
) -> float:
    """Model MoE expert streaming from L3 PCIe Gen5/Gen6 NVMe SSD tier."""
    if unique_experts <= 0.0 or expert_bytes <= 0.0:
        return 0.0
    if not hw.has_l3_ssd:
        return 1e9
    total_bytes = unique_experts * expert_bytes
    eff_bw_gbs = max(1e-6, hw.ssd_eff_bw_gbs)
    xfer_us = total_bytes / (eff_bw_gbs * 1e3)
    return hw.ssd_tR_4kb_us + xfer_us + hw.ssd_rtt_us + 3.0


def model_nand_endurance(
    model: ModelConfig,
    hw: HardwareConfig,
    sustained_total_tps: float,
    kv_write_ratio: float = 1.0,
) -> EnduranceReport:
    """Estimate NAND KV-zone endurance, DWPD, and operating lifetime."""
    kv_zone_gb = hw.hbf_kv_zone_gb
    pe_cycles = hw.hbf_kv_pe_cycles
    waf = hw.hbf_waf
    total_tbw_tb = kv_zone_gb * pe_cycles / 1000.0

    kv_bytes_per_tok = model.kv_bytes_per_token_all_layers * kv_write_ratio
    bytes_per_sec = sustained_total_tps * kv_bytes_per_tok * waf
    daily_tb = bytes_per_sec * 86_400.0 / 1e12
    dwpd = (daily_tb * 1000.0 / kv_zone_gb) if kv_zone_gb > 0 else 0.0
    lifetime_years = (total_tbw_tb / (daily_tb * 365.0)) if daily_tb > 0 else 999.0

    return EnduranceReport(
        kv_zone_gb=kv_zone_gb,
        pe_cycles=pe_cycles,
        waf=waf,
        total_tbw_tb=total_tbw_tb,
        kv_bytes_written_per_tok=kv_bytes_per_tok,
        sustained_total_tps=sustained_total_tps,
        daily_tb_written=daily_tb,
        dwpd=dwpd,
        estimated_lifetime_years=lifetime_years,
    )
