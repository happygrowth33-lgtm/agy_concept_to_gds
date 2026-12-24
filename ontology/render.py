"""Deterministic renderer generating docs/TRACKER.md and ontology/snapshot.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from .engine import DEFAULT_REPO_ROOT, OntologyGraph, STAGES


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
}


def _bar(pct: float, width: int = 10) -> str:
    filled = int(round(max(0.0, min(100.0, pct)) / 100.0 * width))
    return "`[" + ("#" * filled) + ("-" * (width - filled)) + "]`"


def _issue_cell(wi: Dict[str, Any]) -> str:
    num = wi.get("github_issue_number")
    url = wi.get("github_issue_url")
    if num and url:
        return f"[#{num}]({url})"
    return "-"


def render_snapshot(graph: OntologyGraph) -> Dict[str, Any]:
    """Produce a deterministic, fully resolved JSON snapshot of the ontology."""
    rollups = graph.compute_rollups()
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
        "objects": sorted_objects,
        "links": sorted_links,
    }


def render_tracker_md(graph: OntologyGraph) -> str:
    """Render deterministic Palantir-style operational tracker Markdown board."""
    rollups = graph.compute_rollups()
    m = graph.live_metrics
    lines: List[str] = []

    lines.append("# OpenHBF-NPU Concept-to-GDS Ontology Progress Board")
    lines.append("")
    lines.append("> 자동 생성 파일입니다 (`python3 -m ontology.render --out-md docs/TRACKER.md --out-snapshot ontology/snapshot.json`).")
    lines.append("> 직접 수정하지 말고 `ontology/data/*.json` 또는 Kinetic Action (`ontology.engine --action`) 을 통해 갱신하세요.")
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
        f"| **요구사항 검증 (Requirements)** | **{rollups['requirements_verified']} / {rollups['requirements_total']}** | M0 정량 지표 live-bind |"
    )
    lines.append(
        f"| **검증 게이트 (Gates)** | **{rollups['gates_passing']} / {rollups['gates_total']}** | CI 자동 검증 연동 |"
    )
    sev_str = ", ".join(f"{k}:{v}" for k, v in rollups["open_risks_by_severity"].items()) or "none"
    lines.append(f"| **활성 리스크 / ADR** | **{rollups['open_risks_total']} open** ({sev_str}) / {rollups['adrs_accepted']} ADRs | `decisions_risks.json` |")
    lines.append(f"| **Ontology 그래프 규모** | **{rollups['total_objects']} Objects / {rollups['total_links']} Links** | 9 Types · 11 Link Types · 4 Actions |")
    lines.append(f"| **즉시 착수 가능 (Ready Queue)** | **{len(rollups['ready_queue'])} items** | {', '.join(f'`{r['id']}`' for r in rollups['ready_queue']) or 'none'} |")
    if m:
        lines.append(
            f"| **Live M0 기준치 (MiniMax-M4)** | **{m['minimax_m4_total_params_t']:.3f}T / {m['minimax_m4_active_params_b']:.2f}B** | "
            f"G2 b32 `{m['g2_b32_tps']} tok/s` · Stall `{m['g2_b32_kv_stall_ms']} ms` · pSLC `{m['pslc_lifetime_years']} yrs` · NPU `{m['npu_g3_mm2']} mm2` |"
        )
    lines.append("")

    # 2. Metamodel & Dependency DAG
    lines.append("## 2. Palantir-Style Ontology Metamodel & Critical Path DAG")
    lines.append("")
    lines.append("```mermaid")
    lines.append("flowchart LR")
    lines.append('    MS["ProgramMilestone<br/>(MS-M0..M3)"]')
    lines.append('    WI["WorkItem<br/>(WI-*)"]')
    lines.append('    REQ["Requirement<br/>(REQ-*)"]')
    lines.append('    GATE["VerificationGate<br/>(GATE-*)"]')
    lines.append('    CHIP["Chiplet<br/>(CHIP-*)"]')
    lines.append('    BLK["HardwareBlock<br/>(BLK-*)"]')
    lines.append('    IFC["InterfaceContract<br/>(IFC-*)"]')
    lines.append('    ART["Artifact<br/>(ART-*)"]')
    lines.append('    DR["DecisionOrRisk<br/>(ADR/RISK-*)"]')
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
        # Draw arrow from prerequisite -> dependent for execution flow reading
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
    lines.append("## 7. Requirement Traceability Matrix (RTM)")
    lines.append("")
    lines.append("| Req ID | Category | Status | Target | Live M0 Measured | Implementing | Verification Gate |")
    lines.append("| :--- | :---: | :---: | :--- | :--- | :--- | :--- |")
    for req in sorted(graph.objects_by_type["Requirement"], key=lambda x: x["id"]):
        impl = ", ".join(sorted(l["from"] for l in graph.incoming(req["id"], "implements_requirement"))) or "-"
        gates = ", ".join(sorted(l["to"] for l in graph.outgoing(req["id"], "verified_by_gate"))) or "-"
        meas = req.get("measured_value") or "-"
        lines.append(
            f"| `{req['id']}` | {req['category']} | {_STATUS_BADGE.get(req['status'], req['status'])} | "
            f"{req['target']} | {meas} | `{impl}` | `{gates}` |"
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
            f"{dr['title']} | `{imp}` | {dr['mitigation_or_rationale']} |"
        )
    lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render deterministic ontology views")
    parser.add_argument("--out-md", type=str, default=str(DEFAULT_REPO_ROOT / "docs/TRACKER.md"))
    parser.add_argument("--out-snapshot", type=str, default=str(DEFAULT_REPO_ROOT / "ontology/snapshot.json"))
    args = parser.parse_args()

    graph = OntologyGraph.load()
    if args.out_md:
        out_md = Path(args.out_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(render_tracker_md(graph), encoding="utf-8")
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
