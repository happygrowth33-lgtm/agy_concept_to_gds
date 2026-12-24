"""Unit tests for the 3-tier memory DSE (HBM4 + HBF + NVMe SSD + Dual-Striping)."""

from __future__ import annotations

import json
import unittest
from dataclasses import replace
from pathlib import Path

from sim.arch_model import (
    HardwareConfig,
    ModelConfig,
    model_nand_endurance,
    render_dse_md,
    render_dse_svg,
    run_dse_sweep,
    simulate_decode,
)
from sim.arch_model.dse import _build_hw_config

REPO_ROOT = Path(__file__).resolve().parents[3]


class TestThreeTierDSE(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.m4 = ModelConfig.from_json(REPO_ROOT / "configs/models/minimax_m4.json")
        cls.g2 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade2.json")
        cls.g3 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade3.json")
        cls.v2_opt = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v2_optimal.json")
        cls.v2_cmp = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v2_compact.json")

    def test_m0_configs_preserve_baseline_numbers(self) -> None:
        r2_32 = simulate_decode(self.m4, self.g2, batch_size=32, context_len=1_048_576, use_draft=True)
        self.assertAlmostEqual(r2_32.total_package_tps, 650.2, delta=0.2)
        self.assertAlmostEqual(r2_32.total_kv_stall_ms, 0.0, delta=0.005)
        self.assertAlmostEqual(r2_32.ppa.interposer_area_mm2, 2684.0, delta=0.5)
        end = model_nand_endurance(self.m4, self.g2, sustained_total_tps=5000.0)
        self.assertAlmostEqual(end.estimated_lifetime_years, 7.01, delta=0.02)

        r3_1 = simulate_decode(self.m4, self.g3, batch_size=1, context_len=1_048_576, use_draft=True)
        r3_32 = simulate_decode(self.m4, self.g3, batch_size=32, context_len=1_048_576, use_draft=True)
        self.assertAlmostEqual(r3_1.per_user_tps, 246.4, delta=0.2)
        self.assertAlmostEqual(r3_32.total_package_tps, 1151.6, delta=0.3)

    def test_3tier_beats_hbm_ssd_and_hbf_ssd(self) -> None:
        opt_64 = simulate_decode(self.m4, self.v2_opt, batch_size=64, context_len=1_048_576, use_draft=True)
        cmp_64 = simulate_decode(self.m4, self.v2_cmp, batch_size=64, context_len=1_048_576, use_draft=True)
        hbm_ssd = _build_hw_config(4, "None", 0, "Gen5", 4, False)
        hbf_ssd = _build_hw_config(0, "G3", 6, "Gen5", 2, False)
        res_hbm_ssd = simulate_decode(self.m4, hbm_ssd, batch_size=64, context_len=1_048_576, use_draft=True)
        res_hbf_ssd = simulate_decode(self.m4, hbf_ssd, batch_size=64, context_len=1_048_576, use_draft=True)

        self.assertTrue(opt_64.footprint.fits_weights and opt_64.footprint.fits_kv_zone and opt_64.footprint.fits_hbm_fixed)
        self.assertLess(opt_64.total_kv_stall_ms, 0.05)
        self.assertTrue(opt_64.ppa.shoreline_fits)
        self.assertTrue(cmp_64.ppa.shoreline_fits)
        self.assertGreater(opt_64.total_package_tps, res_hbm_ssd.total_package_tps * 50.0)
        self.assertGreater(opt_64.total_package_tps, res_hbf_ssd.total_package_tps * 3.0)

    def test_dual_striping_improves_b1_latency(self) -> None:
        hw_off = replace(self.v2_opt, dual_stripe_non_routed=False)
        res_on = simulate_decode(self.m4, self.v2_opt, batch_size=1, context_len=1_048_576, use_draft=True)
        res_off = simulate_decode(self.m4, hw_off, batch_size=1, context_len=1_048_576, use_draft=True)
        self.assertTrue(res_on.footprint.non_routed_dual_striped)
        self.assertFalse(res_off.footprint.non_routed_dual_striped)
        self.assertGreater(res_on.per_user_tps, res_off.per_user_tps * 1.25)

    def test_dse_sweep_and_deterministic_outputs(self) -> None:
        d1 = run_dse_sweep()
        d2 = run_dse_sweep()
        self.assertEqual(json.dumps(d1, sort_keys=True), json.dumps(d2, sort_keys=True))
        self.assertGreater(d1["summary"]["feasible_b64"], 0)
        self.assertGreater(d1["summary"]["pareto_2d_count"], 0)
        flagship = d1["winners"]["flagship_optimal"]
        self.assertEqual(flagship["archetype"], "Tier3_HBM_HBF_SSD")
        self.assertTrue(flagship["shoreline_fits"])
        self.assertLess(flagship["m4_b64_stall_ms"], 0.05)

        md = render_dse_md(d1)
        svg = render_dse_svg(d1)
        self.assertEqual(md, render_dse_md(d2))
        self.assertEqual(svg, render_dse_svg(d2))
        self.assertIn("Pareto Frontier", svg)
        self.assertIn("Flagship Optimal", md)


if __name__ == "__main__":
    unittest.main()
