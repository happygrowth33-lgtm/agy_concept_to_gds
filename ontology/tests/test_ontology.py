"""Unit tests for the Palantir-style Concept-to-GDS ontology, ReferenceSpec, and VCRM system."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from ontology import (
    OntologyGraph,
    OntologyValidationError,
    evaluate_vcrm,
    render_snapshot,
    render_spec_catalog_md,
    render_tracker_md,
    render_vcrm_md,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestOntologySystem(unittest.TestCase):
    def setUp(self) -> None:
        self.graph = OntologyGraph.load(REPO_ROOT)

    def test_full_validation_passes(self) -> None:
        errors = self.graph.validate(check_disk=True, check_live_metrics=True)
        self.assertEqual(errors, [], f"Unexpected ontology validation errors: {errors}")

    def test_cycle_detection_rejects_cyclic_depends_on(self) -> None:
        g = copy.deepcopy(self.graph)
        g.links.append({"type": "depends_on", "from": "WI-M1-01", "to": "WI-M1-02"})
        errors = g.validate(check_disk=False, check_live_metrics=False)
        self.assertTrue(any("Cycle in WorkItem depends_on graph" in e for e in errors), errors)

    def test_referential_integrity_rejects_dangling_and_bad_types(self) -> None:
        g = copy.deepcopy(self.graph)
        g.links.append({"type": "targets_chiplet", "from": "WI-M1-01", "to": "CHIP-NONEXISTENT"})
        g.links.append({"type": "part_of_chiplet", "from": "WI-M1-01", "to": "CHIP-NPU-2NM"})
        errors = g.validate(check_disk=False, check_live_metrics=False)
        self.assertTrue(any("dangling target 'CHIP-NONEXISTENT'" in e for e in errors), errors)
        self.assertTrue(any("invalid source type WorkItem for part_of_chiplet" in e for e in errors), errors)

    def test_ungrounded_requirement_and_unused_active_spec_fail(self) -> None:
        g = copy.deepcopy(self.graph)
        g.links = [
            lnk
            for lnk in g.links
            if not (lnk["type"] == "derived_from_spec" and lnk["from"] == "REQ-MOD-002")
        ]
        errors = g.validate(check_disk=False, check_live_metrics=False)
        self.assertTrue(any("REQ-MOD-002" in e and "derived_from_spec" in e for e in errors), errors)

        g2 = copy.deepcopy(self.graph)
        g2.links = [
            lnk
            for lnk in g2.links
            if not (lnk["type"] == "derived_from_spec" and lnk["to"] == "REF-PDK-INTERPOSER")
        ]
        errors2 = g2.validate(check_disk=False, check_live_metrics=False)
        self.assertTrue(any("REF-PDK-INTERPOSER" in e and "no incoming derived_from_spec" in e for e in errors2), errors2)

    def test_vcrm_evaluation_and_regression_detection(self) -> None:
        vcrm = evaluate_vcrm(self.graph)
        s = vcrm["summary"]
        self.assertEqual(s["total"], 28)
        self.assertEqual(s["evaluated_m0"], 17)
        self.assertEqual(s["passed_m0"], 17)
        self.assertEqual(s["failed_m0"], 0)
        self.assertEqual(s["pending_m1_m3"], 11)
        self.assertEqual(s["spec_coverage_pct"], 100.0)

        rows = {r["id"]: r for r in vcrm["rows"]}
        self.assertEqual(rows["REQ-ROOF-001"]["verdict"], "PASS")
        self.assertGreater(rows["REQ-ROOF-001"]["margin_pct"], 0.0)
        self.assertEqual(rows["REQ-LAT-001"]["margin_pct"], 100.0)
        self.assertEqual(rows["REQ-END-002"]["verdict"], "PASS")
        self.assertEqual(rows["REQ-PWR-002"]["verdict"], "PASS")

        # Mutate a live metric to regress and confirm FAIL + validation error
        g_bad = copy.deepcopy(self.graph)
        g_bad.live_metrics["m4_msa2_core_oi"] = 250.0
        vcrm_bad = evaluate_vcrm(g_bad)
        bad_rows = {r["id"]: r for r in vcrm_bad["rows"]}
        self.assertEqual(bad_rows["REQ-ROOF-001"]["verdict"], "FAIL")
        self.assertLess(bad_rows["REQ-ROOF-001"]["margin_pct"], 0.0)
        errs = g_bad.validate(check_disk=False, check_live_metrics=True)
        self.assertTrue(any("VCRM rule FAILED for REQ-ROOF-001" in e for e in errs), errs)

    def test_kinetic_transition_guardrails(self) -> None:
        g = copy.deepcopy(self.graph)
        with self.assertRaises(OntologyValidationError):
            g.transition_work_item("WI-M1-04", "in_progress")
        with self.assertRaises(OntologyValidationError):
            g.transition_work_item("WI-M1-02", "verified")
        res = g.transition_work_item("WI-M1-02", "in_progress", reason="start HBF base die RTL", save=False)
        self.assertEqual(res["to"], "in_progress")

    def test_live_m0_and_roofline_metrics_ingested(self) -> None:
        m = self.graph.live_metrics
        self.assertAlmostEqual(m["minimax_m4_total_params_t"], 2.723, places=3)
        self.assertAlmostEqual(m["minimax_m4_active_params_b"], 67.26, places=2)
        self.assertEqual(m["minimax_m4_kv_block_bytes"], 4096)
        self.assertLess(m["g2_b32_kv_stall_ms"], 0.05)
        self.assertGreater(m["pslc_lifetime_years"], 7.0)
        self.assertTrue(m["g2_b16_fits_all"])
        self.assertGreaterEqual(m["m4_msa2_core_oi"], 382.35)
        self.assertGreaterEqual(m["m4_vs_glm_oi_ratio"], 3.5)
        self.assertEqual(m["m4_sfu_flops_per_exp"], 896.0)
        self.assertAlmostEqual(m["ucie_g3_edge_mm"], 17.6, places=1)
        self.assertGreaterEqual(m["v2_opt_dual_stripe_b1_gain_pct"], 50.0)
        self.assertGreaterEqual(m["v3_flagship_lifetime_years"], 17.0)
        self.assertLessEqual(m["v3_flagship_hbf_w_per_stack"], 80.5)
        self.assertGreaterEqual(m["v3_flagship_b64_tps"], 2500.0)
        _, req = self.graph.get("REQ-MOD-001")
        self.assertIn("2.723T", req["measured_value"])
        _, rreq = self.graph.get("REQ-ROOF-001")
        self.assertIn("403.83", rreq["measured_value"])

    def test_ready_queue_and_critical_path(self) -> None:
        rollups = self.graph.compute_rollups()
        ready_ids = {r["id"] for r in rollups["ready_queue"]}
        self.assertEqual(ready_ids, {"WI-M1-02", "WI-M1-03"})
        cp = rollups["critical_path"]
        self.assertGreaterEqual(len(cp), 5)
        self.assertEqual(cp[0], "WI-M1-02")
        self.assertEqual(cp[-1], "WI-M3-02")

    def test_render_all_views_deterministic(self) -> None:
        self.assertEqual(render_tracker_md(self.graph), render_tracker_md(self.graph))
        self.assertEqual(render_spec_catalog_md(self.graph), render_spec_catalog_md(self.graph))
        self.assertEqual(render_vcrm_md(self.graph), render_vcrm_md(self.graph))
        snap1 = json.dumps(render_snapshot(self.graph), sort_keys=True)
        snap2 = json.dumps(render_snapshot(self.graph), sort_keys=True)
        self.assertEqual(snap1, snap2)


if __name__ == "__main__":
    unittest.main()
