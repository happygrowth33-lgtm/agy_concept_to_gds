"""Data schemas and config loaders for the OpenHBF-NPU architecture simulator."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict


@dataclass(frozen=True)
class ModelConfig:
    name: str
    short_name: str
    num_layers: int
    num_dense_layers: int
    num_moe_layers: int
    hidden_size: int
    dense_ffn_dim: int
    vocab_size: int
    attention_type: str
    num_q_heads: int
    num_kv_heads: int
    head_dim: int
    qk_head_dim: int
    value_dim: int
    rope_dim: int
    q_lora_rank: int
    kv_lora_rank: int
    kv_block_tokens: int
    sparse_topk_blocks: int
    kv_bytes_per_elem: float
    indexer_heads: int
    indexer_dim: int
    indexer_compress_ratio: int
    indexer_reuse_layers: int
    indexer_bytes_per_elem: float
    lookahead_layers: int
    num_routed_experts: int
    top_k_experts: int
    num_shared_experts: int
    expert_ffn_dim: int
    shared_ffn_dim: int
    routed_weight_bytes_per_param: float
    non_routed_weight_bytes_per_param: float
    vision_encoder_params_b: float
    draft_model_params_b: float
    draft_avg_accepted_tokens: float
    max_context_len: int
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_json(cls, path: str | Path) -> "ModelConfig":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(**data)

    @property
    def kv_block_bytes(self) -> int:
        """Bytes of one KV cache block (per layer, across kv heads)."""
        raw = self.kv_block_tokens * self.num_kv_heads * self.head_dim * self.kv_bytes_per_elem
        return int(round(raw))

    @property
    def kv_bytes_per_token_per_layer(self) -> float:
        return self.num_kv_heads * self.head_dim * self.kv_bytes_per_elem

    @property
    def kv_bytes_per_token_all_layers(self) -> float:
        return self.num_layers * self.kv_bytes_per_token_per_layer


@dataclass(frozen=True)
class ModelStats:
    total_params_b: float
    active_params_b: float
    non_routed_params_b: float
    routed_params_b: float
    attn_params_per_layer_m: float
    routed_expert_params_m: float
    shared_expert_params_per_layer_m: float
    non_routed_weight_gb: float
    routed_weight_gb: float
    single_expert_mb: float
    draft_weight_gb: float
    kv_block_bytes: int
    kv_1m_gb: float
    kv_1m_gib: float
    indexer_1m_gb: float


@dataclass(frozen=True)
class HardwareConfig:
    name: str
    short_name: str
    npu_node_nm: int
    npu_tiles: int
    npu_clock_ghz: float
    npu_peak_tflops_fp8: float
    npu_peak_tflops_fp4: float
    npu_compute_efficiency: float
    npu_sram_mb: float
    npu_die_limit_mm2: float
    npu_static_power_w: float
    npu_dynamic_power_max_w: float
    hbm_stacks: int
    hbm_capacity_gb_per_stack: float
    hbm_bw_gbs_per_stack: float
    hbm_efficiency: float
    hbm_latency_us: float
    hbm_energy_pj_per_bit: float
    hbm_static_power_w_per_stack: float
    hbm_dynamic_power_w_per_stack: float
    hbf_stacks: int
    hbf_tier_type: str
    hbf_capacity_gb_per_stack: float
    hbf_bw_gbs_per_stack: float
    hbf_dies_per_stack: int
    hbf_planes_per_die: int
    hbf_tR_4kb_us: float
    hbf_tR_weight_us: float
    hbf_kv_zone_fraction: float
    hbf_kv_pe_cycles: int
    hbf_weight_pe_cycles: int
    hbf_waf: float
    hbf_static_power_w_per_stack: float
    hbf_dynamic_power_w_per_stack: float
    hbf_base_die_node_nm: int
    hbf_base_die_sram_mb: float
    hbf_base_die_static_w: float
    hbf_base_die_dynamic_w: float
    hbf_base_die_limit_mm2: float
    ucie_modules_x64: int
    ucie_lane_rate_gts: float
    ucie_protocol_efficiency: float
    ucie_rtt_us: float
    ecc_decode_us: float
    base_die_sched_us: float
    ucie_energy_pj_per_bit: float
    is_nvme_offload: bool = False
    ssd_drives: int = 0
    ssd_tier_type: str = "None"
    ssd_capacity_gb_per_drive: float = 0.0
    ssd_bw_gbs_per_drive: float = 0.0
    ssd_planes_per_drive: int = 16
    ssd_tR_4kb_us: float = 85.0
    ssd_rtt_us: float = 12.0
    ssd_protocol_efficiency: float = 0.82
    ssd_static_power_w_per_drive: float = 5.0
    ssd_dynamic_power_w_per_drive: float = 15.0
    dual_stripe_non_routed: bool = False
    hbf_cell_mode: str = "dual_zone_tlc_pslc"
    hbf_read_energy_pj_per_bit: float = 0.0
    hbf_refresh_write_energy_pj_per_bit: float = 40.0
    hbf_read_disturb_interval: int = 0
    hbf_pages_per_block: int = 256
    hbf_refresh_policy: str = "selective_hbfresh"
    hbf_wear_level_full_stack: bool = True
    hbf_thermal_limit_w_per_stack: float = 80.0
    moe_zipf_alpha: float = 0.0
    hbm_reserve_for_hot_experts_gb: float = 0.0

    @classmethod
    def from_json(cls, path: str | Path) -> "HardwareConfig":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(**data)

    @property
    def has_l3_ssd(self) -> bool:
        return self.ssd_drives > 0 and self.ssd_capacity_gb_per_drive > 0.0

    @property
    def ssd_total_gb(self) -> float:
        return self.ssd_drives * self.ssd_capacity_gb_per_drive

    @property
    def ssd_eff_bw_gbs(self) -> float:
        return self.ssd_drives * self.ssd_bw_gbs_per_drive * self.ssd_protocol_efficiency

    @property
    def ssd_total_planes(self) -> int:
        return max(1, self.ssd_drives * self.ssd_planes_per_drive)

    @property
    def hbm_total_gb(self) -> float:
        return self.hbm_stacks * self.hbm_capacity_gb_per_stack

    @property
    def hbm_total_bw_gbs(self) -> float:
        return self.hbm_stacks * self.hbm_bw_gbs_per_stack

    @property
    def hbm_eff_bw_gbs(self) -> float:
        return self.hbm_total_bw_gbs * self.hbm_efficiency

    @property
    def hbf_total_gb(self) -> float:
        return self.hbf_stacks * self.hbf_capacity_gb_per_stack

    @property
    def hbf_total_bw_gbs(self) -> float:
        return self.hbf_stacks * self.hbf_bw_gbs_per_stack

    @property
    def hbf_kv_zone_gb(self) -> float:
        return self.hbf_total_gb * self.hbf_kv_zone_fraction

    @property
    def hbf_weight_zone_gb(self) -> float:
        return self.hbf_total_gb * (1.0 - self.hbf_kv_zone_fraction)

    @property
    def total_planes(self) -> int:
        return max(1, self.hbf_stacks * self.hbf_dies_per_stack * self.hbf_planes_per_die)

    @property
    def ucie_raw_bw_gbs(self) -> float:
        """Raw unidirectional link BW across all x64 modules (GB/s = 1e9 B/s)."""
        return self.ucie_modules_x64 * 64.0 * self.ucie_lane_rate_gts / 8.0

    @property
    def ucie_eff_bw_gbs(self) -> float:
        if self.is_nvme_offload:
            return self.hbf_total_bw_gbs * self.ucie_protocol_efficiency
        return self.ucie_raw_bw_gbs * self.ucie_protocol_efficiency

    @property
    def effective_hbf_sustained_bw_gbs(self) -> float:
        """Sustained weight/KV streaming BW bounded by both NAND and interconnect."""
        if self.hbf_stacks <= 0:
            return 0.0
        if self.is_nvme_offload:
            return self.hbf_total_bw_gbs * self.ucie_protocol_efficiency
        return min(self.hbf_total_bw_gbs, self.ucie_eff_bw_gbs)


@dataclass(frozen=True)
class MemoryFootprint:
    non_routed_weight_gb: float
    routed_weight_gb: float
    draft_weight_gb: float
    total_kv_cache_gb: float
    total_indexer_cache_gb: float
    pinned_kv_gb: float
    hbm_used_fixed_gb: float
    hbm_kv_pool_gb: float
    hbm_hot_expert_cache_gb: float
    hbf_weight_used_gb: float
    hbf_kv_used_gb: float
    hbm_kv_hit_rate: float
    hot_expert_fraction: float
    fits_weights: bool
    fits_kv_zone: bool
    fits_hbm_fixed: bool
    notes: str = ""
    ssd_weight_used_gb: float = 0.0
    ssd_kv_used_gb: float = 0.0
    hbf_kv_hit_rate: float = 1.0
    fits_ssd_zone: bool = True
    non_routed_dual_striped: bool = False
    max_1m_resident_sessions: int = 0
    hot_expert_hit_rate: float = 0.0


@dataclass(frozen=True)
class LayerTimingBreakdown:
    layer_idx: int
    has_lookahead: bool
    attn_compute_us: float
    attn_mem_us: float
    attn_total_us: float
    indexer_us: float
    moe_compute_us: float
    moe_mem_us: float
    moe_total_us: float
    expected_unique_experts: float
    hbf_expert_bytes_mb: float
    kv_miss_blocks: int
    kv_fetch_total_us: float
    kv_nand_sense_us: float
    kv_xfer_us: float
    kv_overhead_us: float
    lookahead_window_us: float
    kv_stall_us: float
    layer_total_us: float


@dataclass(frozen=True)
class EnduranceReport:
    kv_zone_gb: float
    pe_cycles: int
    waf: float
    total_tbw_tb: float
    kv_bytes_written_per_tok: float
    sustained_total_tps: float
    daily_tb_written: float
    dwpd: float
    estimated_lifetime_years: float
    read_disturb_erases_per_day: float = 0.0
    read_disturb_lifetime_years: float = 999.0
    kv_write_lifetime_years: float = 999.0
    limiting_mechanism: str = "kv_write"
    refresh_write_gbs: float = 0.0


@dataclass(frozen=True)
class PPAReport:
    npu_compute_mm2: float
    npu_sram_mm2: float
    npu_ucie_phy_mm2: float
    npu_hbm_phy_mm2: float
    npu_noc_overhead_mm2: float
    npu_total_mm2: float
    npu_fits_reticle: bool
    hbf_base_die_mm2_each: float
    hbf_base_die_fits_footprint: bool
    interposer_width_mm: float
    interposer_height_mm: float
    interposer_area_mm2: float
    npu_power_w: float
    ucie_power_w: float
    hbm_power_w: float
    hbf_base_die_power_w: float
    hbf_nand_power_w: float
    total_package_power_w: float
    tokens_per_sec_per_watt: float
    ssd_power_w: float = 0.0
    total_system_power_w: float = 0.0
    interposer_reticle_mult: float = 0.0
    shoreline_fits: bool = True
    estimated_bom_usd: float = 0.0
    hbf_refresh_power_w: float = 0.0
    hbf_watts_per_stack: float = 0.0
    hbf_thermal_throttled: bool = False
    hbf_thermal_throttle_ratio: float = 1.0


@dataclass(frozen=True)
class PrefillResult:
    prompt_len: int
    compute_ms: float
    mem_ms: float
    ttft_ms: float
    prefill_tps: float


@dataclass(frozen=True)
class SimulationResult:
    model_name: str
    hw_name: str
    batch_size: int
    context_len: int
    use_draft: bool
    effective_draft_tokens: float
    footprint: MemoryFootprint
    avg_tpot_ms: float
    per_user_tps: float
    total_package_tps: float
    total_step_ms: float
    draft_overhead_ms: float
    total_attn_ms: float
    total_indexer_ms: float
    total_moe_ms: float
    total_kv_stall_ms: float
    max_single_layer_kv_fetch_us: float
    avg_lookahead_window_us: float
    avg_unique_experts: float
    compute_utilization: float
    hbf_bw_utilization: float
    hbm_bw_utilization: float
    endurance: EnduranceReport
    ppa: PPAReport
    prefill_32k: PrefillResult
    sample_layers: list[LayerTimingBreakdown] = field(default_factory=list)


def compute_model_stats(model: ModelConfig) -> ModelStats:
    """Compute analytical parameter counts and memory footprints for a model config."""
    d = model.hidden_size

    if model.attention_type == "MSA2":
        q_proj = d * model.num_q_heads * model.qk_head_dim
        kv_proj = d * model.num_kv_heads * model.head_dim
        o_proj = model.num_q_heads * model.value_dim * d
        idx_proj = d * (model.indexer_heads * model.indexer_dim + model.indexer_dim)
        attn_per_layer = q_proj + kv_proj + o_proj + idx_proj
        indexer_layers = model.num_layers
    elif model.attention_type == "MLA_DSA_IndexShare":
        q_a = d * model.q_lora_rank
        q_b = model.q_lora_rank * model.num_q_heads * model.qk_head_dim
        kv_a = d * (model.kv_lora_rank + model.rope_dim)
        qk_nope = model.qk_head_dim - model.rope_dim
        kv_b = model.kv_lora_rank * model.num_q_heads * (qk_nope + model.value_dim)
        o_proj = model.num_q_heads * model.value_dim * d
        # IndexShare shares indexer weights across `indexer_reuse_layers` layers
        indexer_layers = (
            model.num_layers + model.indexer_reuse_layers - 1
        ) // model.indexer_reuse_layers
        idx_per_full = d * (model.indexer_heads * model.indexer_dim + model.indexer_dim)
        attn_per_layer = q_a + q_b + kv_a + kv_b + o_proj + (
            idx_per_full * indexer_layers / model.num_layers
        )
    else:
        raise ValueError(f"Unsupported attention_type: {model.attention_type}")

    total_attn = attn_per_layer * model.num_layers
    dense_ffn_total = model.num_dense_layers * 3 * d * model.dense_ffn_dim

    single_expert_params = 3 * d * model.expert_ffn_dim
    routed_total = model.num_moe_layers * model.num_routed_experts * single_expert_params
    routed_active = model.num_moe_layers * model.top_k_experts * single_expert_params

    shared_per_layer = model.num_shared_experts * 3 * d * model.shared_ffn_dim
    shared_total = model.num_moe_layers * shared_per_layer

    embed_params = model.vocab_size * d
    lm_head_params = model.vocab_size * d  # Untied
    vit_params = model.vision_encoder_params_b * 1e9

    non_routed_total = total_attn + dense_ffn_total + shared_total + embed_params + lm_head_params + vit_params
    draft_params = model.draft_model_params_b * 1e9
    total_params = non_routed_total + routed_total + draft_params

    # Active params per decode token (embedding table is lookup, LM head is active matmul)
    active_params = total_attn + dense_ffn_total + shared_total + routed_active + lm_head_params

    non_routed_weight_gb = non_routed_total * model.non_routed_weight_bytes_per_param / 1e9
    routed_weight_gb = routed_total * model.routed_weight_bytes_per_param / 1e9
    draft_weight_gb = draft_params * model.non_routed_weight_bytes_per_param / 1e9
    single_expert_mb = single_expert_params * model.routed_weight_bytes_per_param / 1e6

    kv_1m_bytes = 1_048_576 * model.kv_bytes_per_token_all_layers
    kv_1m_gb = kv_1m_bytes / 1e9
    kv_1m_gib = kv_1m_bytes / (1024**3)

    indexer_tokens_1m = 1_048_576 / max(1, model.indexer_compress_ratio)
    indexer_1m_bytes = (
        indexer_layers * indexer_tokens_1m * model.indexer_dim * model.indexer_bytes_per_elem
    )

    return ModelStats(
        total_params_b=total_params / 1e9,
        active_params_b=active_params / 1e9,
        non_routed_params_b=non_routed_total / 1e9,
        routed_params_b=routed_total / 1e9,
        attn_params_per_layer_m=attn_per_layer / 1e6,
        routed_expert_params_m=single_expert_params / 1e6,
        shared_expert_params_per_layer_m=shared_per_layer / 1e6,
        non_routed_weight_gb=non_routed_weight_gb,
        routed_weight_gb=routed_weight_gb,
        single_expert_mb=single_expert_mb,
        draft_weight_gb=draft_weight_gb,
        kv_block_bytes=model.kv_block_bytes,
        kv_1m_gb=kv_1m_gb,
        kv_1m_gib=kv_1m_gib,
        indexer_1m_gb=indexer_1m_bytes / 1e9,
    )
