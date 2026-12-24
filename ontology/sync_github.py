"""Idempotent GitHub Milestones, Labels, and Issues sync driven by the Ontology."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from .engine import DEFAULT_REPO_ROOT, OntologyGraph


REPO_SLUG = "happygrowth33-lgtm/agy_concept_to_gds"

LABELS: List[tuple[str, str, str]] = [
    ("ontology", "1D76DB", "Synced from OpenHBF-NPU Palantir-style Ontology"),
    ("priority:P0", "B60205", "Critical path / release blocker"),
    ("priority:P1", "D93F0B", "High priority task"),
    ("priority:P2", "FBCA04", "Normal priority task"),
    ("chiplet:npu-2nm", "5319E7", "2nm GT2N NPU Compute Chiplet"),
    ("chiplet:hbf-7nm", "0E8A16", "7nm ASAP7 HBF Base Logic Die / 16-Hi NAND"),
    ("chiplet:interposer", "006B75", "2.5D Silicon Interposer / SiP Package"),
    ("phase:M1", "C2E0C6", "Milestone 1: SV RTL & Verilator Co-Sim"),
    ("phase:M2", "BFDADC", "Milestone 2: Multi-PDK OpenROAD GDSII"),
    ("phase:M3", "D4C5F9", "Milestone 3: Signoff & Release"),
]


def _run_gh(args: List[str]) -> str:
    proc = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout.strip()


def _chiplet_labels(graph: OntologyGraph, wi_id: str) -> List[str]:
    lbls = []
    targets = {l["to"] for l in graph.outgoing(wi_id, "targets_chiplet")}
    if "CHIP-NPU-2NM" in targets:
        lbls.append("chiplet:npu-2nm")
    if "CHIP-HBF-BASE-7NM" in targets or "CHIP-HBF-NAND-16HI" in targets:
        lbls.append("chiplet:hbf-7nm")
    if "CHIP-INTERPOSER-2P5D" in targets:
        lbls.append("chiplet:interposer")
    return sorted(lbls)


def _issue_body(graph: OntologyGraph, wi: Dict[str, Any]) -> str:
    reqs = sorted(l["to"] for l in graph.outgoing(wi["id"], "implements_requirement"))
    gates = sorted(l["to"] for l in graph.outgoing(wi["id"], "verified_by_gate"))
    deps = sorted(l["to"] for l in graph.outgoing(wi["id"], "depends_on"))
    chips = sorted(l["to"] for l in graph.outgoing(wi["id"], "targets_chiplet"))
    blocks = sorted(l["to"] for l in graph.outgoing(wi["id"], "targets_block"))
    arts = sorted(graph.get(l["to"])[1]["repo_path"] for l in graph.outgoing(wi["id"], "produces_artifact"))

    lines = [
        "<!-- Managed by ontology/sync_github.py — source of truth: ontology/data/work_items.json -->",
        "",
        "### Ontology Metadata",
        f"- **Object ID**: `{wi['id']}`",
        f"- **Milestone**: `{wi['milestone_id']}`",
        f"- **Priority**: `{wi['priority']}` | **Ontology Status**: `{wi['status']}` | **Domain**: `{wi['owner_domain']}`",
        f"- **Target Chiplets**: {', '.join(f'`{c}`' for c in chips) or '-'}",
        f"- **Target Blocks**: {', '.join(f'`{b}`' for b in blocks) or '-'}",
        f"- **Linked Requirements**: {', '.join(f'`{r}`' for r in reqs) or '-'}",
        f"- **Dependencies**: {', '.join(f'`{d}`' for d in deps) or '-'}",
        f"- **Verification Gate**: {', '.join(f'`{g}`' for g in gates) or '-'}",
        f"- **Expected Artifacts**: {', '.join(f'`{a}`' for a in arts) or '-'}",
        "",
        "### Acceptance Criteria",
        wi["acceptance_criteria"],
        "",
        "---",
        "Tracked in [`docs/TRACKER.md`](https://github.com/happygrowth33-lgtm/agy_concept_to_gds/blob/main/docs/TRACKER.md).",
    ]
    return "\n".join(lines)


def sync(repo: str = REPO_SLUG, apply: bool = False) -> Dict[str, Any]:
    graph = OntologyGraph.load(DEFAULT_REPO_ROOT)
    actions: List[str] = []

    # 1. Labels
    if apply:
        for name, color, desc in LABELS:
            _run_gh(["label", "create", name, "--repo", repo, "--color", color, "--description", desc, "--force"])
            actions.append(f"label:{name}")
    else:
        for name, _, _ in LABELS:
            actions.append(f"[dry-run] label:{name}")

    # 2. Milestones
    existing_ms_raw = _run_gh(["api", f"repos/{repo}/milestones?state=all&per_page=100"])
    existing_ms = {m["title"]: m for m in json.loads(existing_ms_raw or "[]")}
    ms_num_by_id: Dict[str, int] = {}
    ms_title_by_id: Dict[str, str] = {}

    for ms in sorted(graph.objects_by_type["ProgramMilestone"], key=lambda x: x["id"]):
        title = ms["title"]
        ms_title_by_id[ms["id"]] = title
        desired_state = "closed" if ms["status"] == "completed" else "open"
        if title in existing_ms:
            num = int(existing_ms[title]["number"])
            ms_num_by_id[ms["id"]] = num
            if existing_ms[title]["state"] != desired_state:
                if apply:
                    _run_gh(["api", f"repos/{repo}/milestones/{num}", "-X", "PATCH", "-f", f"state={desired_state}"])
                    actions.append(f"milestone:update:{ms['id']}->{num}({desired_state})")
                else:
                    actions.append(f"[dry-run] milestone:update:{ms['id']}->{num}({desired_state})")
            else:
                actions.append(f"milestone:exists:{ms['id']}->{num}({desired_state})")
        else:
            if apply:
                created = json.loads(
                    _run_gh(
                        [
                            "api",
                            f"repos/{repo}/milestones",
                            "-X",
                            "POST",
                            "-f",
                            f"title={title}",
                            "-f",
                            f"description={ms['objective']}",
                            "-f",
                            f"state={desired_state}",
                        ]
                    )
                )
                num = int(created["number"])
                ms_num_by_id[ms["id"]] = num
                actions.append(f"milestone:create:{ms['id']}->{num}({desired_state})")
            else:
                actions.append(f"[dry-run] milestone:create:{ms['id']}({desired_state})")

        if apply and ms["id"] in ms_num_by_id:
            ms["github_milestone_number"] = ms_num_by_id[ms["id"]]

    # 3. Issues for M1-M3 WorkItems
    existing_issues_raw = _run_gh(
        ["issue", "list", "--repo", repo, "--state", "all", "--limit", "200", "--json", "number,title,url,state"]
    )
    existing_by_wi: Dict[str, Dict[str, Any]] = {}
    pat = re.compile(r"^\[(WI-[A-Z0-9-]+)\]")
    for iss in json.loads(existing_issues_raw or "[]"):
        m = pat.match(iss["title"])
        if m:
            existing_by_wi[m.group(1)] = iss

    for wi in sorted(graph.objects_by_type["WorkItem"], key=lambda x: x["id"]):
        if wi["milestone_id"] == "MS-M0":
            continue
        wi_id = wi["id"]
        issue_title = f"[{wi_id}] {wi['title']}"
        body = _issue_body(graph, wi)
        phase = wi["milestone_id"].replace("MS-", "")
        labels = ["ontology", f"priority:{wi['priority']}", f"phase:{phase}", *_chiplet_labels(graph, wi_id)]
        ms_title = ms_title_by_id[wi["milestone_id"]]

        if wi_id in existing_by_wi:
            iss = existing_by_wi[wi_id]
            num = int(iss["number"])
            wi["github_issue_number"] = num
            wi["github_issue_url"] = iss["url"]
            if apply and wi["status"] in ("verified", "ready"):
                _run_gh(["issue", "edit", str(num), "--repo", repo, "--body", body])
                actions.append(f"issue:edit:{wi_id}->#{num}({wi['status']})")
            if apply and wi["status"] == "verified" and str(iss.get("state", "")).upper() == "OPEN":
                _run_gh(
                    [
                        "issue",
                        "close",
                        str(num),
                        "--repo",
                        repo,
                        "--comment",
                        f"Verified via OpenHBF-NPU Ontology & automated verification gates (`{wi_id}`).",
                    ]
                )
                actions.append(f"issue:close:{wi_id}->#{num}")
            else:
                actions.append(f"issue:exists:{wi_id}->#{num}({iss.get('state', 'unknown')})")
        else:
            if apply:
                url = _run_gh(
                    [
                        "issue",
                        "create",
                        "--repo",
                        repo,
                        "--title",
                        issue_title,
                        "--body",
                        body,
                        "--milestone",
                        ms_title,
                        "--label",
                        ",".join(labels),
                    ]
                )
                mnum = re.search(r"/issues/(\d+)$", url)
                num = int(mnum.group(1)) if mnum else None
                wi["github_issue_number"] = num
                wi["github_issue_url"] = url
                actions.append(f"issue:create:{wi_id}->#{num}")
            else:
                actions.append(f"[dry-run] issue:create:{wi_id} [{ms_title}] labels={labels}")

    if apply:
        graph._save_object_type("ProgramMilestone")
        graph._save_object_type("WorkItem")

    return {"repo": repo, "apply": apply, "actions": actions}


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync OpenHBF-NPU ontology to GitHub Milestones & Issues")
    parser.add_argument("--repo", type=str, default=REPO_SLUG)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Print planned changes without writing")
    mode.add_argument("--apply", action="store_true", help="Create/update GitHub milestones, labels, and issues")
    args = parser.parse_args()

    result = sync(repo=args.repo, apply=bool(args.apply))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
