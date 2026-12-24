"""Unit tests for the hierarchical multi-tier Roofline analyzer and SVG generator."""

from __future__ import annotations

import unittest
from pathlib import Path

from sim.arch_model import (
    HardwareConfig,
    ModelConfig,
    analyze_roofline,
    build_roofline_suite,
    render_roofline_svg,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


class TestRooflineModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.m4 = ModelConfig.from_json(REPO_ROOT / "configs/models/minimax_m4.json")
        cls.glm = ModelConfig.from_json(REPO_ROOT / "configs/models/glm_5_3.json")
        cls.hw_g2 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade2.json")
        cls.hw_g3 = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/openhbf_sip_v1_grade3.json")
        cls.hw_nvme = HardwareConfig.from_json(REPO_ROOT / "configs/hardware/nvme_ssd_offload_ref.json")

    def test_msa2_vs_mla_sparse_attention_oi(self) -> None:
        r_m4 = analyze_roofline(self.m4, self.hw_g3)
        r_glm = analyze_roofline(self.glm, self.hw_g3)

        m4_core = next(p for p in r_m4.points if p.kernel == "MSA2_Sparse_Attn_Core" and p.mode == "Decode B=1")
        glm_core = next(p for p in r_glm.points if p.kernel == "MLA_DSA_Core" and p.mode == "Decode B=1")

        self.assertAlmostEqual(m4_core.oi_flop_per_byte, 403.83, delta=0.5)
        self.assertEqual(m4_core.bound_type, "compute_bound")
        self.assertEqual(m4_core.sfu_flops_per_exp, 896.0)

        self.assertAlmostEqual(glm_core.oi_flop_per_byte, 110.70, delta=0.5)
        self.assertEqual(glm_core.bound_type, "memory_bound")
        self.assertGreater(m4_core.oi_flop_per_byte / glm_core.oi_flop_per_byte, 3.5)

    def test_moe_decode_to_prefill_transition(self) -> None:
        r_g2 = analyze_roofline(self.m4, self.hw_g2)
        r_g3 = analyze_roofline(self.m4, self.hw_g3)
        r_nvme = analyze_roofline(self.m4, self.hw_nvme)

        g3_b1 = next(p for p in r_g3.points if p.kernel == "MoE_Routed_Experts_FP4" and p.mode == "Decode B=1")
        g3_b32 = next(p for p in r_g3.points if p.kernel == "MoE_Routed_Experts_FP4" and p.mode == "Decode B=32")
        g2_b32 = next(p for p in r_g2.points if p.kernel == "MoE_Routed_Experts_FP4" and p.mode == "Decode B=32")
        nvme_b32 = next(p for p in r_nvme.points if p.kernel == "MoE_Routed_Experts_FP4" and p.mode == "Decode B=32")
        g3_pf = next(p for p in r_g3.points if p.kernel == "MoE_Routed_Experts_FP4" and p.mode == "Prefill 32K")

        self.assertEqual(g3_b1.bound_type, "memory_bound")
        self.assertLess(g3_b1.oi_flop_per_byte, 10.0)
        self.assertEqual(g3_b32.bound_type, "memory_bound")
        self.assertEqual(g3_pf.bound_type, "compute_bound")
        self.assertGreater(g3_pf.oi_flop_per_byte, 1000.0)
        self.assertGreater(g3_b32.attainable_tflops, g2_b32.attainable_tflops)
        self.assertGreater(g3_b32.attainable_tflops / nvme_b32.attainable_tflops, 100.0)

    def test_svg_generation_contains_ceilings_and_kernels(self) -> None:
        suite = build_roofline_suite()
        svg = render_roofline_svg(suite)
        self.assertTrue(svg.startswith("<svg "))
        self.assertTrue(svg.strip().endswith("</svg>"))
        for expected in ("L0 SRAM 64 TB/s", "HBF G3 12 TB/s", "HBM4 3.4 TB/s", "M4 MSA2 Core B=1", "GLM MLA Core B=1"):
            self.assertIn(expected, svg)


if __name__ == "__main__":
    unittest.main()
