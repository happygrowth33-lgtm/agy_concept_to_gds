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
    "RooflineCeiling",
    "KernelRooflinePoint",
    "RooflineAnalysis",
    "compute_model_stats",
    "compute_memory_footprint",
    "model_hbf_kv_fetch_us",
    "model_hbf_expert_stream_us",
    "model_nand_endurance",
    "estimate_ppa",
    "compute_hardware_ceilings",
    "analyze_roofline",
    "build_roofline_suite",
    "render_roofline_svg",
    "render_roofline_md",
    "simulate_decode",
    "simulate_prefill",
]
