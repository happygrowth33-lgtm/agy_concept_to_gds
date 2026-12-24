"""OpenHBF-NPU cycle-approximate architecture, memory, endurance, and PPA simulator."""

from .schema import (
    EnduranceReport,
    HardwareConfig,
    LayerTimingBreakdown,
    MemoryFootprint,
    ModelConfig,
    ModelStats,
    PPAReport,
    PrefillResult,
    SimulationResult,
    compute_model_stats,
)
from .memory_model import (
    compute_memory_footprint,
    model_hbf_expert_stream_us,
    model_hbf_kv_fetch_us,
    model_nand_endurance,
    model_ssd_expert_stream_us,
    model_ssd_kv_fetch_us,
)
from .dse import (
    DSERecord,
    render_dse_md,
    render_dse_svg,
    run_dse_sweep,
)
from .dse_v3_physics import (
    render_v3_md,
    render_v3_svg,
    run_v3_physics_dse,
)
from .ppa_model import estimate_ppa
from .roofline import (
    KernelRooflinePoint,
    RooflineAnalysis,
    RooflineCeiling,
    analyze_roofline,
    build_roofline_suite,
    compute_hardware_ceilings,
    render_roofline_md,
    render_roofline_svg,
)
from .workload_sim import simulate_decode, simulate_prefill

__all__ = [
    "ModelConfig",
    "ModelStats",
    "HardwareConfig",
    "MemoryFootprint",
    "LayerTimingBreakdown",
    "EnduranceReport",
    "PPAReport",
    "PrefillResult",
    "SimulationResult",
    "DSERecord",
    "RooflineCeiling",
    "KernelRooflinePoint",
    "RooflineAnalysis",
    "compute_model_stats",
    "compute_memory_footprint",
    "model_hbf_kv_fetch_us",
    "model_hbf_expert_stream_us",
    "model_ssd_kv_fetch_us",
    "model_ssd_expert_stream_us",
    "model_nand_endurance",
    "estimate_ppa",
    "run_dse_sweep",
    "render_dse_md",
    "render_dse_svg",
    "run_v3_physics_dse",
    "render_v3_md",
    "render_v3_svg",
    "compute_hardware_ceilings",
    "analyze_roofline",
    "build_roofline_suite",
    "render_roofline_svg",
    "render_roofline_md",
    "simulate_decode",
    "simulate_prefill",
]
