"""Unit tests for OpenHBF v3 realistic OCP HBF v0.7.0 physics & DSE."""

from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path

from sim.arch_model.dse import _build_hw_config
from sim.arch_model.dse_v3_physics import run_v3_physics_dse
from sim.arch_model.memory_model import model_nand_endurance
from sim.arch_model.schema import HardwareConfig, ModelConfig
from sim.arch_model.workload_sim import simulate_decode

REPO_ROOT = Path(__file__).resolve().parents[3]


class TestV3RealisticPhysics(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.m4 = ModelConfig.from_json(REPO_ROOT / "configs/models/minimax_m4.json")
        cls.v3_payload, cls.flagship_hw = run_v3_physics_dse()

    def test_hbfresh_sanity_approx_2_2_years(self) -> None:
        """Sanity check against HBFresh (arXiv:2611.36929): 512 GiB @ 3.072 TB/s SLC -> ~2.2 yr."""
        hw = _build_hw_config(0, "G3", 1, "None", 0, False)
        hw_slc = replace(
            hw,
            hbf_cell_mode="full_slc",
            hbf_capacity_gb_per_stack=549.755813888,  # 512 GiB in decimal GB
            hbf_bw_gbs_per_stack=3072.0,
            hbf_kv_zone_fraction=0.0,
            hbf_kv_pe_cycles=100000,
            hbf_weight_pe_cycles=100000,
            hbf_read_disturb_interval=1000000,
            hbf_pages_per_block=256,
            hbf_refresh_policy="whole_block",
            hbf_wear_level_full_stack=True,
        )
        end = model_nand_endurance(
            self.m4,
            hw_slc,
            sustained_total_tps=0.0,
            sustained_hbf_read_gbs=3072.0,
            weight_footprint_gb=549.755813888,
        )
        self.assertGreater(end.read_disturb_erases_per_day, 100.0)
        self.assertLess(end.read_disturb_erases_per_day, 150.0)
        self.assertGreater(end.read_disturb_lifetime_years, 1.8)
        self.assertLess(end.read_disturb_lifetime_years, 2.7)

    def test_tlc_rd_death_and_flagship_survival(self) -> None:
        """Realistic TLC collapses (<0.1 yr); SiP-v3-Real meets all thermal & life targets."""
        audit = {row["stage_id"]: row for row in self.v3_payload["progressive_audit"]}
        self.assertLess(audit["B"]["lifetime_years"], 0.1)
        self.assertEqual(audit["B"]["limiting_mechanism"], "read_disturb")
        self.assertLess(audit["C"]["lifetime_years"], 5.0)
        self.assertGreater(audit["D"]["lifetime_years"], 15.0)

        saved_cfg = HardwareConfig.from_json(
            REPO_ROOT / "configs/hardware/openhbf_sip_v3_realistic.json"
        )
        self.assertEqual(saved_cfg.short_name, "SiP-v3-Real")
        res = simulate_decode(self.m4, saved_cfg, batch_size=64, context_len=1048576)
        self.assertGreaterEqual(res.endurance.estimated_lifetime_years, 5.0)
        self.assertLessEqual(res.ppa.total_package_power_w, 750.0)
        self.assertLessEqual(res.ppa.hbf_watts_per_stack, 80.5)
        self.assertLessEqual(res.total_kv_stall_ms, 0.05)
        self.assertTrue(res.ppa.shoreline_fits)

    def test_zipf_cache_improves_throughput_and_wear(self) -> None:
        """Enabling Zipf hot-expert HBM4 caching boosts B=64 TPS and cuts HBF refresh rate."""
        base = _build_hw_config(4, "G3", 6, "Gen5", 2, True)
        hw_no_zipf = replace(
            base,
            hbf_cell_mode="full_slc",
            hbf_tR_4kb_us=5.0,
            hbf_tR_weight_us=7.0,
            hbf_kv_pe_cycles=100000,
            hbf_weight_pe_cycles=100000,
            hbf_read_energy_pj_per_bit=6.5,
            hbf_refresh_write_energy_pj_per_bit=40.0,
            hbf_read_disturb_interval=1000000,
            hbf_pages_per_block=256,
            hbf_refresh_policy="selective_hbfresh",
            hbf_wear_level_full_stack=True,
            hbf_thermal_limit_w_per_stack=80.0,
        )
        hw_zipf = replace(
            hw_no_zipf,
            moe_zipf_alpha=1.1,
            hbm_reserve_for_hot_experts_gb=90.0,
        )
        r_no = simulate_decode(self.m4, hw_no_zipf, batch_size=64, context_len=1048576)
        r_z = simulate_decode(self.m4, hw_zipf, batch_size=64, context_len=1048576)
        self.assertGreater(r_z.footprint.hot_expert_hit_rate, 0.5)
        self.assertGreater(r_z.total_package_tps, r_no.total_package_tps * 1.5)
        self.assertGreater(r_z.ppa.hbf_thermal_throttle_ratio, r_no.ppa.hbf_thermal_throttle_ratio)

    def test_determinism_and_legacy_m0_parity(self) -> None:
        """v3 DSE is deterministic and legacy M0 config leaves v3 mechanisms dormant."""
        payload2, _ = run_v3_physics_dse()
        self.assertEqual(self.v3_payload["summary"], payload2["summary"])
        self.assertEqual(self.v3_payload["winners"], payload2["winners"])

        m0_hw = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade2.json")
        res = simulate_decode(self.m4, m0_hw, batch_size=16, context_len=1048576)
        self.assertFalse(res.ppa.hbf_thermal_throttled)
        self.assertEqual(res.ppa.hbf_refresh_power_w, 0.0)
        self.assertEqual(res.endurance.read_disturb_erases_per_day, 0.0)


if __name__ == "__main__":
    unittest.main()
