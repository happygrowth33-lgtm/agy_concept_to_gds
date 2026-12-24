"""Unit tests for the Palantir-style Concept-to-GDS ontology system."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from ontology import OntologyGraph, OntologyValidationError, render_snapshot, render_tracker_md

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestOntologySystem(unittest.TestCase):
    def setUp(self) -> None:
        self.graph = OntologyGraph.load(REPO_ROOT)

    def test_full_validation_passes(self) -> None:
        errors = self.graph.validate(check_disk=True, check_live_metrics=True)
        self.assertEqual(errors, [], f"Unexpected ontology validation errors: {errors}")

    def test_cycle_detection_rejects_cyclic_depends_on(self) -> None:
        g = copy.deepcopy(self.graph)
        # WI-M1-01 -> WI-M1-02 -> WI-M1-01 cycle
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

    def test_kinetic_transition_guardrails(self) -> None:
        g = copy.deepcopy(self.graph)
        # Cannot start WI-M1-02 before WI-M1-01 is verified
        with self.assertRaises(OntologyValidationError):
            g.transition_work_item("WI-M1-02", "in_progress")
        # Cannot mark WI-M1-01 verified while GATE-M1-RTL-LINT is pending
        with self.assertRaises(OntologyValidationError):
            g.transition_work_item("WI-M1-01", "verified")
        # Legal transition on ready WI-M1-01 -> in_progress
        res = g.transition_work_item("WI-M1-01", "in_progress", reason="start RTL", save=False)
        self.assertEqual(res["to"], "in_progress")

    def test_live_m0_metrics_ingested(self) -> None:
        m = self.graph.live_metrics
        self.assertAlmostEqual(m["minimax_m4_total_params_t"], 2.723, places=3)
        self.assertAlmostEqual(m["minimax_m4_active_params_b"], 67.26, places=2)
        self.assertEqual(m["minimax_m4_kv_block_bytes"], 4096)
        self.assertLess(m["g2_b32_kv_stall_ms"], 0.05)
        self.assertGreater(m["pslc_lifetime_years"], 7.0)
        _, req = self.graph.get("REQ-MOD-001")
        self.assertIn("2.723T", req["measured_value"])

    def test_ready_queue_and_critical_path(self) -> None:
        rollups = self.graph.compute_rollups()
        ready_ids = {r["id"] for r in rollups["ready_queue"]}
        self.assertEqual(ready_ids, {"WI-M1-01", "WI-M1-06"})
        cp = rollups["critical_path"]
        self.assertGreaterEqual(len(cp), 5)
        self.assertEqual(cp[0], "WI-M1-01")
        self.assertEqual(cp[-1], "WI-M3-02")

    def test_render_is_deterministic(self) -> None:
        md1 = render_tracker_md(self.graph)
        md2 = render_tracker_md(self.graph)
        self.assertEqual(md1, md2)
        snap1 = json.dumps(render_snapshot(self.graph), sort_keys=True)
        snap2 = json.dumps(render_snapshot(self.graph), sort_keys=True)
        self.assertEqual(snap1, snap2)


if __name__ == "__main__":
    unittest.main()
