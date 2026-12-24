"""Unit tests for the OpenHBF-NPU architecture, HBF/UCIe timing, endurance, and PPA simulator."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sim.arch_model import (
    HardwareConfig,
    ModelConfig,
    compute_memory_footprint,
    compute_model_stats,
    model_nand_endurance,
    simulate_decode,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


class TestOpenHBFSimulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.m4 = ModelConfig.from_json(REPO_ROOT / "configs/models/minimax_m4.json")
        cls.glm = ModelConfig.from_json(REPO_ROOT / "configs/models/glm_5_3.json")
        cls.hw_g2 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade2.json")
        cls.hw_g3 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade3.json")
        cls.hw_pure = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_pure_hbf.json")
        cls.hw_nvme = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/nvme_ssd_offload_ref.json")

    def test_minimax_m4_parameter_counts_and_kv(self) -> None:
        stats = compute_model_stats(self.m4)
        self.assertGreaterEqual(stats.total_params_b, 2680.0)
        self.assertLessEqual(stats.total_params_b, 2780.0)
        self.assertGreaterEqual(stats.active_params_b, 64.0)
        self.assertLessEqual(stats.active_params_b, 68.0)
        self.assertEqual(stats.kv_block_bytes, 4096)
        self.assertAlmostEqual(stats.kv_1m_gib, 17.0, places=2)

    def test_glm_5_3_parameter_counts(self) -> None:
        stats = compute_model_stats(self.glm)
        self.assertGreaterEqual(stats.total_params_b, 720.0)
        self.assertLessEqual(stats.total_params_b, 770.0)
        self.assertGreaterEqual(stats.active_params_b, 38.0)
        self.assertLessEqual(stats.active_params_b, 43.0)

    def test_minimax_m4_zero_kv_stall_vs_nvme_and_no_lookahead(self) -> None:
        res_g2 = simulate_decode(self.m4, self.hw_g2, batch_size=16, context_len=1_048_576, use_draft=True)
        res_g3 = simulate_decode(self.m4, self.hw_g3, batch_size=16, context_len=1_048_576, use_draft=True)
        res_nvme = simulate_decode(self.m4, self.hw_nvme, batch_size=16, context_len=1_048_576, use_draft=True)
        res_no_la = simulate_decode(
            self.m4, self.hw_g2, batch_size=16, context_len=1_048_576, use_draft=True, override_lookahead_layers=0
        )

        self.assertLess(res_g2.total_kv_stall_ms, 0.05)
        self.assertLess(res_g3.total_kv_stall_ms, 0.05)
        self.assertGreater(res_nvme.max_single_layer_kv_fetch_us, res_g2.max_single_layer_kv_fetch_us * 10.0)
        self.assertGreater(res_nvme.total_kv_stall_ms, 0.5)
        self.assertGreater(res_g2.total_package_tps, res_nvme.total_package_tps * 50.0)
        self.assertGreater(res_no_la.total_kv_stall_ms, 0.5)

    def test_throughput_monotonicity_and_tiered_advantage(self) -> None:
        res_g2 = simulate_decode(self.m4, self.hw_g2, batch_size=16, context_len=1_048_576, use_draft=True)
        res_g3 = simulate_decode(self.m4, self.hw_g3, batch_size=16, context_len=1_048_576, use_draft=True)
        self.assertGreaterEqual(res_g3.total_package_tps, res_g2.total_package_tps)

        res_tiered_b1 = simulate_decode(self.m4, self.hw_g3, batch_size=1, context_len=1_048_576, use_draft=True)
        res_pure_b1 = simulate_decode(self.m4, self.hw_pure, batch_size=1, context_len=1_048_576, use_draft=True)
        # Tiered HBM4+HBF eliminates KV stall and keeps weights within HBF capacity
        self.assertLess(res_tiered_b1.total_kv_stall_ms, res_pure_b1.total_kv_stall_ms)
        self.assertTrue(res_tiered_b1.footprint.fits_weights)
        self.assertFalse(res_pure_b1.footprint.fits_weights)

    def test_tr_latency_sweep_triggers_stall(self) -> None:
        # At batch=1 the m=2 lookahead window is ~440 us, so tR=12 us is hidden and tR=500 us stalls
        fast = simulate_decode(
            self.m4, self.hw_g2, batch_size=1, context_len=1_048_576, use_draft=True, override_tR_4kb_us=12.0
        )
        slow = simulate_decode(
            self.m4, self.hw_g2, batch_size=1, context_len=1_048_576, use_draft=True, override_tR_4kb_us=500.0
        )
        self.assertLess(fast.total_kv_stall_ms, 0.05)
        self.assertGreater(slow.total_kv_stall_ms, fast.total_kv_stall_ms)

    def test_ppa_and_endurance_sanity(self) -> None:
        res = simulate_decode(self.m4, self.hw_g3, batch_size=32, context_len=1_048_576, use_draft=True)
        self.assertTrue(res.ppa.npu_fits_reticle)
        self.assertLess(res.ppa.npu_total_mm2, 858.0)
        self.assertTrue(res.ppa.hbf_base_die_fits_footprint)
        self.assertLess(res.ppa.hbf_base_die_mm2_each, 154.0)
        self.assertLess(res.ppa.total_package_power_w, 750.0)
        self.assertGreater(res.ppa.tokens_per_sec_per_watt, 0.0)

        end = model_nand_endurance(self.m4, self.hw_g2, sustained_total_tps=5000.0)
        self.assertGreaterEqual(end.estimated_lifetime_years, 3.0)

    def test_memory_footprint_capacity_checks(self) -> None:
        fp = compute_memory_footprint(self.m4, self.hw_g2, context_len=1_048_576, concurrent_sessions=16)
        self.assertTrue(fp.fits_hbm_fixed)
        self.assertTrue(fp.fits_weights)
        self.assertTrue(fp.fits_kv_zone)

    def test_cli_suite_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "report.md"
            out_json = Path(tmp) / "report.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "sim.arch_model.run_sim",
                    "--suite",
                    "--out-md",
                    str(out_md),
                    "--out-json",
                    str(out_json),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertTrue(out_md.exists())
            self.assertTrue(out_json.exists())
            self.assertIn("MiniMax-M4", out_md.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
