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


def zipf_cache_hit_rate(num_experts: int, cached_experts: float, alpha: float) -> float:
    """Exact discrete Zipf CDF fraction captured by the top `cached_experts` items."""
    if num_experts <= 0 or cached_experts <= 0.0:
        return 0.0
    if cached_experts >= num_experts:
        return 1.0
    if alpha <= 0.0:
        return cached_experts / num_experts

    weights = [(i + 1) ** (-alpha) for i in range(num_experts)]
    total = sum(weights)
    k_int = int(math.floor(cached_experts))
    frac = cached_experts - k_int
    cdf = sum(weights[:k_int])
    if k_int < num_experts and frac > 0.0:
        cdf += weights[k_int] * frac
    return min(1.0, max(0.0, cdf / total))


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

        if hw.hbm_reserve_for_hot_experts_gb > 0.0:
            rem_kv_gb = max(0.0, total_kv_gb - pinned_kv_gb)
            min_kv_pool = min(rem_kv_gb, max(active_ws_gb * 4.0, 24.0))
            kv_base = min(hbm_spare_gb, min_kv_pool)
            hbm_hot_expert_gb = min(
                stats.routed_weight_gb,
                hw.hbm_reserve_for_hot_experts_gb,
                max(0.0, hbm_spare_gb - kv_base),
            )
            hbm_kv_pool_gb = min(rem_kv_gb, max(0.0, hbm_spare_gb - hbm_hot_expert_gb))
        else:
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
        hot_expert_hit_rate = (
            zipf_cache_hit_rate(
                model.num_routed_experts,
                hot_expert_fraction * model.num_routed_experts,
                hw.moe_zipf_alpha,
            )
            if hw.moe_zipf_alpha > 0.0
            else hot_expert_fraction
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
        hot_expert_hit_rate = 0.0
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
        hot_expert_hit_rate=hot_expert_hit_rate,
    )


def model_hbf_kv_fetch_us(
    num_blocks: int,
    block_bytes: int,
    hw: HardwareConfig,
    override_tR_4kb_us: float | None = None,
    bw_scale: float = 1.0,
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
    eff_bw_gbs = max(1e-6, hw.effective_hbf_sustained_bw_gbs * bw_scale)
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
    bw_scale: float = 1.0,
) -> float:
    """Model multi-plane striped FP4/FP8 MoE expert streaming from HBF."""
    if unique_experts <= 0.0 or expert_bytes <= 0.0:
        return 0.0

    total_bytes = unique_experts * expert_bytes
    eff_bw_gbs = max(1e-6, hw.effective_hbf_sustained_bw_gbs * bw_scale)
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
    sustained_hbf_read_gbs: float = 0.0,
    weight_footprint_gb: float = 0.0,
) -> EnduranceReport:
    """Estimate NAND KV-zone endurance, Read-Disturb refresh wear, DWPD, and lifetime."""
    kv_zone_gb = hw.hbf_kv_zone_gb
    pe_cycles = hw.hbf_kv_pe_cycles
    waf = hw.hbf_waf
    total_tbw_tb = kv_zone_gb * pe_cycles / 1000.0

    kv_bytes_per_tok = model.kv_bytes_per_token_all_layers * kv_write_ratio
    bytes_per_sec = sustained_total_tps * kv_bytes_per_tok * waf
    daily_tb = bytes_per_sec * 86_400.0 / 1e12
    dwpd = (daily_tb * 1000.0 / kv_zone_gb) if kv_zone_gb > 0 else 0.0
    kv_write_life_yrs = (total_tbw_tb / (daily_tb * 365.0)) if daily_tb > 0 else 999.0

    rd_erases_per_day = 0.0
    rd_life_yrs = 999.0
    refresh_write_gbs = 0.0
    limiting = "kv_write"
    est_life_yrs = kv_write_life_yrs

    if hw.hbf_read_disturb_interval > 0 and sustained_hbf_read_gbs > 0.0 and hw.hbf_stacks > 0:
        refresh_mult = 4.2 if hw.hbf_refresh_policy == "selective_hbfresh" else 1.0
        pool_gb = (
            hw.hbf_total_gb
            if (hw.hbf_wear_level_full_stack and hw.hbf_cell_mode == "full_slc")
            else max(1e-6, weight_footprint_gb if weight_footprint_gb > 0.0 else hw.hbf_weight_zone_gb)
        )
        rpb_s = hw.hbf_pages_per_block * (sustained_hbf_read_gbs / pool_gb)
        rd_erases_per_day = (86_400.0 * rpb_s) / (hw.hbf_read_disturb_interval * refresh_mult)
        pe_eff = hw.hbf_kv_pe_cycles if hw.hbf_cell_mode == "full_slc" else hw.hbf_weight_pe_cycles
        rd_life_yrs = (pe_eff / (rd_erases_per_day * 365.0)) if rd_erases_per_day > 0.0 else 999.0
        refresh_write_gbs = (rd_erases_per_day * pool_gb) / 86_400.0

        if hw.hbf_cell_mode == "full_slc":
            if kv_zone_gb > 0.0:
                kv_erases_per_day = (daily_tb * 1000.0) / max(1e-6, hw.hbf_total_gb)
                kv_write_life_yrs = (
                    pe_eff / (kv_erases_per_day * 365.0) if kv_erases_per_day > 0.0 else 999.0
                )
            else:
                kv_erases_per_day = 0.0
                kv_write_life_yrs = 999.0
            combined_erases = rd_erases_per_day + kv_erases_per_day
            est_life_yrs = (pe_eff / (combined_erases * 365.0)) if combined_erases > 0.0 else 999.0
            if rd_erases_per_day >= 2.0 * kv_erases_per_day:
                limiting = "read_disturb"
            elif kv_erases_per_day >= 2.0 * rd_erases_per_day:
                limiting = "kv_write"
            else:
                limiting = "combined"
        else:
            est_life_yrs = min(kv_write_life_yrs, rd_life_yrs)
            limiting = "read_disturb" if rd_life_yrs < kv_write_life_yrs else "kv_write"

    return EnduranceReport(
        kv_zone_gb=kv_zone_gb,
        pe_cycles=pe_cycles,
        waf=waf,
        total_tbw_tb=total_tbw_tb,
        kv_bytes_written_per_tok=kv_bytes_per_tok,
        sustained_total_tps=sustained_total_tps,
        daily_tb_written=daily_tb,
        dwpd=dwpd,
        estimated_lifetime_years=est_life_yrs,
        read_disturb_erases_per_day=rd_erases_per_day,
        read_disturb_lifetime_years=rd_life_yrs,
        kv_write_lifetime_years=kv_write_life_yrs,
        limiting_mechanism=limiting,
        refresh_write_gbs=refresh_write_gbs,
    )
