"""Deterministic renderer generating TRACKER.md, SPEC_CATALOG.md, VCRM.md, and snapshot.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from .engine import DEFAULT_REPO_ROOT, OntologyGraph, STAGES
from .vcrm import METHOD_LABELS, METHODS, evaluate_vcrm


REPO_WEB_BASE = "https://github.com/happygrowth33-lgtm/agy_concept_to_gds"

_STAGE_ICON = {
    "done": "DONE",
    "in_progress": "WIP",
    "not_started": "TODO",
    "na": "N/A",
}

_STATUS_BADGE = {
    "verified": "`verified`",
    "ready": "`ready`",
    "in_progress": "`in_progress`",
    "blocked": "`blocked`",
    "planned": "`planned`",
    "completed": "`completed`",
    "passing": "`passing`",
    "pending": "`pending`",
    "failing": "`failing`",
    "waived": "`waived`",
    "verified_sim": "`verified_sim`",
    "verified_rtl": "`verified_rtl`",
    "verified_gds": "`verified_gds`",
    "proposed": "`proposed`",
    "active": "`active`",
    "excluded": "`excluded`",
}

_METHOD_ICON = {
    "pass": "PASS",
    "planned": "PLAN",
    "fail": "FAIL",
    "na": "-",
}


def _bar(pct: float, width: int = 10) -> str:
    filled = int(round(max(0.0, min(100.0, pct)) / 100.0 * width))
    return "`[" + ("#" * filled) + ("-" * (width - filled)) + "]`"


def _cell(val: Any) -> str:
    return str(val).replace("\n", " ").replace("|", "\\|")


def _issue_cell(wi: Dict[str, Any]) -> str:
    num = wi.get("github_issue_number")
    url = wi.get("github_issue_url")
    if num and url:
        return f"[#{num}]({url})"
    return "-"


def _fmt_margin(margin_pct: Any) -> str:
    if margin_pct is None:
        return "-"
    val = float(margin_pct)
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.1f}%"


def render_snapshot(graph: OntologyGraph) -> Dict[str, Any]:
    """Produce a deterministic, fully resolved JSON snapshot of the ontology."""
    rollups = graph.compute_rollups()
    vcrm = evaluate_vcrm(graph)
    sorted_objects = {
        obj_type: sorted(items, key=lambda x: x["id"])
        for obj_type, items in sorted(graph.objects_by_type.items())
    }
    sorted_links = sorted(graph.links, key=lambda x: (x["type"], x["from"], x["to"]))
    return {
        "meta": {
            "ontology_name": graph.schema["ontology_name"],
            "version": graph.schema["version"],
            "methodology": graph.schema["methodology"],
            "repo_url": REPO_WEB_BASE,
        },
        "schema_summary": {
            "object_types": sorted(graph.schema["object_types"].keys()),
            "link_types": sorted(graph.schema["link_types"].keys()),
            "action_types": sorted(graph.schema["action_types"].keys()),
        },
        "live_metrics": dict(sorted(graph.live_metrics.items())),
        "rollups": rollups,
        "vcrm": vcrm,
        "roofline": graph.roofline_data,
        "objects": sorted_objects,
        "links": sorted_links,
    }


def render_spec_catalog_md(graph: OntologyGraph) -> str:
    """Render deterministic Reference Specification Catalog & Extracted Clauses."""
    refs = sorted(graph.objects_by_type.get("ReferenceSpec", []), key=lambda x: x["id"])
    active = [r for r in refs if r["status"] == "active"]
    excluded = [r for r in refs if r["status"] == "excluded"]
    lines: List[str] = []

    lines.append("# OpenHBF-NPU Reference Specification Catalog")
    lines.append("")
    lines.append("> 자동 생성 파일입니다 (`python3 -m ontology.render --out-specs docs/references/SPEC_CATALOG.md`).")
    lines.append("> 원본 데이터: `ontology/data/reference_specs.json` · 다운스트림 연결: [VCRM](../VCRM.md) · [TRACKER](../TRACKER.md)")
    lines.append("")
    lines.append(f"- **Active Specs**: **{len(active)}** (AI Model / Memory / Interconnect / Open PDK)")
    lines.append(f"- **Excluded Audit Specs**: **{len(excluded)}** (오픈소스 RTL→GDS 경로 제외 사유 기록)")
    lines.append("")

    # 1. Active Reference Specs Summary
    lines.append("## 1. Active Reference Specifications")
    lines.append("")
    lines.append("| Spec ID | Category | Authority | Title | Source / Org | Date | Clauses | Downstream Lineage |")
    lines.append("| :--- | :---: | :---: | :--- | :--- | :---: | :---: | :--- |")
    for ref in active:
        downstream = sorted(l["from"] for l in graph.incoming(ref["id"], "derived_from_spec"))
        ds_str = ", ".join(f"`{d}`" for d in downstream) or "-"
        url = ref.get("source_url", "")
        title_cell = f"[{_cell(ref['title'])}]({url})" if url else _cell(ref["title"])
        lines.append(
            f"| `{ref['id']}` | `{ref['category']}` | `{ref['authority']}` | {title_cell} | "
            f"{_cell(ref.get('author_or_org', '-'))} | `{ref['date']}` | {len(ref['extracted_clauses'])} | {ds_str} |"
        )
    lines.append("")

    # 2. Excluded PDK Audit
    lines.append("## 2. Excluded Reference Specifications (Audit Log)")
    lines.append("")
    lines.append("| Spec ID | Title | Date | Excluded Reason | Linked ADR |")
    lines.append("| :--- | :--- | :---: | :--- | :--- |")
    for ref in excluded:
        downstream = sorted(l["from"] for l in graph.incoming(ref["id"], "derived_from_spec"))
        ds_str = ", ".join(f"`{d}`" for d in downstream) or "-"
        lines.append(
            f"| `{ref['id']}` | {_cell(ref['title'])} | `{ref['date']}` | "
            f"{_cell(ref.get('excluded_reason', '-'))} | {ds_str} |"
        )
    lines.append("")

    # 3. Extracted Clauses Detail
    lines.append("## 3. Extracted Normative Clauses & Requirement Lineage")
    lines.append("")
    for ref in active:
        downstream = sorted(l["from"] for l in graph.incoming(ref["id"], "derived_from_spec"))
        reqs = [d for d in downstream if d.startswith("REQ-")]
        ifcs = [d for d in downstream if d.startswith("IFC-")]
        drs = [d for d in downstream if d.startswith(("ADR-", "RISK-"))]
        lines.append(f"### `{ref['id']}` — {ref['title']}")
        lines.append("")
        lines.append(f"- **Authority / Date**: `{ref['authority']}` · `{ref['date']}` · {_cell(ref.get('author_or_org', '-'))}")
        lines.append(f"- **Source URL**: <{ref['source_url']}>")
        lines.append(
            f"- **Derived Objects**: Reqs={', '.join(f'`{x}`' for x in reqs) or '-'} | "
            f"Interfaces={', '.join(f'`{x}`' for x in ifcs) or '-'} | "
            f"ADR/Risk={', '.join(f'`{x}`' for x in drs) or '-'}"
        )
        lines.append("")
        lines.append("| Clause | Extracted Fact / Quantitative Basis |")
        lines.append("| :--- | :--- |")
        for cl in ref["extracted_clauses"]:
            lines.append(f"| **{_cell(cl['clause'])}** | {_cell(cl['fact'])} |")
        lines.append("")

    return "\n".join(lines)


def render_vcrm_md(graph: OntologyGraph) -> str:
    """Render deterministic Verification Cross-Reference Matrix (VCRM)."""
    vcrm = evaluate_vcrm(graph)
    s = vcrm["summary"]
    rows = vcrm["rows"]
    lines: List[str] = []

    lines.append("# OpenHBF-NPU Verification Cross-Reference Matrix (VCRM)")
    lines.append("")
    lines.append("> 자동 생성 파일입니다 (`python3 -m ontology.render --out-vcrm docs/VCRM.md`).")
    lines.append("> 계보(Lineage): [SPEC_CATALOG](references/SPEC_CATALOG.md) → **Requirement Extraction** → **VCRM (A/S/I/T)** → [Roofline Report](reports/m0_roofline_report.md)")
    lines.append("")

    # 1. VCRM Summary
    lines.append("## 1. VCRM Verification Summary")
    lines.append("")
    lines.append("| 지표 | 현황 | 비고 |")
    lines.append("| :--- | :---: | :--- |")
    lines.append(f"| **총 요구사항 (Requirements)** | **{s['total']}** | Spec Coverage **{s['spec_coverage_pct']:.1f}%** ({s['spec_grounded']}/{s['total']}) |")
    lines.append(f"| **M0 정량 검증 (Analysis)** | **{s['passed_m0']} / {s['evaluated_m0']} PASS** | FAIL: `{s['failed_m0']}` · M1-M3 Pending: `{s['pending_m1_m3']}` |")
    for m in METHODS:
        mc = s["by_method"][m]
        lines.append(
            f"| **{m} — {METHOD_LABELS[m]}** | PASS `{mc['pass']}` / PLAN `{mc['planned']}` / FAIL `{mc['fail']}` | N/A `{mc['na']}` |"
        )
    lines.append("")

    # 2. Method Legend
    lines.append("> **A/S/I/T 검증 방식**: `A` Analysis (M0 시뮬레이션/Roofline), `S` Simulation (M1 Verilator Co-Sim), `I` Inspection (M2 OpenROAD/KLayout GDS/DRC), `T` Test/Signoff (M3 역주석 및 릴리스 검증).")
    lines.append("")

    # 3. Full Matrix
    lines.append("## 2. Full Requirement Verification Cross-Reference Matrix")
    lines.append("")
    lines.append("| Req ID | Prio | Source Spec & Clause | Extraction Rationale | Target | Live Measured | Margin | Verdict | A | S | I | T | Gate |")
    lines.append("| :--- | :---: | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
    for r in rows:
        gates = ", ".join(f"`{g}`" for g in r["gates"]) or "-"
        vm = r["verification_methods"]
        v_badge = f"**`{r['verdict']}`**"
        lines.append(
            f"| `{r['id']}` | **{r['priority']}** | `{r['source_spec_id']}`<br/>{_cell(r['source_clause'])} | "
            f"{_cell(r['extraction_rationale'])} | {_cell(r['target'])} | {_cell(r['measured_value'])} | "
            f"{_fmt_margin(r['margin_pct'])} | {v_badge} | "
            f"{_METHOD_ICON[vm['A']]} | {_METHOD_ICON[vm['S']]} | {_METHOD_ICON[vm['I']]} | {_METHOD_ICON[vm['T']]} | {gates} |"
        )
    lines.append("")

    # 4. Roofline Callout
    rs = graph.compute_rollups().get("roofline_summary", {})
    if rs:
        lines.append("## 3. Roofline-Linked Requirements Snapshot")
        lines.append("")
        lines.append("자세한 계층형 다중 티어 Roofline 분석과 Log-Log 차트는 [m0_roofline_report.md](reports/m0_roofline_report.md) 및 [m0_roofline_chart.svg](reports/m0_roofline_chart.svg) 를 참조하세요.")
        lines.append("")
        lines.append("| Requirement | 핵심 Roofline 근거 | 실측값 |")
        lines.append("| :--- | :--- | :--- |")
        lines.append(f"| `REQ-ROOF-001` | MSA2 Sparse Attention Core (G=128) vs HBM4 FP8 Ridge (382.35) | **`{rs['m4_msa2_core_oi']:.2f}` FLOP/B** (GLM `{rs['glm_mla_core_oi']:.2f}` 대비 **{rs['m4_vs_glm_oi_ratio']:.2f}×**) |")
        lines.append(f"| `REQ-ROOF-002` | MoE FP4 Prefill 32K vs G3 FP4 Ridge (216.67) & Decode vs NVMe | Prefill OI **`{rs['m4_moe_prefill_oi']:.2f}`**, Decode B=32 `{rs['m4_moe_b32_g3_tflops']:.1f}` vs `{rs['m4_moe_b32_nvme_tflops']:.2f}` TFLOPS (**{rs['m4_moe_b32_vs_nvme_x']:.1f}×**) |")
        lines.append(f"| `REQ-ROOF-003` | SFU Softmax Ratio (MSA2 Eq.13) | **`{rs['m4_sfu_flops_per_exp']:.0f}` FLOP/exp** |")
        lines.append(f"| `RISK-001` | `MSA2_QKV_O_Proj` Decode B=1 (HBM4 BW 병목) | **`{rs['m4_qkv_b1_tflops']:.1f}` TFLOPS** (피크 대비 `{rs['m4_qkv_b1_pct_peak']:.1f}%`) |")
        lines.append("")

    return "\n".join(lines)


def render_tracker_md(graph: OntologyGraph) -> str:
    """Render deterministic Palantir-style operational tracker Markdown board."""
    rollups = graph.compute_rollups()
    vcrm = evaluate_vcrm(graph)
    vs = vcrm["summary"]
    vcrm_by_id = {r["id"]: r for r in vcrm["rows"]}
    m = graph.live_metrics
    rs = rollups.get("roofline_summary", {})
    n_types = len(graph.schema["object_types"])
    n_links = len(graph.schema["link_types"])
    n_actions = len(graph.schema["action_types"])
    lines: List[str] = []

    lines.append("# OpenHBF-NPU Concept-to-GDS Ontology Progress Board")
    lines.append("")
    lines.append("> 자동 생성 파일입니다 (`python3 -m ontology.render`). 직접 수정하지 말고 `ontology/data/*.json` 또는 Kinetic Action (`ontology.engine --action`) 을 통해 갱신하세요.")
    lines.append("> 연계 뷰: [Reference Spec Catalog](references/SPEC_CATALOG.md) · [Verification Cross-Reference Matrix (VCRM)](VCRM.md) · [Roofline Report](reports/m0_roofline_report.md) ([SVG](reports/m0_roofline_chart.svg))")
    lines.append("")

    # 1. KPI Summary
    lines.append("## 1. Program KPI Summary")
    lines.append("")
    lines.append("| 지표 | 현황 | 비고 |")
    lines.append("| :--- | :---: | :--- |")
    lines.append(
        f"| **전체 진척도 (WorkItems)** | **{rollups['overall_work_items_verified']} / {rollups['overall_work_items_total']} ({rollups['overall_completion_pct']:.1f}%)** | {_bar(rollups['overall_completion_pct'])} |"
    )
    lines.append(
        f"| **참조 스펙 (ReferenceSpecs)** | **{rollups['reference_specs_active']} active / {rollups['reference_specs_excluded']} excluded** | [SPEC_CATALOG.md](references/SPEC_CATALOG.md) |"
    )
    lines.append(
        f"| **요구사항 / VCRM (M0)** | **{vs['passed_m0']} / {vs['evaluated_m0']} PASS** ({rollups['requirements_total']} total, {vs['pending_m1_m3']} pending) | Spec Coverage **{vs['spec_coverage_pct']:.1f}%** · [VCRM.md](VCRM.md) |"
    )
    lines.append(
        f"| **검증 게이트 (Gates)** | **{rollups['gates_passing']} / {rollups['gates_total']}** | CI 자동 검증 연동 |"
    )
    sev_str = ", ".join(f"{k}:{v}" for k, v in rollups["open_risks_by_severity"].items()) or "none"
    lines.append(f"| **활성 리스크 / ADR** | **{rollups['open_risks_total']} open** ({sev_str}) / {rollups['adrs_accepted']} ADRs | `decisions_risks.json` |")
    lines.append(f"| **Ontology 그래프 규모** | **{rollups['total_objects']} Objects / {rollups['total_links']} Links** | {n_types} Types · {n_links} Link Types · {n_actions} Actions |")
    lines.append(f"| **즉시 착수 가능 (Ready Queue)** | **{len(rollups['ready_queue'])} items** | {', '.join(f'`{r['id']}`' for r in rollups['ready_queue']) or 'none'} |")
    if m:
        lines.append(
            f"| **Live M0 기준치 (MiniMax-M4)** | **{m['minimax_m4_total_params_t']:.3f}T / {m['minimax_m4_active_params_b']:.2f}B** | "
            f"G2 b32 `{m['g2_b32_tps']} tok/s` · Stall `{m['g2_b32_kv_stall_ms']} ms` · pSLC `{m['pslc_lifetime_years']} yrs` · NPU `{m['npu_g3_mm2']} mm2` |"
        )
    if rs:
        lines.append(
            f"| **Roofline 핵심 지표** | **MSA2 OI `{rs['m4_msa2_core_oi']:.2f}`** ({rs['m4_vs_glm_oi_ratio']:.2f}× GLM) | "
            f"MoE Prefill 32K OI `{rs['m4_moe_prefill_oi']:.1f}` · SFU `{rs['m4_sfu_flops_per_exp']:.0f} FLOP/exp` · [Roofline](reports/m0_roofline_report.md) |"
        )
    lines.append("")

    # 2. Metamodel & Dependency DAG
    lines.append("## 2. Palantir-Style Ontology Metamodel & Critical Path DAG")
    lines.append("")
    lines.append("```mermaid")
    lines.append("flowchart LR")
    lines.append('    REF["ReferenceSpec<br/>(REF-*)"]')
    lines.append('    MS["ProgramMilestone<br/>(MS-M0..M3)"]')
    lines.append('    WI["WorkItem<br/>(WI-*)"]')
    lines.append('    REQ["Requirement<br/>(REQ-*)"]')
    lines.append('    GATE["VerificationGate<br/>(GATE-*)"]')
    lines.append('    CHIP["Chiplet<br/>(CHIP-*)"]')
    lines.append('    BLK["HardwareBlock<br/>(BLK-*)"]')
    lines.append('    IFC["InterfaceContract<br/>(IFC-*)"]')
    lines.append('    ART["Artifact<br/>(ART-*)"]')
    lines.append('    DR["DecisionOrRisk<br/>(ADR/RISK-*)"]')
    lines.append("    REQ -->|derived_from| REF")
    lines.append("    IFC -->|derived_from| REF")
    lines.append("    DR -->|derived_from| REF")
    lines.append("    WI -->|belongs_to| MS")
    lines.append("    WI -->|implements| REQ")
    lines.append("    WI -->|targets| CHIP")
    lines.append("    WI -->|targets| BLK")
    lines.append("    WI -->|produces| ART")
    lines.append("    WI -->|verified_by| GATE")
    lines.append("    REQ -->|verified_by| GATE")
    lines.append("    BLK -->|part_of| CHIP")
    lines.append("    CHIP -->|connects_via| IFC")
    lines.append("    BLK -->|governed_by| IFC")
    lines.append("    DR -->|impacts| CHIP")
    lines.append("    DR -->|impacts| REQ")
    lines.append("```")
    lines.append("")
    lines.append("### M1-M3 WorkItem Dependency DAG")
    lines.append("")
    lines.append("```mermaid")
    lines.append("flowchart TD")
    cp_set = set(rollups["critical_path"])
    for wi in sorted(graph.objects_by_type["WorkItem"], key=lambda x: x["id"]):
        if wi["milestone_id"] == "MS-M0":
            continue
        label = f"{wi['id']} [{wi['status']}]"
        if wi["id"] in cp_set:
            lines.append(f'    {wi["id"].replace("-", "_")}["**{label}**"]')
        else:
            lines.append(f'    {wi["id"].replace("-", "_")}["{label}"]')
    for lnk in sorted(graph.links, key=lambda x: (x["from"], x["to"])):
        if lnk["type"] != "depends_on":
            continue
        if not lnk["from"].startswith("WI-") or not lnk["to"].startswith("WI-"):
            continue
        if lnk["to"].startswith("WI-M0-"):
            continue
        lines.append(f"    {lnk['to'].replace('-', '_')} --> {lnk['from'].replace('-', '_')}")
    lines.append("```")
    lines.append("")

    # 3. Milestone Progress
    lines.append("## 3. Milestone Progress (M0 -> M3)")
    lines.append("")
    lines.append("| Milestone | 상태 | 진척도 | 진행 막대 | Verified / Ready / WIP / Planned | GitHub Milestone |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: |")
    for mp in rollups["milestone_progress"]:
        gh_ms = (
            f"[#{mp['github_milestone_number']}]({REPO_WEB_BASE}/milestone/{mp['github_milestone_number']})"
            if mp.get("github_milestone_number")
            else "-"
        )
        lines.append(
            f"| **{mp['title']}** | {_STATUS_BADGE.get(mp['status'], mp['status'])} | {mp['completion_pct']:.1f}% | "
            f"{_bar(mp['completion_pct'])} | {mp['verified']} / {mp['ready']} / {mp['in_progress']} / {mp['planned']} | {gh_ms} |"
        )
    lines.append("")

    # 4. Ready Queue & Critical Path
    lines.append("## 4. Next Up: Ready-to-Execute Queue & Critical Path")
    lines.append("")
    cp_text = " -> ".join(f"`{cid}`" for cid in rollups["critical_path"]) if rollups["critical_path"] else "none"
    lines.append(f"- **Critical Path ({len(rollups['critical_path'])} steps)**: {cp_text}")
    lines.append("")
    lines.append("| WorkItem | Priority | Milestone | Domain | Title | Dependencies | GitHub |")
    lines.append("| :--- | :---: | :---: | :---: | :--- | :--- | :---: |")
    for rq in rollups["ready_queue"]:
        deps = ", ".join(f"`{d}`" for d in rq["dependencies"]) or "-"
        lines.append(
            f"| `{rq['id']}` | **{rq['priority']}** | `{rq['milestone_id']}` | `{rq['owner_domain']}` | "
            f"{rq['title']} | {deps} | {_issue_cell(rq)} |"
        )
    lines.append("")

    # 5. Full WorkItem Register
    lines.append("## 5. Full WorkItem Register")
    lines.append("")
    for ms in sorted(graph.objects_by_type["ProgramMilestone"], key=lambda x: x["id"]):
        ms_wis = sorted(
            [w for w in graph.objects_by_type["WorkItem"] if w["milestone_id"] == ms["id"]],
            key=lambda x: x["id"],
        )
        lines.append(f"### {ms['title']}")
        lines.append("")
        lines.append("| ID | Prio | Status | Title | Reqs | Gates | Deps | GitHub |")
        lines.append("| :--- | :---: | :---: | :--- | :--- | :--- | :--- | :---: |")
        for wi in ms_wis:
            reqs = ", ".join(sorted(l["to"] for l in graph.outgoing(wi["id"], "implements_requirement"))) or "-"
            gates = ", ".join(sorted(l["to"] for l in graph.outgoing(wi["id"], "verified_by_gate"))) or "-"
            deps = ", ".join(sorted(l["to"] for l in graph.outgoing(wi["id"], "depends_on"))) or "-"
            lines.append(
                f"| `{wi['id']}` | {wi['priority']} | {_STATUS_BADGE.get(wi['status'], wi['status'])} | "
                f"{wi['title']} | `{reqs}` | `{gates}` | `{deps}` | {_issue_cell(wi)} |"
            )
        lines.append("")

    # 6. Chiplet & HardwareBlock 6-Stage Readiness Matrix
    lines.append("## 6. Chiplet & HardwareBlock 6-Stage Readiness Matrix")
    lines.append("")
    lines.append("| Chiplet | Block ID | Block Name | Spec | RTL | Verif | ASAP7 7nm | GT2N 2nm | Signoff |")
    lines.append("| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    for blk in sorted(graph.objects_by_type["HardwareBlock"], key=lambda x: (x["chiplet_id"], x["id"])):
        cols = " | ".join(_STAGE_ICON[blk[st]] for st in STAGES)
        lines.append(f"| `{blk['chiplet_id']}` | `{blk['id']}` | {blk['title']} | {cols} |")
    lines.append("")

    # 7. Requirement Traceability Matrix (RTM)
    lines.append("## 7. Requirement Traceability Matrix (RTM — Full VCRM: [docs/VCRM.md](VCRM.md))")
    lines.append("")
    lines.append("| Req ID | Source Spec | Category | Verdict (Margin) | Target | Live M0 Measured | Implementing | Gate |")
    lines.append("| :--- | :--- | :---: | :---: | :--- | :--- | :--- | :--- |")
    for req in sorted(graph.objects_by_type["Requirement"], key=lambda x: x["id"]):
        impl = ", ".join(sorted(l["from"] for l in graph.incoming(req["id"], "implements_requirement"))) or "-"
        gates = ", ".join(sorted(l["to"] for l in graph.outgoing(req["id"], "verified_by_gate"))) or "-"
        meas = req.get("measured_value") or "-"
        vr = vcrm_by_id[req["id"]]
        vm_str = f"`{vr['verdict']}` ({_fmt_margin(vr['margin_pct'])})"
        lines.append(
            f"| `{req['id']}` | `{req['source_spec_id']}` | {req['category']} | {vm_str} | "
            f"{_cell(req['target'])} | {_cell(meas)} | `{impl}` | `{gates}` |"
        )
    lines.append("")

    # 8. Decisions & Risks
    lines.append("## 8. Architecture Decisions (ADR) & Active Risks")
    lines.append("")
    lines.append("| ID | Kind | Status | Severity | Title | Impacted | Rationale / Mitigation |")
    lines.append("| :--- | :---: | :---: | :---: | :--- | :--- | :--- |")
    for dr in sorted(graph.objects_by_type["DecisionOrRisk"], key=lambda x: x["id"]):
        imp = ", ".join(sorted(l["to"] for l in graph.outgoing(dr["id"], "impacts_object"))) or "-"
        lines.append(
            f"| `{dr['id']}` | {dr['kind']} | `{dr['status']}` | **{dr['severity']}** | "
            f"{dr['title']} | `{imp}` | {_cell(dr['mitigation_or_rationale'])} |"
        )
    lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render deterministic ontology views")
    parser.add_argument("--out-md", type=str, default=str(DEFAULT_REPO_ROOT / "docs/TRACKER.md"))
    parser.add_argument("--out-specs", type=str, default=str(DEFAULT_REPO_ROOT / "docs/references/SPEC_CATALOG.md"))
    parser.add_argument("--out-vcrm", type=str, default=str(DEFAULT_REPO_ROOT / "docs/VCRM.md"))
    parser.add_argument("--out-snapshot", type=str, default=str(DEFAULT_REPO_ROOT / "ontology/snapshot.json"))
    args = parser.parse_args()

    graph = OntologyGraph.load()
    if args.out_md:
        out_md = Path(args.out_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(render_tracker_md(graph), encoding="utf-8")
    if args.out_specs:
        out_specs = Path(args.out_specs)
        out_specs.parent.mkdir(parents=True, exist_ok=True)
        out_specs.write_text(render_spec_catalog_md(graph), encoding="utf-8")
    if args.out_vcrm:
        out_vcrm = Path(args.out_vcrm)
        out_vcrm.parent.mkdir(parents=True, exist_ok=True)
        out_vcrm.write_text(render_vcrm_md(graph), encoding="utf-8")
    if args.out_snapshot:
        out_snap = Path(args.out_snapshot)
        out_snap.parent.mkdir(parents=True, exist_ok=True)
        out_snap.write_text(
            json.dumps(render_snapshot(graph), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
