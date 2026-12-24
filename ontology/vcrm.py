"""Verification Cross-Reference Matrix (VCRM) evaluator for OpenHBF-NPU ontology."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from .engine import OntologyGraph

METHODS = ("A", "S", "I", "T")
METHOD_LABELS = {
    "A": "Analysis (M0)",
    "S": "Sim/Co-Sim (M1)",
    "I": "Inspection/GDS (M2)",
    "T": "Test/Signoff (M3)",
}

_ALSO_CHECK_RANGES: Dict[str, Tuple[float, float]] = {
    "minimax_m4_total_params_t": (2.68, 2.78),
    "minimax_m4_active_params_b": (64.0, 68.0),
}


def _evaluate_rule(
    rule: Optional[Dict[str, Any]],
    live_metrics: Dict[str, Any],
) -> Tuple[str, Optional[float], Optional[Any], str]:
    """Evaluate a Requirement verifiable_rule against live_metrics.

    Returns:
        (verdict, margin_pct, observed_value, detail)
        where verdict in {"PASS", "FAIL", "PENDING"}.
    """
    if not rule or not live_metrics:
        return ("PENDING", None, None, "Pending M1-M3 evidence")

    metric_name = rule.get("metric")
    op = rule.get("op")
    if not metric_name or metric_name not in live_metrics:
        return ("PENDING", None, None, f"Metric '{metric_name}' unavailable")

    val = live_metrics[metric_name]
    if val is None:
        return ("PENDING", None, None, f"Metric '{metric_name}' is null")

    if op == "bool_true":
        passed = val is True
        return (
            "PASS" if passed else "FAIL",
            100.0 if passed else -100.0,
            val,
            f"{metric_name}={val}",
        )

    if op == ">=":
        thr = float(rule["threshold"])
        fval = float(val)
        passed = fval >= thr
        margin_pct = round(((fval - thr) / abs(thr)) * 100.0, 2) if thr != 0 else (0.0 if passed else -100.0)
        return ("PASS" if passed else "FAIL", margin_pct, val, f"{fval:g} >= {thr:g}")

    if op == "<=":
        thr = float(rule["threshold"])
        fval = float(val)
        passed = fval <= thr
        margin_pct = round(((thr - fval) / abs(thr)) * 100.0, 2) if thr != 0 else (0.0 if passed else -100.0)
        return ("PASS" if passed else "FAIL", margin_pct, val, f"{fval:g} <= {thr:g}")

    if op == "==":
        thr = float(rule["threshold"])
        fval = float(val)
        passed = fval == thr
        margin_pct = 0.0 if passed else round(-abs(fval - thr) / max(abs(thr), 1e-9) * 100.0, 2)
        detail = f"{fval:g} == {thr:g}"
        also_key = rule.get("also_check")
        if also_key and also_key in _ALSO_CHECK_RANGES and also_key in live_metrics:
            lo, hi = _ALSO_CHECK_RANGES[also_key]
            aval = float(live_metrics[also_key])
            mid = (lo + hi) / 2.0
            a_ok = lo <= aval <= hi
            a_margin = round((min(aval - lo, hi - aval) / abs(mid)) * 100.0, 2)
            detail += f"; {also_key}={aval:g} in [{lo:g}, {hi:g}]"
            if not a_ok:
                passed = False
                margin_pct = min(margin_pct, a_margin)
            elif passed:
                margin_pct = a_margin
        return ("PASS" if passed else "FAIL", margin_pct, val, detail)

    if op == "range":
        lo = float(rule["low"])
        hi = float(rule["high"])
        fval = float(val)
        mid = (lo + hi) / 2.0 if (lo + hi) != 0 else 1.0
        passed = lo <= fval <= hi
        margin_pct = round((min(fval - lo, hi - fval) / abs(mid)) * 100.0, 2)
        return ("PASS" if passed else "FAIL", margin_pct, val, f"{fval:g} in [{lo:g}, {hi:g}]")

    raise ValueError(f"Unsupported VCRM rule operator: {op!r}")


def evaluate_vcrm(graph: "OntologyGraph") -> Dict[str, Any]:
    """Evaluate the full Verification Cross-Reference Matrix (VCRM)."""
    reqs = sorted(graph.objects_by_type.get("Requirement", []), key=lambda x: x["id"])
    rows: List[Dict[str, Any]] = []

    passed_m0 = 0
    failed_m0 = 0
    pending_m1_m3 = 0
    spec_grounded = 0
    by_method: Dict[str, Dict[str, int]] = {
        m: {"pass": 0, "planned": 0, "fail": 0, "na": 0} for m in METHODS
    }

    for req in reqs:
        rid = req["id"]
        rule = req.get("verifiable_rule")
        verdict, margin_pct, observed_raw, rule_detail = _evaluate_rule(rule, graph.live_metrics)

        if verdict == "PASS":
            passed_m0 += 1
        elif verdict == "FAIL":
            failed_m0 += 1
        else:
            pending_m1_m3 += 1

        spec_links = sorted(lnk["to"] for lnk in graph.outgoing(rid, "derived_from_spec"))
        if req.get("source_spec_id") in spec_links:
            src_type, src_obj = graph.get(req["source_spec_id"]) if req["source_spec_id"] in graph.object_index else (None, {})
            if src_type == "ReferenceSpec" and src_obj.get("status") == "active":
                spec_grounded += 1

        vm = req.get("verification_methods", {})
        method_status: Dict[str, str] = {}
        for m in METHODS:
            st = vm.get(m, "na")
            if st == "pass" and verdict == "FAIL":
                st = "fail"
            method_status[m] = st
            by_method[m][st] = by_method[m].get(st, 0) + 1

        gates = sorted(lnk["to"] for lnk in graph.outgoing(rid, "verified_by_gate"))
        impls = sorted(lnk["from"] for lnk in graph.incoming(rid, "implements_requirement"))

        rows.append(
            {
                "id": rid,
                "title": req["title"],
                "category": req["category"],
                "priority": req["priority"],
                "status": req["status"],
                "source_spec_id": req["source_spec_id"],
                "source_clause": req["source_clause"],
                "extraction_rationale": req["extraction_rationale"],
                "spec_links": spec_links,
                "target": req["target"],
                "unit": req["unit"],
                "measured_value": req.get("measured_value") or "-",
                "observed_raw": observed_raw,
                "rule": rule,
                "rule_detail": rule_detail,
                "margin_pct": margin_pct,
                "verdict": verdict,
                "verification_methods": method_status,
                "gates": gates,
                "implementing": impls,
            }
        )

    total = len(reqs)
    summary = {
        "total": total,
        "evaluated_m0": passed_m0 + failed_m0,
        "passed_m0": passed_m0,
        "failed_m0": failed_m0,
        "pending_m1_m3": pending_m1_m3,
        "spec_grounded": spec_grounded,
        "spec_coverage_pct": round((spec_grounded / total * 100.0) if total else 0.0, 1),
        "by_method": by_method,
    }
    return {"summary": summary, "rows": rows}
