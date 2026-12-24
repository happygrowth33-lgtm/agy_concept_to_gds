"""Area, interposer footprint, and power (PPA) estimation model."""

from __future__ import annotations

import math

from .schema import HardwareConfig, PPAReport


# Reference physical density baselines calibrated to ASAP7 (7nm) & GT2N (2nm GAA/BSPDN)
_LOGIC_DENSITY_SCALE_VS_7NM = {
    2: 2.60,
    3: 2.00,
    5: 1.40,
    7: 1.00,
}

_SRAM_MB_PER_MM2 = {
    2: 4.75,   # ~38 Mb/mm² (2nm GAA)
    3: 3.80,   # ~30.4 Mb/mm²
    5: 3.25,   # ~26 Mb/mm²
    7: 2.75,   # ~22 Mb/mm² (7nm FinFET)
}

_UCIE_X64_MM2 = {
    2: 0.55,
    3: 0.72,
    5: 0.95,
    7: 1.20,
}

_HBM4_PHY_MM2_PER_STACK = {
    2: 8.50,
    3: 10.50,
    5: 13.00,
    7: 16.00,
}


def estimate_ppa(
    hw: HardwareConfig,
    active_compute_util: float,
    active_hbf_bw_util: float,
    active_hbm_bw_util: float,
    total_package_tps: float = 0.0,
) -> PPAReport:
    """Estimate die area (2nm NPU + 7nm HBF base die), interposer size, and power."""
    compute_scale = _LOGIC_DENSITY_SCALE_VS_7NM.get(hw.npu_node_nm, 1.0)
    sram_density = _SRAM_MB_PER_MM2.get(hw.npu_node_nm, 2.75)
    ucie_mm2_each = _UCIE_X64_MM2.get(hw.npu_node_nm, 1.20)
    hbm_phy_each = _HBM4_PHY_MM2_PER_STACK.get(hw.npu_node_nm, 16.0)

    # Compute tiles area: 2.0 PF FP8 @ 1.8 GHz ≈ 260 mm² in 2nm GAA/BSPDN
    # Scales linearly with FP8 TFLOPS and inversely with clock & node density.
    base_tile_mm2_7nm = (hw.npu_peak_tflops_fp8 / 2000.0) * (1.8 / max(0.5, hw.npu_clock_ghz)) * 676.0
    npu_compute_mm2 = base_tile_mm2_7nm / compute_scale

    npu_sram_mm2 = hw.npu_sram_mb / sram_density
    npu_ucie_phy_mm2 = hw.ucie_modules_x64 * ucie_mm2_each
    npu_hbm_phy_mm2 = hw.hbm_stacks * hbm_phy_each
    raw_subtotal = npu_compute_mm2 + npu_sram_mm2 + npu_ucie_phy_mm2 + npu_hbm_phy_mm2
    npu_noc_overhead_mm2 = raw_subtotal * 0.15  # 2D Mesh NoC + PLL + routing/guard-ring margin
    npu_total_mm2 = raw_subtotal + npu_noc_overhead_mm2
    npu_fits_reticle = npu_total_mm2 <= hw.npu_die_limit_mm2

    # 7nm ASAP7 HBF Base Logic Die area per stack
    if hw.is_nvme_offload:
        hbf_base_die_mm2_each = 0.0
        hbf_base_die_fits = True
    else:
        modules_per_stack = hw.ucie_modules_x64 / max(1, hw.hbf_stacks)
        base_ucie_mm2 = modules_per_stack * _UCIE_X64_MM2.get(hw.hbf_base_die_node_nm, 1.20)
        base_sram_mm2 = hw.hbf_base_die_sram_mb / _SRAM_MB_PER_MM2.get(hw.hbf_base_die_node_nm, 2.75)
        base_ctrl_ecc_tsv_mm2 = 18.0  # 16-ch TSV PHY + BCH/LDPC-lite ECC + coalescer + FTL-lite
        hbf_base_die_mm2_each = (base_ucie_mm2 + base_sram_mm2 + base_ctrl_ecc_tsv_mm2) * 1.15
        hbf_base_die_fits = hbf_base_die_mm2_each <= hw.hbf_base_die_limit_mm2

    # 2.5D Silicon Interposer bounding box (NPU centered, 2x HBF West/East, 1x HBM4 North/South)
    npu_w = math.sqrt(npu_total_mm2 * (22.0 / 26.0))
    npu_h = npu_total_mm2 / max(1.0, npu_w)
    hbf_w = 11.0 if not hw.is_nvme_offload else 0.0
    hbm_h = 11.0 if hw.hbm_stacks > 0 else 0.0
    keepout = 3.0
    interposer_w = npu_w + (2.0 * (hbf_w + keepout) if not hw.is_nvme_offload else 0.0) + 4.0
    interposer_h = npu_h + (2.0 * (hbm_h + keepout) if hw.hbm_stacks > 0 else 0.0) + 4.0
    interposer_area = interposer_w * interposer_h

    # Power model (Static + Dynamic scaled by active utilizations)
    comp_u = min(1.0, max(0.05, active_compute_util))
    hbf_u = min(1.0, max(0.05, active_hbf_bw_util))
    hbm_u = min(1.0, max(0.05, active_hbm_bw_util)) if hw.hbm_stacks > 0 else 0.0

    npu_power_w = hw.npu_static_power_w + hw.npu_dynamic_power_max_w * comp_u

    # UCIe / PCIe PHY dynamic energy = (bits/sec) * (J/bit) = GB/s * 8e9 * pJ * 1e-12 = GB/s * pJ * 8e-3
    hbf_actual_gbs = hw.effective_hbf_sustained_bw_gbs * hbf_u
    ucie_power_w = hbf_actual_gbs * hw.ucie_energy_pj_per_bit * 8e-3

    # HBM4 stack + PHY power
    hbm_actual_gbs = hw.hbm_eff_bw_gbs * hbm_u
    hbm_phy_w = hbm_actual_gbs * hw.hbm_energy_pj_per_bit * 8e-3
    hbm_power_w = hw.hbm_stacks * (hw.hbm_static_power_w_per_stack + hw.hbm_dynamic_power_w_per_stack * hbm_u) + hbm_phy_w

    # HBF Base Logic Die + 16-Hi SK hynix NAND Stacks
    hbf_base_die_power_w = (
        0.0
        if hw.is_nvme_offload
        else hw.hbf_stacks * (hw.hbf_base_die_static_w + hw.hbf_base_die_dynamic_w * hbf_u)
    )
    hbf_nand_power_w = hw.hbf_stacks * (
        hw.hbf_static_power_w_per_stack + hw.hbf_dynamic_power_w_per_stack * hbf_u
    )

    total_power_w = npu_power_w + ucie_power_w + hbm_power_w + hbf_base_die_power_w + hbf_nand_power_w
    tps_per_watt = total_package_tps / total_power_w if total_power_w > 0 else 0.0

    return PPAReport(
        npu_compute_mm2=npu_compute_mm2,
        npu_sram_mm2=npu_sram_mm2,
        npu_ucie_phy_mm2=npu_ucie_phy_mm2,
        npu_hbm_phy_mm2=npu_hbm_phy_mm2,
        npu_noc_overhead_mm2=npu_noc_overhead_mm2,
        npu_total_mm2=npu_total_mm2,
        npu_fits_reticle=npu_fits_reticle,
        hbf_base_die_mm2_each=hbf_base_die_mm2_each,
        hbf_base_die_fits_footprint=hbf_base_die_fits,
        interposer_width_mm=interposer_w,
        interposer_height_mm=interposer_h,
        interposer_area_mm2=interposer_area,
        npu_power_w=npu_power_w,
        ucie_power_w=ucie_power_w,
        hbm_power_w=hbm_power_w,
        hbf_base_die_power_w=hbf_base_die_power_w,
        hbf_nand_power_w=hbf_nand_power_w,
        total_package_power_w=total_power_w,
        tokens_per_sec_per_watt=tps_per_watt,
    )
