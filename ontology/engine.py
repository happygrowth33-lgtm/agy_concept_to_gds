"""Ontology loader, validator, live M0 metric ingestor, rollup engine, and kinetic actions."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .vcrm import evaluate_vcrm


DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[1]
PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2}
STAGES = ("stage_spec", "stage_rtl", "stage_verif", "stage_asap7", "stage_gt2n", "stage_signoff")


class OntologyValidationError(ValueError):
    """Raised when a kinetic action violates ontology guardrails."""


@dataclass
class OntologyGraph:
    repo_root: Path
    schema: Dict[str, Any]
    objects_by_type: Dict[str, List[Dict[str, Any]]]
    links: List[Dict[str, str]]
    object_index: Dict[str, Tuple[str, Dict[str, Any]]]
    live_metrics: Dict[str, Any]
    roofline_data: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, repo_root: str | Path = DEFAULT_REPO_ROOT, ingest_metrics: bool = True) -> "OntologyGraph":
        root = Path(repo_root).resolve()
        ont_dir = root / "ontology"
        schema = json.loads((ont_dir / "schema.json").read_text(encoding="utf-8"))
        data_dir = ont_dir / "data"

        objects_by_type: Dict[str, List[Dict[str, Any]]] = {}
        object_index: Dict[str, Tuple[str, Dict[str, Any]]] = {}

        for obj_type, meta in sorted(schema["object_types"].items()):
            items = json.loads((data_dir / meta["file"]).read_text(encoding="utf-8"))
            objects_by_type[obj_type] = items
            for item in items:
                oid = item["id"]
                if oid not in object_index:
                    object_index[oid] = (obj_type, item)

        links = json.loads((data_dir / "links.json").read_text(encoding="utf-8"))
        graph = cls(
            repo_root=root,
            schema=schema,
            objects_by_type=objects_by_type,
            links=links,
            object_index=object_index,
            live_metrics={},
            roofline_data={},
        )
        if ingest_metrics:
            report_path = root / "docs/reports/m0_baseline_sim_report.json"
            roofline_path = root / "docs/reports/m0_roofline_report.json"
            if report_path.exists():
                graph.ingest_m0_sim_metrics(
                    report_path,
                    roofline_path=roofline_path if roofline_path.exists() else None,
                )
        return graph

    def _save_object_type(self, obj_type: str) -> None:
        meta = self.schema["object_types"][obj_type]
        out_path = self.repo_root / "ontology/data" / meta["file"]
        out_path.write_text(
            json.dumps(self.objects_by_type[obj_type], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def get(self, obj_id: str) -> Tuple[str, Dict[str, Any]]:
        if obj_id not in self.object_index:
            raise KeyError(f"Unknown ontology object ID: {obj_id}")
        return self.object_index[obj_id]

    def outgoing(self, obj_id: str, link_type: Optional[str] = None) -> List[Dict[str, str]]:
        return [
            lnk
            for lnk in self.links
            if lnk["from"] == obj_id and (link_type is None or lnk["type"] == link_type)
        ]

    def incoming(self, obj_id: str, link_type: Optional[str] = None) -> List[Dict[str, str]]:
        return [
            lnk
            for lnk in self.links
            if lnk["to"] == obj_id and (link_type is None or lnk["type"] == link_type)
        ]

    def ingest_m0_sim_metrics(
        self,
        report_path: Optional[Path] = None,
        roofline_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Bind live measurements from M0 baseline simulation, roofline report, and configs."""
        path = report_path or (self.repo_root / "docs/reports/m0_baseline_sim_report.json")
        data = json.loads(path.read_text(encoding="utf-8"))

        m4_stats = data["model_stats"]["MiniMax-M4"]
        glm_stats = data["model_stats"]["GLM-5.3"]
        m4_matrix = data["minimax_m4_matrix"]
        end_rows = data["endurance_comparison"]
        ppa_rows = {r["sku"]: r for r in data["ppa_breakdown"]}

        def _find_m4(sku: str, batch: int, use_draft: bool = True) -> Dict[str, Any]:
            for row in m4_matrix:
                if row["hw_name"] == sku and row["batch_size"] == batch and row["use_draft"] == use_draft:
                    return row
            raise KeyError(f"Missing M4 sim row for {sku} batch={batch} draft={use_draft}")

        g2_b1 = _find_m4("SiP-v1-G2", 1, True)
        g2_b32 = _find_m4("SiP-v1-G2", 32, True)
        g3_b1 = _find_m4("SiP-v1-G3", 1, True)
        g3_b32 = _find_m4("SiP-v1-G3", 32, True)
        pure_b1 = _find_m4("Pure-HBF", 1, True)
        nvme_b32 = _find_m4("NVMe-Ref", 32, True)
        pslc_end = next(r for r in end_rows if "pSLC" in r["mode"])
        tlc_end = next(r for r in end_rows if "TLC" in r["mode"])

        metrics: Dict[str, Any] = {
            "minimax_m4_total_params_t": round(m4_stats["total_params_b"] / 1000.0, 3),
            "minimax_m4_active_params_b": round(m4_stats["active_params_b"], 2),
            "minimax_m4_kv_block_bytes": int(m4_stats["kv_block_bytes"]),
            "minimax_m4_kv_1m_gib": round(m4_stats["kv_1m_gib"], 2),
            "glm_5_3_total_params_t": round(glm_stats["total_params_b"] / 1000.0, 3),
            "glm_5_3_active_params_b": round(glm_stats["active_params_b"], 2),
            "g2_b1_tps": round(g2_b1["per_user_tps"], 1),
            "g2_b32_tps": round(g2_b32["total_package_tps"], 1),
            "g2_b32_kv_stall_ms": round(g2_b32["total_kv_stall_ms"], 3),
            "g2_b32_power_w": round(g2_b32["ppa"]["total_package_power_w"], 1),
            "g3_b1_tps": round(g3_b1["per_user_tps"], 1),
            "g3_b32_tps": round(g3_b32["total_package_tps"], 1),
            "g3_b32_kv_stall_ms": round(g3_b32["total_kv_stall_ms"], 3),
            "g3_b32_power_w": round(g3_b32["ppa"]["total_package_power_w"], 1),
            "pure_hbf_b1_tps": round(pure_b1["per_user_tps"], 1),
            "pure_hbf_b1_kv_stall_ms": round(pure_b1["total_kv_stall_ms"], 3),
            "nvme_b32_tps": round(nvme_b32["total_package_tps"], 1),
            "nvme_b32_kv_stall_ms": round(nvme_b32["total_kv_stall_ms"], 2),
            "pslc_lifetime_years": round(pslc_end["estimated_lifetime_years"], 2),
            "tlc_lifetime_years": round(tlc_end["estimated_lifetime_years"], 2),
            "npu_g2_mm2": round(ppa_rows["SiP-v1-G2"]["npu_total_mm2"], 1),
            "npu_g3_mm2": round(ppa_rows["SiP-v1-G3"]["npu_total_mm2"], 1),
            "hbf_base_g2_mm2": round(ppa_rows["SiP-v1-G2"]["hbf_base_die_mm2_each"], 1),
            "hbf_base_g3_mm2": round(ppa_rows["SiP-v1-G3"]["hbf_base_die_mm2_each"], 1),
            "interposer_g2_mm2": round(ppa_rows["SiP-v1-G2"]["interposer_area_mm2"], 1),
            "g2_b32_fits_weights": bool(g2_b32["footprint"]["fits_weights"]),
            "g2_b32_fits_kv_zone": bool(g2_b32["footprint"]["fits_kv_zone"]),
        }

        # Live Batch=16 memory fit and HBF BW/shoreline derived directly from repo configs
        mem_fit_note = "Batch=16 config unavailable"
        ucie_note = "UCIe shoreline config unavailable"
        hbf_bw_note = "HBF BW config unavailable"
        m4_cfg_path = self.repo_root / "configs/models/minimax_m4.json"
        g2_cfg_path = self.repo_root / "configs/hardware/openhbf_sip_v1_grade2.json"
        g3_cfg_path = self.repo_root / "configs/hardware/openhbf_sip_v1_grade3.json"
        if m4_cfg_path.exists() and g2_cfg_path.exists() and g3_cfg_path.exists():
            from sim.arch_model import HardwareConfig, ModelConfig, compute_memory_footprint

            m4_cfg = ModelConfig.from_json(m4_cfg_path)
            hw2 = HardwareConfig.from_json(g2_cfg_path)
            hw3 = HardwareConfig.from_json(g3_cfg_path)
            fp16 = compute_memory_footprint(m4_cfg, hw2, 1_048_576, 16)
            fp32 = compute_memory_footprint(m4_cfg, hw2, 1_048_576, 32)
            metrics["g2_b16_fits_all"] = bool(fp16.fits_hbm_fixed and fp16.fits_weights and fp16.fits_kv_zone)
            metrics["g2_b16_hbm_fixed_gb"] = round(fp16.hbm_used_fixed_gb, 1)
            metrics["g2_b16_hbf_weight_gb"] = round(fp16.hbf_weight_used_gb, 1)
            metrics["g2_b16_hbf_kv_gb"] = round(fp16.hbf_kv_used_gb, 1)
            metrics["hbf_g2_bw_tbs"] = round(hw2.hbf_stacks * hw2.hbf_bw_gbs_per_stack / 1000.0, 2)
            metrics["hbf_g3_bw_tbs"] = round(hw3.hbf_stacks * hw3.hbf_bw_gbs_per_stack / 1000.0, 2)
            metrics["ucie_g2_edge_mm"] = round((hw2.ucie_modules_x64 / 2.0) * 1.1, 2)
            metrics["ucie_g3_edge_mm"] = round((hw3.ucie_modules_x64 / 2.0) * 1.1, 2)
            b32_note = "Batch=32 KV overflow" if not fp32.fits_kv_zone else "Batch=32 PASS"
            mem_fit_note = (
                f"Batch=16 {'PASS' if metrics['g2_b16_fits_all'] else 'FAIL'} "
                f"(HBM {fp16.hbm_used_fixed_gb:.1f}/{hw2.hbm_total_gb:.0f} GB, "
                f"HBF Wt {fp16.hbf_weight_used_gb:.1f}/{hw2.hbf_weight_zone_gb:.0f} GB, "
                f"KV {fp16.hbf_kv_used_gb:.1f}/{hw2.hbf_kv_zone_gb:.0f} GB); {b32_note}"
            )
            hbf_bw_note = (
                f"G2 {metrics['hbf_g2_bw_tbs']:.1f} TB/s, G3 {metrics['hbf_g3_bw_tbs']:.1f} TB/s "
                f"({hw3.hbf_stacks}x {hw3.hbf_capacity_gb_per_stack:.0f} GB, "
                f"{hw3.hbf_stacks * hw3.hbf_dies_per_stack * hw3.hbf_planes_per_die} planes)"
            )
            ucie_note = (
                f"G3: {metrics['ucie_g3_edge_mm']:.1f} mm/side ({hw3.ucie_modules_x64 // 2}x x64 @ 1.1 mm); "
                f"G2: {metrics['ucie_g2_edge_mm']:.1f} mm/side"
            )

        # Ingest Hierarchical Multi-Tier Roofline report
        rpath = roofline_path or (self.repo_root / "docs/reports/m0_roofline_report.json")
        if rpath.exists():
            rdata = json.loads(rpath.read_text(encoding="utf-8"))
            self.roofline_data = rdata

            def _find_pt(model_name: str, hw_name: str, mode: str, kernel: str) -> Dict[str, Any]:
                analysis = next(
                    a for a in rdata["analyses"] if a["model_name"] == model_name and a["hw_name"] == hw_name
                )
                return next(p for p in analysis["points"] if p["mode"] == mode and p["kernel"] == kernel)

            m4_msa2_b1 = _find_pt("MiniMax-M4", "SiP-v1-G3", "Decode B=1", "MSA2_Sparse_Attn_Core")
            glm_mla_b1 = _find_pt("GLM-5.3", "SiP-v1-G3", "Decode B=1", "MLA_DSA_Core")
            m4_moe_pre = _find_pt("MiniMax-M4", "SiP-v1-G3", "Prefill 32K", "MoE_Routed_Experts_FP4")
            m4_moe_b32_g3 = _find_pt("MiniMax-M4", "SiP-v1-G3", "Decode B=32", "MoE_Routed_Experts_FP4")
            m4_moe_b32_nvme = _find_pt("MiniMax-M4", "NVMe-Ref", "Decode B=32", "MoE_Routed_Experts_FP4")
            m4_qkv_b1 = _find_pt("MiniMax-M4", "SiP-v1-G3", "Decode B=1", "MSA2_QKV_O_Proj")

            metrics["m4_msa2_core_oi"] = round(m4_msa2_b1["oi_flop_per_byte"], 2)
            metrics["glm_mla_core_oi"] = round(glm_mla_b1["oi_flop_per_byte"], 2)
            metrics["m4_vs_glm_oi_ratio"] = round(
                m4_msa2_b1["oi_flop_per_byte"] / glm_mla_b1["oi_flop_per_byte"], 2
            )
            metrics["m4_moe_prefill_oi"] = round(m4_moe_pre["oi_flop_per_byte"], 2)
            metrics["m4_moe_b32_g3_oi"] = round(m4_moe_b32_g3["oi_flop_per_byte"], 2)
            metrics["m4_moe_b32_g3_tflops"] = round(m4_moe_b32_g3["attainable_tflops"], 1)
            metrics["m4_moe_b32_nvme_tflops"] = round(m4_moe_b32_nvme["attainable_tflops"], 2)
            metrics["m4_moe_b32_vs_nvme_x"] = round(
                m4_moe_b32_g3["attainable_tflops"] / m4_moe_b32_nvme["attainable_tflops"], 1
            )
            metrics["m4_sfu_flops_per_exp"] = round(float(m4_msa2_b1["sfu_flops_per_exp"]), 1)
            metrics["glm_sfu_flops_per_exp"] = round(float(glm_mla_b1["sfu_flops_per_exp"]), 1)
            metrics["m4_qkv_b1_tflops"] = round(m4_qkv_b1["attainable_tflops"], 1)
            metrics["m4_qkv_b1_pct_peak"] = round(m4_qkv_b1["pct_of_compute_peak"], 1)

        # Ingest v2 3-Tier Memory DSE report
        dse2_path = self.repo_root / "docs/reports/m1_memory_dse_report.json"
        if dse2_path.exists():
            d2 = json.loads(dse2_path.read_text(encoding="utf-8"))
            cmp_rows = {r["config_id"]: r for r in d2.get("m0_and_striping_comparison", [])}
            no_stripe = cmp_rows.get("4HBM4+6HBF-G3+2SSD-Gen5")
            with_stripe = cmp_rows.get("4HBM4+6HBF-G3+2SSD-Gen5+Stripe")
            if no_stripe and with_stripe and no_stripe["m4_b1_tps"] > 0:
                gain = (with_stripe["m4_b1_tps"] - no_stripe["m4_b1_tps"]) / no_stripe["m4_b1_tps"] * 100.0
                metrics["v2_opt_dual_stripe_b1_gain_pct"] = round(gain, 1)
                metrics["v2_opt_b1_no_stripe_tps"] = round(no_stripe["m4_b1_tps"], 1)
                metrics["v2_opt_b1_stripe_tps"] = round(with_stripe["m4_b1_tps"], 1)
            flag2 = d2.get("winners", {}).get("flagship_optimal")
            mass2 = d2.get("winners", {}).get("massive_agent_optimal")
            if flag2:
                metrics["v2_opt_max_1m_sessions"] = int(flag2["max_1m_resident_sessions"])
            if mass2:
                metrics["v2_massive_max_1m_sessions"] = int(mass2["max_1m_resident_sessions"])

        # Ingest v3 Realistic OCP HBF v0.7.0 Physics DSE report
        dse3_path = self.repo_root / "docs/reports/m1_v3_realistic_hbf_report.json"
        if dse3_path.exists():
            d3 = json.loads(dse3_path.read_text(encoding="utf-8"))
            flag3 = d3.get("winners", {}).get("flagship")
            cool3 = d3.get("winners", {}).get("unthrottled_cool")
            audit_rows = {a["stage_id"]: a for a in d3.get("progressive_audit", [])}
            if flag3:
                metrics["v3_flagship_b64_tps"] = round(float(flag3["b64_tps"]), 1)
                metrics["v3_flagship_b1_tps"] = round(float(flag3["b1_tps"]), 1)
                metrics["v3_flagship_pkg_power_w"] = round(float(flag3["pkg_power_w"]), 1)
                metrics["v3_flagship_hbf_w_per_stack"] = round(float(flag3["hbf_watts_per_stack"]), 2)
                metrics["v3_flagship_lifetime_years"] = round(float(flag3["lifetime_years"]), 2)
                metrics["v3_flagship_hot_hit_pct"] = round(float(flag3["hot_expert_hit_rate"]) * 100.0, 1)
                metrics["v3_flagship_bom_usd"] = round(float(flag3["bom_usd"]), 1)
                metrics["v3_flagship_tps_per_k_usd"] = round(float(flag3["tps_per_k_usd"]), 1)
                metrics["v3_flagship_throttle_ratio"] = round(float(flag3["throttle_ratio"]), 2)
            if cool3:
                metrics["v3_cool_hbf_w_per_stack"] = round(float(cool3["hbf_watts_per_stack"]), 1)
                metrics["v3_cool_pkg_power_w"] = round(float(cool3["pkg_power_w"]), 1)
            if "B" in audit_rows:
                metrics["v3_audit_tlc_lifetime_years"] = round(float(audit_rows["B"]["lifetime_years"]), 2)
            if "C" in audit_rows:
                metrics["v3_audit_slc_wb_lifetime_years"] = round(float(audit_rows["C"]["lifetime_years"]), 2)

        self.live_metrics = metrics

        req_bindings = {
            "minimax_m4_params_kv": (
                f"{metrics['minimax_m4_total_params_t']:.3f}T / {metrics['minimax_m4_active_params_b']:.2f}B, "
                f"{metrics['minimax_m4_kv_block_bytes']} B block, {metrics['minimax_m4_kv_1m_gib']:.2f} GiB @ 1M"
            ),
            "glm_5_3_params": (
                f"{metrics['glm_5_3_total_params_t']:.3f}T / {metrics['glm_5_3_active_params_b']:.2f}B"
            ),
            "minimax_m4_mem_fit_b16": mem_fit_note,
            "hbf_bw_grades": hbf_bw_note,
            "minimax_m4_kv_stall_b32": (
                f"G2/G3: {metrics['g2_b32_kv_stall_ms']:.2f} ms / {metrics['g3_b32_kv_stall_ms']:.2f} ms "
                f"(vs NVMe-Ref {metrics['nvme_b32_kv_stall_ms']:.2f} ms)"
            ),
            "pslc_lifetime_years": (
                f"{metrics['pslc_lifetime_years']:.2f} yrs pSLC (vs {metrics['tlc_lifetime_years']:.2f} yrs TLC direct)"
            ),
            "ppa_envelope_g2_g3": (
                f"NPU {metrics['npu_g2_mm2']:.1f}-{metrics['npu_g3_mm2']:.1f} mm2; "
                f"HBF Base {metrics['hbf_base_g2_mm2']:.1f}-{metrics['hbf_base_g3_mm2']:.1f} mm2/ea; "
                f"Pkg {metrics['g2_b32_power_w']:.1f}-{metrics['g3_b32_power_w']:.1f} W"
            ),
            "ucie_shoreline_g3": ucie_note,
        }
        if "m4_msa2_core_oi" in metrics:
            req_bindings["roofline_msa2_oi"] = (
                f"{metrics['m4_msa2_core_oi']:.2f} FLOP/B vs GLM {metrics['glm_mla_core_oi']:.2f} "
                f"({metrics['m4_vs_glm_oi_ratio']:.2f}x), HBM4 ridge 382.35"
            )
            req_bindings["roofline_moe_prefill_oi"] = (
                f"Prefill 32K OI={metrics['m4_moe_prefill_oi']:.2f} FLOP/B (2600 TFLOPS); "
                f"Decode B=32 G3 {metrics['m4_moe_b32_g3_tflops']:.1f} vs NVMe {metrics['m4_moe_b32_nvme_tflops']:.2f} TFLOPS "
                f"({metrics['m4_moe_b32_vs_nvme_x']:.1f}x)"
            )
            req_bindings["roofline_sfu_ratio"] = (
                f"{metrics['m4_sfu_flops_per_exp']:.0f} FLOP/exp "
                f"(vs GLM-5.3 {metrics['glm_sfu_flops_per_exp']:.0f} FLOP/exp)"
            )
        if "v2_opt_dual_stripe_b1_gain_pct" in metrics and "v3_flagship_b1_tps" in metrics:
            req_bindings["v2_dual_stripe_b1_gain"] = (
                f"+{metrics['v2_opt_dual_stripe_b1_gain_pct']:.1f}% B=1 "
                f"({metrics['v2_opt_b1_no_stripe_tps']:.1f} -> {metrics['v2_opt_b1_stripe_tps']:.1f} tok/s); "
                f"SiP-v3-Real B=1 {metrics['v3_flagship_b1_tps']:.1f} tok/s"
            )
        if "v2_opt_max_1m_sessions" in metrics and "v2_massive_max_1m_sessions" in metrics:
            req_bindings["v2_l3_ssd_sessions"] = (
                f"{metrics['v2_opt_max_1m_sessions']} sessions @ 2x Gen5 SSD "
                f"({metrics['v2_massive_max_1m_sessions']} @ 4x Gen6); B=64 stall 0.00 ms, reticle 3.54-3.57x"
            )
        if "v3_flagship_b64_tps" in metrics:
            req_bindings["v3_zipf_b64_tps"] = (
                f"{metrics['v3_flagship_b64_tps']:.1f} tok/s (B=64), "
                f"hot hit {metrics['v3_flagship_hot_hit_pct']:.1f}%, "
                f"${metrics['v3_flagship_bom_usd']:,.0f} ({metrics['v3_flagship_tps_per_k_usd']:.1f} tok/s/$k)"
            )
            req_bindings["v3_rd_lifetime_years"] = (
                f"{metrics['v3_flagship_lifetime_years']:.2f} yrs SiP-v3-Real "
                f"(vs TLC {metrics.get('v3_audit_tlc_lifetime_years', 0.0):.2f} yr, "
                f"SLC WB {metrics.get('v3_audit_slc_wb_lifetime_years', 0.0):.2f} yr)"
            )
            req_bindings["v3_pkg_power_w"] = (
                f"{metrics['v3_flagship_pkg_power_w']:.1f} W SiP-v3-Real "
                f"(Cool G1 {metrics.get('v3_cool_pkg_power_w', 0.0):.1f} W)"
            )
            req_bindings["v3_hbf_w_per_stack"] = (
                f"{metrics['v3_flagship_hbf_w_per_stack']:.2f} W/stk @ {metrics['v3_flagship_throttle_ratio']:.2f}x "
                f"(Cool G1 {metrics.get('v3_cool_hbf_w_per_stack', 0.0):.1f} W/stk unthrottled)"
            )

        for req in self.objects_by_type.get("Requirement", []):
            key = req.get("metric_key")
            if key in req_bindings:
                req["measured_value"] = req_bindings[key]

        chip_updates = {
            "CHIP-NPU-2NM": (metrics["npu_g3_mm2"], round(ppa_rows["SiP-v1-G3"]["npu_power_w"], 1)),
            "CHIP-HBF-BASE-7NM": (metrics["hbf_base_g3_mm2"], round(ppa_rows["SiP-v1-G3"]["hbf_base_die_power_w"], 1)),
            "CHIP-HBF-NAND-16HI": (154.0, round(ppa_rows["SiP-v1-G3"]["hbf_nand_power_w"], 1)),
            "CHIP-HBM4": (121.0, round(ppa_rows["SiP-v1-G3"]["hbm_power_w"], 1)),
            "CHIP-INTERPOSER-2P5D": (metrics["interposer_g2_mm2"], None),
        }
        for chip in self.objects_by_type.get("Chiplet", []):
            if chip["id"] in chip_updates:
                area, power = chip_updates[chip["id"]]
                chip["measured_area_mm2"] = area
                chip["measured_power_w"] = power

        return metrics

    def _detect_cycles(self, target_type: str) -> List[str]:
        adj: Dict[str, List[str]] = defaultdict(list)
        nodes = sorted(item["id"] for item in self.objects_by_type.get(target_type, []))
        node_set = set(nodes)
        for lnk in self.links:
            if lnk["type"] == "depends_on" and lnk["from"] in node_set and lnk["to"] in node_set:
                adj[lnk["from"]].append(lnk["to"])

        color: Dict[str, int] = {n: 0 for n in nodes}  # 0=white, 1=gray, 2=black
        errors: List[str] = []

        def dfs(u: str, path: List[str]) -> None:
            color[u] = 1
            for v in sorted(adj[u]):
                if color[v] == 1:
                    cycle = " -> ".join(path[path.index(v) :] + [v])
                    errors.append(f"Cycle in {target_type} depends_on graph: {cycle}")
                elif color[v] == 0:
                    dfs(v, path + [v])
            color[u] = 2

        for n in nodes:
            if color[n] == 0:
                dfs(n, [n])
        return errors

    def validate(self, check_disk: bool = True, check_live_metrics: bool = True) -> List[str]:
        """Validate schema compliance, referential integrity, DAG acyclicity, coverage, and M0 ground truth."""
        errors: List[str] = []
        seen_ids: Dict[str, str] = {}

        # 1. Unique IDs, prefixes, required fields, status enums
        for obj_type, meta in sorted(self.schema["object_types"].items()):
            prefixes = tuple(meta.get("prefixes", [meta["prefix"]]))
            status_enum = set(meta["status_enum"])
            for item in self.objects_by_type.get(obj_type, []):
                oid = item.get("id", "")
                if not oid:
                    errors.append(f"{obj_type}: item missing 'id'")
                    continue
                if oid in seen_ids:
                    errors.append(f"Duplicate ID '{oid}' in {seen_ids[oid]} and {obj_type}")
                seen_ids[oid] = obj_type
                if not any(oid.startswith(p) for p in prefixes):
                    errors.append(f"{obj_type} '{oid}' does not match prefix {prefixes}")
                for field_name in meta["required_fields"]:
                    if field_name not in item or item[field_name] is None or item[field_name] == "":
                        errors.append(f"{obj_type} '{oid}' missing required field '{field_name}'")
                if obj_type == "HardwareBlock":
                    for st in STAGES:
                        if item.get(st) not in status_enum:
                            errors.append(f"HardwareBlock '{oid}' invalid {st}='{item.get(st)}'")
                else:
                    if item.get("status") not in status_enum:
                        errors.append(f"{obj_type} '{oid}' invalid status='{item.get('status')}'")

        # 2. Link referential integrity & domain/range checks
        link_types = self.schema["link_types"]
        seen_edges = set()
        for idx, lnk in enumerate(self.links):
            ltype = lnk.get("type")
            src = lnk.get("from")
            dst = lnk.get("to")
            if ltype not in link_types:
                errors.append(f"Link[{idx}] unknown type '{ltype}'")
                continue
            if src not in seen_ids:
                errors.append(f"Link[{idx}] dangling source '{src}' ({ltype})")
                continue
            if dst not in seen_ids:
                errors.append(f"Link[{idx}] dangling target '{dst}' ({ltype})")
                continue
            src_type = seen_ids[src]
            dst_type = seen_ids[dst]
            spec = link_types[ltype]
            if src_type not in spec["from_types"]:
                errors.append(f"Link[{idx}] invalid source type {src_type} for {ltype} ({src} -> {dst})")
            if dst_type not in spec["to_types"]:
                errors.append(f"Link[{idx}] invalid target type {dst_type} for {ltype} ({src} -> {dst})")
            if ltype == "depends_on" and src_type != dst_type:
                errors.append(f"Link[{idx}] cross-type depends_on not allowed: {src}({src_type}) -> {dst}({dst_type})")
            edge_key = (ltype, src, dst)
            if edge_key in seen_edges:
                errors.append(f"Link[{idx}] duplicate edge {edge_key}")
            seen_edges.add(edge_key)

        # 3. DAG acyclicity
        errors.extend(self._detect_cycles("ProgramMilestone"))
        errors.extend(self._detect_cycles("WorkItem"))

        # 4. Coverage invariants
        for wi in self.objects_by_type.get("WorkItem", []):
            ms_links = self.outgoing(wi["id"], "belongs_to_milestone")
            if len(ms_links) != 1:
                errors.append(f"WorkItem '{wi['id']}' must have exactly 1 belongs_to_milestone link (found {len(ms_links)})")
            elif ms_links[0]["to"] != wi["milestone_id"]:
                errors.append(f"WorkItem '{wi['id']}' milestone_id mismatch vs link ({wi['milestone_id']} != {ms_links[0]['to']})")

        for req in self.objects_by_type.get("Requirement", []):
            impl = self.incoming(req["id"], "implements_requirement")
            gates = self.outgoing(req["id"], "verified_by_gate")
            spec_links = self.outgoing(req["id"], "derived_from_spec")
            if not impl:
                errors.append(f"Requirement '{req['id']}' has no implementing WorkItem/HardwareBlock")
            if not gates:
                errors.append(f"Requirement '{req['id']}' has no verified_by_gate link")
            if not spec_links:
                errors.append(f"Requirement '{req['id']}' has no derived_from_spec link")
            else:
                src_id = req.get("source_spec_id")
                spec_targets = {l["to"] for l in spec_links}
                if src_id not in spec_targets:
                    errors.append(
                        f"Requirement '{req['id']}' source_spec_id '{src_id}' missing from derived_from_spec links {sorted(spec_targets)}"
                    )
                elif src_id in seen_ids:
                    src_type, src_obj = self.get(src_id)
                    if src_type != "ReferenceSpec" or src_obj.get("status") != "active":
                        errors.append(
                            f"Requirement '{req['id']}' source_spec_id '{src_id}' must reference an active ReferenceSpec"
                        )

        for ref in self.objects_by_type.get("ReferenceSpec", []):
            if ref.get("status") == "active" and not self.incoming(ref["id"], "derived_from_spec"):
                errors.append(f"Active ReferenceSpec '{ref['id']}' has no incoming derived_from_spec link")

        for blk in self.objects_by_type.get("HardwareBlock", []):
            chip_links = self.outgoing(blk["id"], "part_of_chiplet")
            if len(chip_links) != 1:
                errors.append(f"HardwareBlock '{blk['id']}' must have exactly 1 part_of_chiplet link")
            elif chip_links[0]["to"] != blk["chiplet_id"]:
                errors.append(f"HardwareBlock '{blk['id']}' chiplet_id mismatch vs link")

        # 5. Ground-truth invariants for verified WorkItems
        for wi in self.objects_by_type.get("WorkItem", []):
            if wi["status"] != "verified":
                continue
            for dep in self.outgoing(wi["id"], "depends_on"):
                _, dep_obj = self.get(dep["to"])
                if dep_obj["status"] != "verified":
                    errors.append(f"Verified WorkItem '{wi['id']}' depends on unverified '{dep['to']}' ({dep_obj['status']})")
            for gl in self.outgoing(wi["id"], "verified_by_gate"):
                _, gate_obj = self.get(gl["to"])
                if gate_obj["status"] not in ("passing", "waived"):
                    errors.append(f"Verified WorkItem '{wi['id']}' linked to non-passing gate '{gl['to']}' ({gate_obj['status']})")
            if check_disk:
                for al in self.outgoing(wi["id"], "produces_artifact"):
                    _, art_obj = self.get(al["to"])
                    p = self.repo_root / art_obj["repo_path"]
                    if not p.exists():
                        errors.append(f"Verified WorkItem '{wi['id']}' artifact missing on disk: {art_obj['repo_path']}")

        # 6. Live M0 quantitative threshold & VCRM rule checks
        if check_live_metrics and self.live_metrics:
            m = self.live_metrics
            if not (2.68 <= m["minimax_m4_total_params_t"] <= 2.78):
                errors.append(f"M0 metric regression: MiniMax-M4 total params {m['minimax_m4_total_params_t']}T out of [2.68, 2.78]")
            if not (64.0 <= m["minimax_m4_active_params_b"] <= 68.0):
                errors.append(f"M0 metric regression: MiniMax-M4 active params {m['minimax_m4_active_params_b']}B out of [64, 68]")
            if m["minimax_m4_kv_block_bytes"] != 4096:
                errors.append(f"M0 metric regression: KV block bytes {m['minimax_m4_kv_block_bytes']} != 4096")
            if m["g2_b32_kv_stall_ms"] >= 0.05:
                errors.append(f"M0 metric regression: G2 b32 KV stall {m['g2_b32_kv_stall_ms']} ms >= 0.05")
            if m["pslc_lifetime_years"] < 3.0:
                errors.append(f"M0 metric regression: pSLC lifetime {m['pslc_lifetime_years']} yrs < 3.0")
            if m["npu_g3_mm2"] >= 858.0:
                errors.append(f"M0 metric regression: NPU die area {m['npu_g3_mm2']} mm2 >= 858.0")
            if m["hbf_base_g3_mm2"] >= 154.0:
                errors.append(f"M0 metric regression: HBF base die {m['hbf_base_g3_mm2']} mm2 >= 154.0")
            if "m4_vs_glm_oi_ratio" in m and m["m4_vs_glm_oi_ratio"] < 3.5:
                errors.append(
                    f"M0 roofline regression: MSA2 vs MLA OI ratio {m['m4_vs_glm_oi_ratio']}x < 3.5x"
                )
            vcrm = evaluate_vcrm(self)
            for row in vcrm["rows"]:
                if row["verdict"] == "FAIL":
                    errors.append(
                        f"VCRM rule FAILED for {row['id']}: {row['rule_detail']} (margin {row['margin_pct']}%)"
                    )

        return errors

    def compute_rollups(self) -> Dict[str, Any]:
        """Compute milestone progress, ready queue, critical path, VCRM, roofline, and block readiness."""
        work_items = sorted(self.objects_by_type.get("WorkItem", []), key=lambda x: x["id"])
        milestones = sorted(self.objects_by_type.get("ProgramMilestone", []), key=lambda x: x["id"])
        refs = self.objects_by_type.get("ReferenceSpec", [])
        reqs = self.objects_by_type.get("Requirement", [])
        gates = self.objects_by_type.get("VerificationGate", [])
        drs = self.objects_by_type.get("DecisionOrRisk", [])
        blocks = sorted(self.objects_by_type.get("HardwareBlock", []), key=lambda x: (x["chiplet_id"], x["id"]))

        ms_progress: List[Dict[str, Any]] = []
        for ms in milestones:
            ms_wis = [wi for wi in work_items if wi["milestone_id"] == ms["id"]]
            counts = defaultdict(int)
            for wi in ms_wis:
                counts[wi["status"]] += 1
            total = len(ms_wis)
            verified = counts["verified"]
            pct = round((verified / total * 100.0) if total else 0.0, 1)
            ms_progress.append(
                {
                    "id": ms["id"],
                    "phase": ms["phase"],
                    "title": ms["title"],
                    "status": ms["status"],
                    "github_milestone_number": ms.get("github_milestone_number"),
                    "total": total,
                    "verified": verified,
                    "in_progress": counts["in_progress"],
                    "ready": counts["ready"],
                    "blocked": counts["blocked"],
                    "planned": counts["planned"],
                    "completion_pct": pct,
                }
            )

        # Ready-to-Execute Queue: unverified WorkItems whose dependencies are all verified
        ready_queue: List[Dict[str, Any]] = []
        for wi in work_items:
            if wi["status"] == "verified":
                continue
            deps = sorted(lnk["to"] for lnk in self.outgoing(wi["id"], "depends_on"))
            if all(self.get(d)[1]["status"] == "verified" for d in deps):
                ready_queue.append(
                    {
                        "id": wi["id"],
                        "title": wi["title"],
                        "milestone_id": wi["milestone_id"],
                        "priority": wi["priority"],
                        "status": wi["status"],
                        "owner_domain": wi["owner_domain"],
                        "github_issue_number": wi.get("github_issue_number"),
                        "github_issue_url": wi.get("github_issue_url"),
                        "dependencies": deps,
                    }
                )
        ready_queue.sort(key=lambda x: (x["milestone_id"], PRIORITY_ORDER.get(x["priority"], 9), x["id"]))

        # Critical Path: longest chain of unverified WorkItems ending at final release node (or sink)
        unverified_ids = {wi["id"] for wi in work_items if wi["status"] != "verified"}
        succ: Dict[str, List[str]] = defaultdict(list)
        for lnk in self.links:
            if lnk["type"] == "depends_on" and lnk["from"] in unverified_ids and lnk["to"] in unverified_ids:
                succ[lnk["to"]].append(lnk["from"])

        memo: Dict[str, List[str]] = {}

        def longest_from(node: str) -> List[str]:
            if node in memo:
                return memo[node]
            best_tail: List[str] = []
            for nxt in sorted(succ[node]):
                cand = longest_from(nxt)
                if len(cand) > len(best_tail) or (len(cand) == len(best_tail) and cand < best_tail):
                    best_tail = cand
            memo[node] = [node] + best_tail
            return memo[node]

        critical_path: List[str] = []
        for item in ready_queue:
            cand = longest_from(item["id"])
            if len(cand) > len(critical_path) or (len(cand) == len(critical_path) and cand < critical_path):
                critical_path = cand

        # Block readiness metrics
        stage_totals = {st: {"done": 0, "applicable": 0} for st in STAGES}
        for blk in blocks:
            for st in STAGES:
                val = blk[st]
                if val != "na":
                    stage_totals[st]["applicable"] += 1
                    if val == "done":
                        stage_totals[st]["done"] += 1

        # Overall KPI counts
        total_wi = len(work_items)
        verified_wi = sum(1 for w in work_items if w["status"] == "verified")
        verified_reqs = sum(1 for r in reqs if r["status"] in ("verified_sim", "verified_rtl", "verified_gds"))
        passing_gates = sum(1 for g in gates if g["status"] == "passing")
        open_risks = [d for d in drs if d["kind"] == "RISK" and d["status"] in ("open", "mitigating")]
        risk_by_sev = defaultdict(int)
        for r in open_risks:
            risk_by_sev[r["severity"]] += 1

        vcrm_summary = evaluate_vcrm(self)["summary"]
        m = self.live_metrics
        roofline_summary: Dict[str, Any] = {}
        if "m4_msa2_core_oi" in m:
            roofline_summary = {
                "m4_msa2_core_oi": m["m4_msa2_core_oi"],
                "glm_mla_core_oi": m["glm_mla_core_oi"],
                "m4_vs_glm_oi_ratio": m["m4_vs_glm_oi_ratio"],
                "m4_moe_prefill_oi": m["m4_moe_prefill_oi"],
                "m4_moe_b32_g3_tflops": m["m4_moe_b32_g3_tflops"],
                "m4_moe_b32_nvme_tflops": m["m4_moe_b32_nvme_tflops"],
                "m4_moe_b32_vs_nvme_x": m["m4_moe_b32_vs_nvme_x"],
                "m4_sfu_flops_per_exp": m["m4_sfu_flops_per_exp"],
                "m4_qkv_b1_tflops": m["m4_qkv_b1_tflops"],
                "m4_qkv_b1_pct_peak": m["m4_qkv_b1_pct_peak"],
            }

        return {
            "total_objects": len(self.object_index),
            "total_links": len(self.links),
            "reference_specs_active": sum(1 for r in refs if r.get("status") == "active"),
            "reference_specs_excluded": sum(1 for r in refs if r.get("status") == "excluded"),
            "overall_work_items_total": total_wi,
            "overall_work_items_verified": verified_wi,
            "overall_completion_pct": round((verified_wi / total_wi * 100.0) if total_wi else 0.0, 1),
            "requirements_total": len(reqs),
            "requirements_verified": verified_reqs,
            "gates_total": len(gates),
            "gates_passing": passing_gates,
            "open_risks_total": len(open_risks),
            "open_risks_by_severity": {k: risk_by_sev[k] for k in ("high", "medium", "low") if risk_by_sev[k]},
            "adrs_accepted": sum(1 for d in drs if d["kind"] == "ADR" and d["status"] == "accepted"),
            "vcrm_summary": vcrm_summary,
            "roofline_summary": roofline_summary,
            "milestone_progress": ms_progress,
            "ready_queue": ready_queue,
            "critical_path": critical_path,
            "block_stage_readiness": stage_totals,
        }

    # --- Kinetic Actions ---
    def transition_work_item(
        self, wi_id: str, new_status: str, reason: str = "", save: bool = False
    ) -> Dict[str, Any]:
        """Kinetic action enforcing dependency, gate, and artifact guardrails."""
        obj_type, wi = self.get(wi_id)
        if obj_type != "WorkItem":
            raise OntologyValidationError(f"{wi_id} is {obj_type}, expected WorkItem")
        allowed = set(self.schema["object_types"]["WorkItem"]["status_enum"])
        if new_status not in allowed:
            raise OntologyValidationError(f"Invalid status '{new_status}'; allowed={sorted(allowed)}")

        if new_status in ("ready", "in_progress", "verified"):
            unmet_deps = [
                lnk["to"]
                for lnk in self.outgoing(wi_id, "depends_on")
                if self.get(lnk["to"])[1]["status"] != "verified"
            ]
            if unmet_deps:
                raise OntologyValidationError(
                    f"Cannot transition {wi_id} -> {new_status}: unverified dependencies {sorted(unmet_deps)}"
                )

        if new_status == "verified":
            failing_gates = [
                lnk["to"]
                for lnk in self.outgoing(wi_id, "verified_by_gate")
                if self.get(lnk["to"])[1]["status"] not in ("passing", "waived")
            ]
            if failing_gates:
                raise OntologyValidationError(
                    f"Cannot mark {wi_id} verified: non-passing gates {sorted(failing_gates)}"
                )
            missing_artifacts = [
                self.get(lnk["to"])[1]["repo_path"]
                for lnk in self.outgoing(wi_id, "produces_artifact")
                if not (self.repo_root / self.get(lnk["to"])[1]["repo_path"]).exists()
            ]
            if missing_artifacts:
                raise OntologyValidationError(
                    f"Cannot mark {wi_id} verified: missing artifacts {sorted(missing_artifacts)}"
                )

        prev = wi["status"]
        wi["status"] = new_status
        if save:
            self._save_object_type("WorkItem")
        return {"action": "TransitionWorkItem", "id": wi_id, "from": prev, "to": new_status, "reason": reason}

    def record_gate_result(
        self, gate_id: str, new_status: str, result_summary: str, save: bool = False
    ) -> Dict[str, Any]:
        """Kinetic action updating VerificationGate status and summary."""
        obj_type, gate = self.get(gate_id)
        if obj_type != "VerificationGate":
            raise OntologyValidationError(f"{gate_id} is {obj_type}, expected VerificationGate")
        allowed = set(self.schema["object_types"]["VerificationGate"]["status_enum"])
        if new_status not in allowed:
            raise OntologyValidationError(f"Invalid gate status '{new_status}'; allowed={sorted(allowed)}")
        prev = gate["status"]
        gate["status"] = new_status
        gate["result_summary"] = result_summary
        if save:
            self._save_object_type("VerificationGate")
        return {"action": "RecordGateResult", "id": gate_id, "from": prev, "to": new_status, "summary": result_summary}


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenHBF-NPU Palantir-Style Ontology Engine")
    parser.add_argument("--validate", action="store_true", help="Validate ontology integrity and M0 metrics")
    parser.add_argument("--summary", action="store_true", help="Print rolled-up KPI summary")
    parser.add_argument("--action", choices=["transition", "record-gate"], help="Execute kinetic action")
    parser.add_argument("--id", type=str, help="Object ID for action")
    parser.add_argument("--status", type=str, help="Target status for action")
    parser.add_argument("--note", type=str, default="", help="Reason or result summary")
    parser.add_argument("--save", action="store_true", help="Persist kinetic action mutation to JSON")
    args = parser.parse_args()

    graph = OntologyGraph.load()

    if args.action == "transition":
        if not args.id or not args.status:
            parser.error("--id and --status required for transition")
        res = graph.transition_work_item(args.id, args.status, reason=args.note, save=args.save)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.action == "record-gate":
        if not args.id or not args.status:
            parser.error("--id and --status required for record-gate")
        res = graph.record_gate_result(args.id, args.status, result_summary=args.note, save=args.save)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    exit_code = 0
    if args.validate or not args.summary:
        errors = graph.validate()
        if errors:
            print(f"Ontology validation FAILED ({len(errors)} errors):")
            for err in errors:
                print(f"  - {err}")
            exit_code = 1
        else:
            print("Ontology validation PASSED (0 errors)")

    if args.summary:
        rollups = graph.compute_rollups()
        vs = rollups["vcrm_summary"]
        print(
            f"Objects: {rollups['total_objects']} | Links: {rollups['total_links']} | "
            f"ReferenceSpecs: {rollups['reference_specs_active']} active / {rollups['reference_specs_excluded']} excluded | "
            f"Progress: {rollups['overall_work_items_verified']}/{rollups['overall_work_items_total']} "
            f"({rollups['overall_completion_pct']:.1f}%)"
        )
        print(
            f"Requirements verified: {rollups['requirements_verified']}/{rollups['requirements_total']} | "
            f"VCRM M0: {vs['passed_m0']}/{vs['evaluated_m0']} PASS ({vs['failed_m0']} FAIL, {vs['pending_m1_m3']} pending, "
            f"spec coverage {vs['spec_coverage_pct']:.1f}%) | "
            f"Gates passing: {rollups['gates_passing']}/{rollups['gates_total']} | "
            f"Open risks: {rollups['open_risks_total']} {rollups['open_risks_by_severity']}"
        )
        print("Milestones:")
        for mp in rollups["milestone_progress"]:
            print(f"  - {mp['id']}: {mp['verified']}/{mp['total']} ({mp['completion_pct']:.1f}%) [{mp['status']}]")
        print("Ready Queue:", [r["id"] for r in rollups["ready_queue"]])
        print("Critical Path:", " -> ".join(rollups["critical_path"]))
        if graph.live_metrics:
            m = graph.live_metrics
            print(
                f"Live M0: MiniMax-M4 {m['minimax_m4_total_params_t']}T/{m['minimax_m4_active_params_b']}B, "
                f"G2 b32 {m['g2_b32_tps']} tok/s (stall {m['g2_b32_kv_stall_ms']} ms), "
                f"pSLC {m['pslc_lifetime_years']} yrs, NPU {m['npu_g3_mm2']} mm2"
            )
            if "m4_msa2_core_oi" in m:
                print(
                    f"Roofline: MSA2 Core OI {m['m4_msa2_core_oi']} vs GLM {m['glm_mla_core_oi']} ({m['m4_vs_glm_oi_ratio']}x), "
                    f"MoE Prefill 32K OI {m['m4_moe_prefill_oi']}, SFU {m['m4_sfu_flops_per_exp']:.0f} FLOP/exp"
                )

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
