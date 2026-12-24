"""Cycle-approximate decode and prefill simulator for MoE + MSA2/MLA models on HBF-NPU."""

from __future__ import annotations

from dataclasses import replace
import math
from typing import List, Tuple

from .memory_model import (
    compute_memory_footprint,
    model_hbf_expert_stream_us,
    model_hbf_kv_fetch_us,
    model_nand_endurance,
    model_ssd_expert_stream_us,
    model_ssd_kv_fetch_us,
)
from .ppa_model import estimate_ppa
from .schema import (
    HardwareConfig,
    LayerTimingBreakdown,
    ModelConfig,
    PrefillResult,
    SimulationResult,
    compute_model_stats,
)


def _expected_unique_experts(num_experts: int, top_k: int, batch_tokens: float) -> float:
    """Coupon-collector expectation for unique routed experts activated in one layer."""
    if batch_tokens <= 0:
        return 0.0
    p_not_picked = max(0.0, 1.0 - (top_k / num_experts))
    return num_experts * (1.0 - (p_not_picked ** batch_tokens))


def _zipf_expected_hot_cold_experts(
    num_experts: int,
    top_k: int,
    batch_tokens: float,
    cached_frac: float,
    alpha: float,
) -> Tuple[float, float]:
    """Expected unique hot (HBM-cached) and cold (HBF/SSD) experts under Zipf skew."""
    if num_experts <= 0 or batch_tokens <= 0:
        return (0.0, 0.0)
    weights = [(i + 1) ** (-alpha) for i in range(num_experts)]
    z = sum(weights)
    k_cached = max(0, min(num_experts, int(round(cached_frac * num_experts))))
    hot_u = 0.0
    cold_u = 0.0
    for i, w in enumerate(weights):
        q_i = min(0.99, top_k * (w / z))
        prob_hit = 1.0 - ((1.0 - q_i) ** batch_tokens)
        if i < k_cached:
            hot_u += prob_hit
        else:
            cold_u += prob_hit
    return (hot_u, cold_u)


def simulate_prefill(
    model: ModelConfig,
    hw: HardwareConfig,
    prompt_len: int = 32768,
) -> PrefillResult:
    """Estimate prefill time-to-first-token (TTFT) for a single long prompt."""
    stats = compute_model_stats(model)
    d = model.hidden_size

    # Active FLOPs per token: non-routed FP8 + routed FP4 + sparse attention core
    non_routed_flops_per_tok = 2.0 * (stats.non_routed_params_b - model.vision_encoder_params_b) * 1e9
    routed_flops_per_tok = 2.0 * (model.num_moe_layers * model.top_k_experts * stats.routed_expert_params_m * 1e6)
    attn_core_flops_per_tok = (
        2.0
        * model.num_layers
        * model.num_q_heads
        * model.sparse_topk_blocks
        * model.kv_block_tokens
        * (model.qk_head_dim + model.value_dim)
    )

    fp8_tflops = hw.npu_peak_tflops_fp8 * hw.npu_compute_efficiency
    fp4_tflops = hw.npu_peak_tflops_fp4 * hw.npu_compute_efficiency

    compute_s = (
        (non_routed_flops_per_tok + attn_core_flops_per_tok) * prompt_len / (fp8_tflops * 1e12)
        + (routed_flops_per_tok * prompt_len) / (fp4_tflops * 1e12)
    )

    # During large prefill, nearly all experts are read once per layer from HBF/SSD
    hbm_bytes = stats.non_routed_weight_gb * 1e9 if hw.hbm_stacks > 0 else 0.0
    hbf_bytes = (
        stats.routed_weight_gb * 1e9
        if hw.hbm_stacks > 0
        else (stats.non_routed_weight_gb + stats.routed_weight_gb) * 1e9
    )
    kv_write_bytes = prompt_len * model.kv_bytes_per_token_all_layers

    hbm_s = hbm_bytes / (max(1e-6, hw.hbm_eff_bw_gbs) * 1e9) if hw.hbm_stacks > 0 else 0.0
    if hw.hbf_stacks > 0:
        cold_bw = hw.effective_hbf_sustained_bw_gbs
    elif hw.has_l3_ssd:
        cold_bw = hw.ssd_eff_bw_gbs
    else:
        cold_bw = hw.hbm_eff_bw_gbs
    hbf_s = (hbf_bytes + kv_write_bytes) / (max(1e-6, cold_bw) * 1e9)
    mem_s = max(hbm_s, hbf_s)

    ttft_s = max(compute_s, mem_s) + 0.15 * min(compute_s, mem_s)
    ttft_ms = ttft_s * 1e3
    return PrefillResult(
        prompt_len=prompt_len,
        compute_ms=compute_s * 1e3,
        mem_ms=mem_s * 1e3,
        ttft_ms=ttft_ms,
        prefill_tps=prompt_len / max(1e-9, ttft_s),
    )


def simulate_decode(
    model: ModelConfig,
    hw: HardwareConfig,
    batch_size: int = 16,
    context_len: int = 131072,
    use_draft: bool = True,
    override_tR_4kb_us: float | None = None,
    override_hbm_kv_hit_rate: float | None = None,
    override_lookahead_layers: int | None = None,
    override_hbf_kv_hit_rate: float | None = None,
    _thermal_pass: int = 0,
    _bw_scale: float = 1.0,
) -> SimulationResult:
    """Run layer-by-layer cycle-approximate decode simulation."""
    stats = compute_model_stats(model)
    eff_draft_tokens = model.draft_avg_accepted_tokens if use_draft else 1.0
    b_eff = batch_size * eff_draft_tokens
    lookahead = model.lookahead_layers if override_lookahead_layers is None else override_lookahead_layers

    footprint = compute_memory_footprint(model, hw, context_len, batch_size)
    kv_hit_rate = footprint.hbm_kv_hit_rate if override_hbm_kv_hit_rate is None else override_hbm_kv_hit_rate
    hbf_kv_hit_rate = (
        footprint.hbf_kv_hit_rate if override_hbf_kv_hit_rate is None else override_hbf_kv_hit_rate
    )
    use_l3_path = hw.has_l3_ssd or hw.hbf_stacks == 0

    fp8_tflops = max(1e-6, hw.npu_peak_tflops_fp8 * hw.npu_compute_efficiency)
    fp4_tflops = max(1e-6, hw.npu_peak_tflops_fp4 * hw.npu_compute_efficiency)
    hbf_bw_gbs = max(1e-6, hw.effective_hbf_sustained_bw_gbs * _bw_scale)
    hbm_bw_gbs = max(1e-6, hw.hbm_eff_bw_gbs) if hw.hbm_stacks > 0 else hbf_bw_gbs

    def _striped_non_routed_read_us(nbytes: float) -> float:
        t_hbm = nbytes / (hbm_bw_gbs * 1e3) + hw.hbm_latency_us
        ovh = hw.hbf_tR_weight_us * 0.25 + hw.ucie_rtt_us + hw.ecc_decode_us
        t_comb = (nbytes / 1e3 + ovh * hbf_bw_gbs) / max(1e-6, hbm_bw_gbs + hbf_bw_gbs)
        return min(t_hbm, max(ovh, t_comb))

    # Per-layer compute & memory constants
    attn_weight_bytes = stats.attn_params_per_layer_m * 1e6 * model.non_routed_weight_bytes_per_param
    attn_proj_flops = 2.0 * stats.attn_params_per_layer_m * 1e6 * b_eff
    selected_tokens = model.sparse_topk_blocks * model.kv_block_tokens
    attn_core_flops = (
        2.0
        * b_eff
        * model.num_q_heads
        * selected_tokens
        * (model.qk_head_dim + model.value_dim)
    )
    attn_compute_us = (attn_proj_flops + attn_core_flops) / (fp8_tflops * 1e6)

    # Attention weights live in HBM4 when present (optionally dual-striped across HBM4+HBF), otherwise HBF
    if footprint.non_routed_dual_striped:
        attn_mem_us = _striped_non_routed_read_us(attn_weight_bytes)
    elif hw.hbm_stacks > 0:
        attn_mem_us = attn_weight_bytes / (hbm_bw_gbs * 1e3) + hw.hbm_latency_us
    else:
        attn_mem_us = (
            attn_weight_bytes / (hbf_bw_gbs * 1e3)
            + hw.hbf_tR_weight_us
            + hw.ucie_rtt_us
            + hw.ecc_decode_us
        )
    # Include HBM hit KV read time
    total_selected_blocks_per_layer = int(round(batch_size * model.sparse_topk_blocks * (1.0 + 0.1 * (eff_draft_tokens - 1.0))))
    hit_kv_bytes = total_selected_blocks_per_layer * kv_hit_rate * model.kv_block_bytes
    if hw.hbm_stacks > 0:
        attn_mem_us += hit_kv_bytes / (hbm_bw_gbs * 1e3)
    attn_total_us = max(attn_compute_us, attn_mem_us) + 0.15 * min(attn_compute_us, attn_mem_us)

    # Indexer cost (scans 4x-compressed index cache from HBM4 / HBF)
    idx_tokens_per_req = context_len / max(1, model.indexer_compress_ratio)
    idx_cache_bytes_per_layer = batch_size * idx_tokens_per_req * model.indexer_dim * model.indexer_bytes_per_elem
    idx_flops = 2.0 * b_eff * model.indexer_heads * idx_tokens_per_req * model.indexer_dim
    # IndexShare amortizes indexer scoring across `indexer_reuse_layers` layers
    idx_scale = 1.0 / max(1, model.indexer_reuse_layers)
    idx_comp_us = (idx_flops * idx_scale) / (fp4_tflops * 1e6 if model.indexer_bytes_per_elem < 0.8 else fp8_tflops * 1e6)
    if hw.hbm_stacks > 0:
        idx_mem_us = (idx_cache_bytes_per_layer * idx_scale) / (hbm_bw_gbs * 1e3) + hw.hbm_latency_us
    else:
        idx_mem_us = (idx_cache_bytes_per_layer * idx_scale) / (hbf_bw_gbs * 1e3) + hw.hbf_tR_4kb_us + hw.ucie_rtt_us
    indexer_us = max(idx_comp_us, idx_mem_us) + 0.1 * min(idx_comp_us, idx_mem_us)

    # Dense FFN (used by first 3 layers of GLM-5.3)
    dense_ffn_params = 3.0 * model.hidden_size * model.dense_ffn_dim
    dense_ffn_bytes = dense_ffn_params * model.non_routed_weight_bytes_per_param
    dense_ffn_comp_us = (2.0 * b_eff * dense_ffn_params) / (fp8_tflops * 1e6)
    if footprint.non_routed_dual_striped:
        dense_ffn_mem_us = _striped_non_routed_read_us(dense_ffn_bytes)
    elif hw.hbm_stacks > 0:
        dense_ffn_mem_us = dense_ffn_bytes / (hbm_bw_gbs * 1e3)
    else:
        dense_ffn_mem_us = dense_ffn_bytes / (hbf_bw_gbs * 1e3) + hw.hbf_tR_weight_us
    dense_ffn_total_us = max(dense_ffn_comp_us, dense_ffn_mem_us) + 0.15 * min(dense_ffn_comp_us, dense_ffn_mem_us)

    # MoE layer constants (shared expert in HBM4/FP8 + routed experts streamed from HBF/FP4 or SSD)
    shared_params = stats.shared_expert_params_per_layer_m * 1e6
    shared_bytes = shared_params * model.non_routed_weight_bytes_per_param
    shared_comp_us = (2.0 * b_eff * shared_params) / (fp8_tflops * 1e6)
    shared_mem_us = (
        shared_bytes / (hbm_bw_gbs * 1e3)
        if hw.hbm_stacks > 0
        else shared_bytes / (hbf_bw_gbs * 1e3) + hw.hbf_tR_weight_us * 0.5
    )

    unique_experts = _expected_unique_experts(model.num_routed_experts, model.top_k_experts, b_eff)
    expert_params = stats.routed_expert_params_m * 1e6
    expert_bytes = expert_params * model.routed_weight_bytes_per_param

    if hw.moe_zipf_alpha > 0.0 and footprint.hot_expert_fraction > 0.0:
        hot_experts, cold_experts = _zipf_expected_hot_cold_experts(
            model.num_routed_experts,
            model.top_k_experts,
            b_eff,
            footprint.hot_expert_fraction,
            hw.moe_zipf_alpha,
        )
        unique_experts = hot_experts + cold_experts
    else:
        hot_experts = unique_experts * footprint.hot_expert_fraction
        cold_experts = unique_experts - hot_experts

    if use_l3_path:
        cold_total_gb = footprint.hbf_weight_used_gb + footprint.ssd_weight_used_gb
        hbf_wt_frac = (footprint.hbf_weight_used_gb / cold_total_gb) if cold_total_gb > 1e-9 else 0.0
        hbf_experts = cold_experts * hbf_wt_frac
        ssd_experts = cold_experts - hbf_experts
    else:
        hbf_experts = cold_experts
        ssd_experts = 0.0

    routed_flops = 2.0 * b_eff * model.top_k_experts * expert_params
    routed_comp_us = routed_flops / (fp4_tflops * 1e6 if model.routed_weight_bytes_per_param < 0.8 else fp8_tflops * 1e6)

    hot_expert_mem_us = (hot_experts * expert_bytes) / (hbm_bw_gbs * 1e3) if hw.hbm_stacks > 0 else 0.0
    cold_expert_mem_us = (
        model_hbf_expert_stream_us(hbf_experts, expert_bytes, hw, bw_scale=_bw_scale)
        if (hbf_experts > 0.0 and hw.hbf_stacks > 0)
        else 0.0
    )
    ssd_expert_mem_us = (
        model_ssd_expert_stream_us(ssd_experts, expert_bytes, hw)
        if ssd_experts > 0.0
        else 0.0
    )

    moe_comp_us = shared_comp_us + routed_comp_us
    # Shared HBM reads overlap with cold HBF/SSD streaming; Pure-HBF serializes shared+cold on HBF link
    moe_mem_us = (
        max(shared_mem_us + hot_expert_mem_us, cold_expert_mem_us, ssd_expert_mem_us)
        if hw.hbm_stacks > 0
        else max(shared_mem_us + cold_expert_mem_us, ssd_expert_mem_us)
    )
    moe_total_us = max(moe_comp_us, moe_mem_us) + 0.15 * min(moe_comp_us, moe_mem_us)

    # Layer-by-layer simulation with lookahead window overlapping KV prefetch
    layer_records: List[LayerTimingBreakdown] = []
    total_attn_us = 0.0
    total_idx_us = 0.0
    total_moe_us = 0.0
    total_kv_stall_us = 0.0
    total_hbf_bytes = 0.0
    total_hbm_bytes = 0.0
    total_compute_busy_us = 0.0
    total_hbf_busy_us = 0.0
    total_hbm_busy_us = 0.0
    max_kv_fetch_us = 0.0
    sum_window_us = 0.0
    window_layers = 0

    for layer_idx in range(model.num_layers):
        is_dense = layer_idx < model.num_dense_layers
        l_moe_comp = dense_ffn_comp_us if is_dense else moe_comp_us
        l_moe_mem = dense_ffn_mem_us if is_dense else moe_mem_us
        l_moe_total = dense_ffn_total_us if is_dense else moe_total_us
        l_unique_exp = 0.0 if is_dense else unique_experts
        l_hbf_exp_bytes = 0.0 if is_dense else hbf_experts * expert_bytes

        # First `m` layers are pinned in HBM4 when HBM is present → 0 misses
        is_pinned = (layer_idx < lookahead) and (hw.hbm_stacks > 0)
        if is_pinned:
            kv_miss_blocks = 0
        else:
            kv_miss_blocks = max(0, int(math.ceil(total_selected_blocks_per_layer * (1.0 - kv_hit_rate))))

        if use_l3_path:
            l2_blocks = int(round(kv_miss_blocks * hbf_kv_hit_rate)) if hw.hbf_stacks > 0 else 0
            l3_blocks = max(0, kv_miss_blocks - l2_blocks)
            l2_fetch_us, l2_sense_us, l2_xfer_us, l2_ovh_us = (
                model_hbf_kv_fetch_us(
                    l2_blocks,
                    model.kv_block_bytes,
                    hw,
                    override_tR_4kb_us=override_tR_4kb_us,
                    bw_scale=_bw_scale,
                )
                if hw.hbf_stacks > 0
                else (0.0, 0.0, 0.0, 0.0)
            )
            l3_fetch_us, l3_sense_us, l3_xfer_us, l3_ovh_us = model_ssd_kv_fetch_us(
                l3_blocks, model.kv_block_bytes, hw
            )
            kv_fetch_us = max(l2_fetch_us, l3_fetch_us)
            if l3_fetch_us >= l2_fetch_us:
                kv_sense_us, kv_xfer_us, kv_ovh_us = l3_sense_us, l3_xfer_us, l3_ovh_us
            else:
                kv_sense_us, kv_xfer_us, kv_ovh_us = l2_sense_us, l2_xfer_us, l2_ovh_us
            hbf_kv_xfer_for_cont = l2_xfer_us
            hbf_kv_miss_bytes = l2_blocks * model.kv_block_bytes
        else:
            kv_fetch_us, kv_sense_us, kv_xfer_us, kv_ovh_us = model_hbf_kv_fetch_us(
                kv_miss_blocks,
                model.kv_block_bytes,
                hw,
                override_tR_4kb_us=override_tR_4kb_us,
                bw_scale=_bw_scale,
            )
            hbf_kv_xfer_for_cont = kv_xfer_us
            hbf_kv_miss_bytes = kv_miss_blocks * model.kv_block_bytes

        # Lookahead window: layer n >= m computes selection at layer n-m pre-MoE
        has_la = (lookahead > 0) and (layer_idx >= lookahead)
        if has_la:
            # Exact MiniMax-M4 formula: m MoE blocks + (m - 1) Attention blocks
            window_us = lookahead * moe_total_us + (lookahead - 1) * attn_total_us
            window_layers += 1
            sum_window_us += window_us
        else:
            window_us = 0.0

        # When lookahead exists, indexer overlaps with prior layer; otherwise it sits on critical path
        exposed_idx_us = 0.0 if has_la else indexer_us
        # Exposed latency stall if KV fetch exceeds the lookahead window
        kv_latency_stall_us = max(0.0, kv_fetch_us - window_us)
        # VC0 KV transfer contention: if MoE is memory-bound on the shared HBF link,
        # KV transfer bytes preempt MoE streaming bandwidth proportionally to deficit.
        if has_la and not is_dense and l_moe_mem > l_moe_comp and hbf_experts > 0.0:
            kv_bw_contention_us = max(0.0, hbf_kv_xfer_for_cont - (l_moe_total - l_moe_mem))
        else:
            kv_bw_contention_us = 0.0
        kv_stall_us = max(kv_latency_stall_us, kv_bw_contention_us)

        # Pure-HBF has no HBM write buffer, so KV append flushes periodically stall slightly
        kv_write_stall_us = (
            (hw.hbf_tR_4kb_us * 2.0 / max(1, model.kv_block_tokens)) if hw.hbm_stacks == 0 else 0.0
        )

        layer_total_us = attn_total_us + exposed_idx_us + l_moe_total + kv_stall_us + kv_write_stall_us

        total_attn_us += attn_total_us
        total_idx_us += exposed_idx_us
        total_moe_us += l_moe_total
        total_kv_stall_us += kv_stall_us + kv_write_stall_us
        max_kv_fetch_us = max(max_kv_fetch_us, kv_fetch_us)

        total_hbf_bytes += l_hbf_exp_bytes + hbf_kv_miss_bytes
        if footprint.non_routed_dual_striped:
            hbf_share = hbf_bw_gbs / max(1e-6, hbm_bw_gbs + hbf_bw_gbs)
            total_hbf_bytes += attn_weight_bytes * hbf_share
            total_hbm_bytes += (
                attn_weight_bytes * (1.0 - hbf_share)
                + idx_cache_bytes_per_layer * idx_scale
                + hit_kv_bytes
                + (dense_ffn_bytes if is_dense else shared_bytes + hot_experts * expert_bytes)
            )
        elif hw.hbm_stacks > 0:
            total_hbm_bytes += (
                attn_weight_bytes
                + idx_cache_bytes_per_layer * idx_scale
                + hit_kv_bytes
                + (dense_ffn_bytes if is_dense else shared_bytes + hot_experts * expert_bytes)
            )
        else:
            total_hbf_bytes += attn_weight_bytes + idx_cache_bytes_per_layer * idx_scale + (
                dense_ffn_bytes if is_dense else shared_bytes
            )

        total_compute_busy_us += attn_compute_us + idx_comp_us + l_moe_comp
        total_hbf_busy_us += max(cold_expert_mem_us if not is_dense else 0.0, kv_fetch_us)
        total_hbm_busy_us += (
            (attn_mem_us + idx_mem_us + (dense_ffn_mem_us if is_dense else shared_mem_us + hot_expert_mem_us))
            if hw.hbm_stacks > 0
            else 0.0
        )

        if layer_idx in (0, 1, 2, model.num_layers // 2, model.num_layers - 1):
            layer_records.append(
                LayerTimingBreakdown(
                    layer_idx=layer_idx,
                    has_lookahead=has_la,
                    attn_compute_us=attn_compute_us,
                    attn_mem_us=attn_mem_us,
                    attn_total_us=attn_total_us,
                    indexer_us=indexer_us,
                    moe_compute_us=l_moe_comp,
                    moe_mem_us=l_moe_mem,
                    moe_total_us=l_moe_total,
                    expected_unique_experts=l_unique_exp,
                    hbf_expert_bytes_mb=l_hbf_exp_bytes / 1e6,
                    kv_miss_blocks=kv_miss_blocks,
                    kv_fetch_total_us=kv_fetch_us,
                    kv_nand_sense_us=kv_sense_us,
                    kv_xfer_us=kv_xfer_us,
                    kv_overhead_us=kv_ovh_us,
                    lookahead_window_us=window_us,
                    kv_stall_us=kv_stall_us + kv_write_stall_us,
                    layer_total_us=layer_total_us,
                )
            )

    # DSpark / MTP speculative draft overhead
    if use_draft and model.draft_model_params_b > 0:
        draft_bytes = stats.draft_weight_gb * 1e9 * (eff_draft_tokens - 1.0)
        draft_flops = 2.0 * model.draft_model_params_b * 1e9 * batch_size * (eff_draft_tokens - 1.0)
        draft_comp_us = draft_flops / (fp8_tflops * 1e6)
        draft_sense_us = 0.0 if hw.hbm_stacks > 0 else 5.0 * hw.hbf_tR_weight_us * (eff_draft_tokens - 1.0)
        draft_mem_us = draft_bytes / ((hbm_bw_gbs if hw.hbm_stacks > 0 else hbf_bw_gbs) * 1e3) + draft_sense_us
        draft_overhead_us = max(draft_comp_us, draft_mem_us) + 0.1 * min(draft_comp_us, draft_mem_us)
    else:
        draft_overhead_us = 0.0

    # Add LM head step
    lm_head_bytes = model.vocab_size * model.hidden_size * model.non_routed_weight_bytes_per_param
    if footprint.non_routed_dual_striped:
        lm_head_us = _striped_non_routed_read_us(lm_head_bytes)
    else:
        lm_head_sense_us = 0.0 if hw.hbm_stacks > 0 else hw.hbf_tR_weight_us
        lm_head_us = lm_head_bytes / ((hbm_bw_gbs if hw.hbm_stacks > 0 else hbf_bw_gbs) * 1e3) + lm_head_sense_us

    total_step_us = total_attn_us + total_idx_us + total_moe_us + total_kv_stall_us + draft_overhead_us + lm_head_us
    total_step_ms = total_step_us / 1e3
    avg_tpot_ms = total_step_ms / eff_draft_tokens
    per_user_tps = 1000.0 / max(1e-6, avg_tpot_ms)
    total_package_tps = batch_size * per_user_tps

    compute_util = min(1.0, total_compute_busy_us / max(1e-6, total_step_us))
    hbf_bw_util = (
        min(1.0, (total_hbf_bytes / (max(1e-6, total_step_us) * 1e3)) / hbf_bw_gbs)
        if hw.hbf_stacks > 0
        else 0.0
    )
    hbm_bw_util = (
        min(1.0, (total_hbm_bytes / (max(1e-6, total_step_us) * 1e3)) / hbm_bw_gbs)
        if hw.hbm_stacks > 0
        else 0.0
    )
    ssd_active_util = (
        0.7 if footprint.ssd_weight_used_gb > 0 else (0.25 if footprint.ssd_kv_used_gb > 0 else 0.15)
        if hw.has_l3_ssd
        else 0.0
    )

    sustained_hbf_read_gbs = (
        (total_hbf_bytes / (max(1e-6, total_step_us) * 1e3))
        if hw.hbf_stacks > 0
        else 0.0
    )
    endurance = model_nand_endurance(
        model,
        hw,
        sustained_total_tps=total_package_tps,
        sustained_hbf_read_gbs=sustained_hbf_read_gbs,
        weight_footprint_gb=footprint.hbf_weight_used_gb,
    )
    ppa = estimate_ppa(
        hw,
        active_compute_util=compute_util,
        active_hbf_bw_util=hbf_bw_util,
        active_hbm_bw_util=hbm_bw_util,
        total_package_tps=total_package_tps,
        active_ssd_util=ssd_active_util,
        refresh_write_gbs=endurance.refresh_write_gbs,
        bw_scale=_bw_scale,
    )
    if (
        hw.hbf_read_energy_pj_per_bit > 0.0
        and ppa.hbf_watts_per_stack > hw.hbf_thermal_limit_w_per_stack + 0.25
        and _thermal_pass < 3
        and hw.hbf_stacks > 0
    ):
        next_scale = max(0.15, _bw_scale * ppa.hbf_thermal_throttle_ratio)
        return simulate_decode(
            model,
            hw,
            batch_size=batch_size,
            context_len=context_len,
            use_draft=use_draft,
            override_tR_4kb_us=override_tR_4kb_us,
            override_hbm_kv_hit_rate=override_hbm_kv_hit_rate,
            override_lookahead_layers=override_lookahead_layers,
            override_hbf_kv_hit_rate=override_hbf_kv_hit_rate,
            _thermal_pass=_thermal_pass + 1,
            _bw_scale=next_scale,
        )
    if _bw_scale < 1.0:
        ppa = replace(
            ppa,
            hbf_thermal_throttled=True,
            hbf_thermal_throttle_ratio=_bw_scale,
        )
    prefill_32k = simulate_prefill(model, hw, prompt_len=32768)

    return SimulationResult(
        model_name=model.short_name,
        hw_name=hw.short_name,
        batch_size=batch_size,
        context_len=context_len,
        use_draft=use_draft,
        effective_draft_tokens=eff_draft_tokens,
        footprint=footprint,
        avg_tpot_ms=avg_tpot_ms,
        per_user_tps=per_user_tps,
        total_package_tps=total_package_tps,
        total_step_ms=total_step_ms,
        draft_overhead_ms=draft_overhead_us / 1e3,
        total_attn_ms=total_attn_us / 1e3,
        total_indexer_ms=total_idx_us / 1e3,
        total_moe_ms=total_moe_us / 1e3,
        total_kv_stall_ms=total_kv_stall_us / 1e3,
        max_single_layer_kv_fetch_us=max_kv_fetch_us,
        avg_lookahead_window_us=(sum_window_us / window_layers) if window_layers > 0 else 0.0,
        avg_unique_experts=unique_experts,
        compute_utilization=compute_util,
        hbf_bw_utilization=hbf_bw_util,
        hbm_bw_utilization=hbm_bw_util,
        endurance=endurance,
        ppa=ppa,
        prefill_32k=prefill_32k,
        sample_layers=layer_records,
    )
