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
    active_ssd_util: float = 0.0,
    refresh_write_gbs: float = 0.0,
    bw_scale: float = 1.0,
) -> PPAReport:
    """Estimate die area (2nm NPU + 7nm HBF base die), interposer size, power, and BOM."""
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
    pcie_phy_mm2 = 4.0 if hw.has_l3_ssd else 0.0
    raw_subtotal = npu_compute_mm2 + npu_sram_mm2 + npu_ucie_phy_mm2 + npu_hbm_phy_mm2 + pcie_phy_mm2
    npu_noc_overhead_mm2 = raw_subtotal * 0.15  # 2D Mesh NoC + PLL + routing/guard-ring margin
    npu_total_mm2 = raw_subtotal + npu_noc_overhead_mm2
    npu_fits_reticle = npu_total_mm2 <= hw.npu_die_limit_mm2

    # 7nm ASAP7 HBF Base Logic Die area per stack
    has_hbf = (not hw.is_nvme_offload) and hw.hbf_stacks > 0
    if not has_hbf:
        hbf_base_die_mm2_each = 0.0
        hbf_base_die_fits = True
    else:
        modules_per_stack = hw.ucie_modules_x64 / max(1, hw.hbf_stacks)
        base_ucie_mm2 = modules_per_stack * _UCIE_X64_MM2.get(hw.hbf_base_die_node_nm, 1.20)
        base_sram_mm2 = hw.hbf_base_die_sram_mb / _SRAM_MB_PER_MM2.get(hw.hbf_base_die_node_nm, 2.75)
        base_ctrl_ecc_tsv_mm2 = 18.0  # 16-ch TSV PHY + BCH/LDPC-lite ECC + coalescer + FTL-lite
        hbf_base_die_mm2_each = (base_ucie_mm2 + base_sram_mm2 + base_ctrl_ecc_tsv_mm2) * 1.15
        hbf_base_die_fits = hbf_base_die_mm2_each <= hw.hbf_base_die_limit_mm2

    # 2.5D Silicon Interposer bounding box (NPU centered, HBF West/East, HBM4 North/South)
    npu_w = math.sqrt(npu_total_mm2 * (22.0 / 26.0))
    npu_h = npu_total_mm2 / max(1.0, npu_w)
    hbf_w = 11.0 if has_hbf else 0.0
    hbm_h = 11.0 if hw.hbm_stacks > 0 else 0.0
    keepout = 3.0
    hbm_per_side = math.ceil(hw.hbm_stacks / 2)
    hbf_per_side = math.ceil(hw.hbf_stacks / 2) if has_hbf else 0
    hbm_span_w = (hbm_per_side * 11.0 + max(0, hbm_per_side - 1) * 2.0) if hw.hbm_stacks > 0 else 0.0
    hbf_span_h = (hbf_per_side * 14.0 + max(0, hbf_per_side - 1) * 2.0) if has_hbf else 0.0
    interposer_w = max(npu_w, hbm_span_w) + (2.0 * (hbf_w + keepout) if has_hbf else 0.0) + 4.0
    interposer_h = max(npu_h + (2.0 * (hbm_h + keepout) if hw.hbm_stacks > 0 else 0.0), hbf_span_h) + 4.0
    interposer_area = interposer_w * interposer_h
    interposer_reticle_mult = interposer_area / 858.0

    # Shoreline feasibility allowing rectangular NPU die aspect ratio adjustment [15, 28] mm
    ucie_edge_mm = (hw.ucie_modules_x64 / 2.0) * 1.1 if has_hbf else 0.0
    hbm_edge_mm = hbm_per_side * 7.5
    max_npu_h = max(npu_h, min(28.0, npu_total_mm2 / max(15.0, hbm_edge_mm if hbm_edge_mm > 0 else 15.0)))
    shoreline_fits = npu_fits_reticle and (hbm_per_side <= 4) and (ucie_edge_mm <= max_npu_h + 1.0)

    # Power model (Static + Dynamic scaled by active utilizations)
    comp_u = min(1.0, max(0.05, active_compute_util))
    hbf_u = min(1.0, max(0.05, active_hbf_bw_util)) if hw.hbf_stacks > 0 else 0.0
    hbm_u = min(1.0, max(0.05, active_hbm_bw_util)) if hw.hbm_stacks > 0 else 0.0

    pcie_power_w = 6.0 if hw.has_l3_ssd else 0.0
    npu_power_w = hw.npu_static_power_w + hw.npu_dynamic_power_max_w * comp_u + pcie_power_w

    # UCIe / PCIe PHY dynamic energy = (bits/sec) * (J/bit) = GB/s * 8e9 * pJ * 1e-12 = GB/s * pJ * 8e-3
    hbf_actual_gbs = hw.effective_hbf_sustained_bw_gbs * bw_scale * hbf_u
    ucie_power_w = hbf_actual_gbs * hw.ucie_energy_pj_per_bit * 8e-3

    # HBM4 stack + PHY power
    hbm_actual_gbs = hw.hbm_eff_bw_gbs * hbm_u
    hbm_phy_w = hbm_actual_gbs * hw.hbm_energy_pj_per_bit * 8e-3
    hbm_power_w = hw.hbm_stacks * (hw.hbm_static_power_w_per_stack + hw.hbm_dynamic_power_w_per_stack * hbm_u) + hbm_phy_w

    # HBF Base Logic Die + 16-Hi SK hynix NAND Stacks
    hbf_base_die_power_w = (
        0.0
        if not has_hbf
        else hw.hbf_stacks * (hw.hbf_base_die_static_w + hw.hbf_base_die_dynamic_w * hbf_u * bw_scale)
    )
    hbf_refresh_power_w = 0.0
    hbf_thermal_throttled = False
    hbf_thermal_throttle_ratio = 1.0
    if has_hbf and hw.hbf_read_energy_pj_per_bit > 0.0:
        hbf_read_dyn_w = hbf_actual_gbs * hw.hbf_read_energy_pj_per_bit * 8e-3
        hbf_refresh_power_w = refresh_write_gbs * hw.hbf_refresh_write_energy_pj_per_bit * 8e-3
        hbf_nand_power_w = hw.hbf_stacks * hw.hbf_static_power_w_per_stack + hbf_read_dyn_w + hbf_refresh_power_w
        hbf_watts_per_stack = (hbf_nand_power_w + hbf_base_die_power_w) / max(1, hw.hbf_stacks)
        if hbf_watts_per_stack > hw.hbf_thermal_limit_w_per_stack:
            hbf_thermal_throttled = True
            static_per_stack = hw.hbf_static_power_w_per_stack + hw.hbf_base_die_static_w
            dyn_per_stack = max(1e-6, hbf_watts_per_stack - static_per_stack)
            headroom_per_stack = max(0.0, hw.hbf_thermal_limit_w_per_stack - static_per_stack)
            hbf_thermal_throttle_ratio = max(0.15, min(1.0, headroom_per_stack / dyn_per_stack))
    else:
        hbf_nand_power_w = hw.hbf_stacks * (
            hw.hbf_static_power_w_per_stack + hw.hbf_dynamic_power_w_per_stack * hbf_u
        )
        hbf_watts_per_stack = (
            (hbf_nand_power_w + hbf_base_die_power_w) / max(1, hw.hbf_stacks) if has_hbf else 0.0
        )

    ssd_power_w = (
        hw.ssd_drives * (hw.ssd_static_power_w_per_drive + hw.ssd_dynamic_power_w_per_drive * active_ssd_util)
        if hw.has_l3_ssd
        else 0.0
    )

    total_power_w = npu_power_w + ucie_power_w + hbm_power_w + hbf_base_die_power_w + hbf_nand_power_w
    total_system_power_w = total_power_w + ssd_power_w
    tps_per_watt = total_package_tps / total_power_w if total_power_w > 0 else 0.0

    # Transparent 2026 analytical BOM model (USD)
    npu_bom = 1200.0 * ((npu_total_mm2 / 400.0) ** 1.15)
    hbm_bom = hw.hbm_stacks * 1100.0
    hbf_unit = (
        550.0
        if hw.hbf_bw_gbs_per_stack <= 900.0
        else (650.0 if hw.hbf_bw_gbs_per_stack <= 1800.0 else 850.0)
    )
    hbf_bom = hw.hbf_stacks * hbf_unit if has_hbf else 0.0
    interposer_bom = 250.0 + 0.12 * interposer_area * ((interposer_area / 2500.0) ** 0.7)
    ssd_unit = (
        700.0
        if hw.ssd_tier_type == "PCIe_Gen5"
        else (1400.0 if hw.ssd_tier_type == "PCIe_Gen6" else 0.0)
    )
    ssd_bom = hw.hbf_stacks * 700.0 if hw.is_nvme_offload else hw.ssd_drives * ssd_unit
    estimated_bom_usd = round(npu_bom + hbm_bom + hbf_bom + interposer_bom + ssd_bom, 1)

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
        ssd_power_w=ssd_power_w,
        total_system_power_w=total_system_power_w,
        interposer_reticle_mult=interposer_reticle_mult,
        shoreline_fits=shoreline_fits,
        estimated_bom_usd=estimated_bom_usd,
        hbf_refresh_power_w=hbf_refresh_power_w,
        hbf_watts_per_stack=hbf_watts_per_stack,
        hbf_thermal_throttled=hbf_thermal_throttled,
        hbf_thermal_throttle_ratio=hbf_thermal_throttle_ratio,
    )
