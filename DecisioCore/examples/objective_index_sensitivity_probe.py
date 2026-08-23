# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Fine-grained objective index sensitivity probe.

This probe extends ``objective_sensitivity_analysis_demo`` with a narrower
purpose: verify that DecisioCore semantic objective names and aliases resolve
to the expected GOCK objective material, especially for product/workcenter/
property-scoped materials.

It intentionally varies objective terms instead of repeatedly solving the same
profile. Each profile runs a zero-weight baseline and a single-active focused
run, then records route status, material audit status and KPI direction.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from objective_sensitivity_analysis_demo import (  # noqa: E402
    discover_created_terms,
    run_profile,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run fine-grained objective index sensitivity probes."
    )
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=24)
    parser.add_argument("--time-limit", type=int, default=8)
    parser.add_argument("--threads", type=int, default=16)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    all_profiles = build_profiles()
    selected = all_profiles[
        max(args.offset, 0): max(args.offset, 0) + max(args.limit, 0)
    ]
    results = []
    for index, profile in enumerate(selected, start=args.offset):
        print(
            json.dumps({
                "event": "profile_start",
                "index": index,
                "id": profile["id"],
                "objective_term": profile["objective_term"],
                "material": profile["material"],
            }, ensure_ascii=False),
            flush=True,
        )
        result = run_profile(
            profile,
            time_limit=args.time_limit,
            threads=args.threads,
            governance_enabled=not args.raw,
        )
        for key in ("variant", "source_capability", "aliases"):
            result.setdefault(key, profile.get(key))
        result["route_audit"] = route_audit(result)
        result["probe_index"] = index
        results.append(result)
        print(
            json.dumps({
                "event": "profile_done",
                "index": index,
                "status": result.get("status"),
                "trend": result.get("effectiveness", {}).get(
                    "effectiveness_status"
                ),
                "route": result["route_audit"]["route_status"],
                "suspect_index_mismatch": result["route_audit"][
                    "suspect_index_mismatch"
                ],
            }, ensure_ascii=False),
            flush=True,
        )

    summary = summarize(results, all_profiles, args)
    payload = {
        "schema": "DecisioCore.examples.objective_index_sensitivity_probe.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "profile_catalog_count": len(all_profiles),
        "offset": args.offset,
        "limit": args.limit,
        "time_limit": args.time_limit,
        "threads": args.threads,
        "governance_enabled": not args.raw,
        "summary": summary,
        "profiles": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"event": "batch_summary", **summary}, ensure_ascii=False))

    if summary["failed"] or summary["suspect_index_mismatch"]:
        raise SystemExit(1)


def build_profiles() -> list[dict[str, Any]]:
    profiles: list[dict[str, Any]] = []
    for scope, recipe in (
        ("planning", "production_planning"),
        ("scheduling", "production_scheduling"),
    ):
        terms = discover_created_terms(recipe)
        for term in select_terms(scope, terms):
            profiles.extend(profile_variants(scope, recipe, term))
    return profiles


def select_terms(scope: str, terms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {
        "product": [],
        "property": [],
        "workcenter": [],
        "changeover": [],
        "total": [],
    }
    for term in terms:
        material = str(term.get("material", ""))
        if ".by_product." in material:
            groups["product"].append(term)
        elif ".by_property." in material:
            groups["property"].append(term)
        elif ".by_workcenter." in material:
            groups["workcenter"].append(term)
        elif is_changeover_material(term):
            groups["changeover"].append(term)
        elif material in {"job_bias", "waittime", "workload", "idletime"}:
            groups["total"].append(term)

    if scope == "planning":
        selected = (
            groups["product"][:14]
            + groups["workcenter"]
            + groups["total"][:2]
        )
    else:
        selected = (
            groups["changeover"]
            + groups["product"][:14]
            + groups["property"][:18]
            + groups["total"][:1]
        )
    return selected


def profile_variants(
    scope: str,
    recipe: str,
    term: dict[str, Any],
) -> list[dict[str, Any]]:
    material = str(term["material"])
    focus, sense, expected_signal = classify_material(scope, material)
    variants = [
        make_profile(
            scope,
            recipe,
            material,
            material,
            focus,
            sense,
            expected_signal,
            "material_direct",
            term,
        )
    ]
    for alias in semantic_aliases(term):
        variants.append(
            make_profile(
                scope,
                recipe,
                str(alias),
                material,
                focus,
                sense,
                expected_signal,
                "semantic_alias",
                term,
            )
        )
    return variants


def semantic_aliases(term: dict[str, Any]) -> list[str]:
    aliases = [
        str(item) for item in (term.get("aliases") or [])
        if str(item) and str(item) != str(term.get("material"))
    ]
    preferred = [
        alias for alias in aliases
        if alias.startswith((
            "demand_balance.",
            "capacity_wait_time.",
            "capacity_workload.",
            "capacity_idle_time.",
            "changeover_",
        ))
    ]
    return preferred[:1]



def is_changeover_material(term: dict[str, Any]) -> bool:
    """Return True for static or recipe-defined scheduling changeover terms."""

    material = str(term.get("material") or term.get("name") or "")
    if material in {"color", "capacity"}:
        return True
    if str(term.get("source_capability", "")) == "changeover_soft":
        return True
    return material.endswith("_changeover")

def classify_material(scope: str, material: str) -> tuple[str, str, str]:
    if material.startswith("job_bias"):
        return (
            "demand_balance",
            "max",
            "planning.demand" if scope == "planning" else "changeovers",
        )
    if material.startswith("waittime"):
        return "capacity_wait_time", "min", "planning.capacity"
    if material.startswith("workload"):
        return "capacity_workload", "min", "planning.capacity"
    if material.startswith("idletime"):
        return "capacity_idle_time", "min", "planning.capacity"
    if material == "capacity":
        return "circular_changeover", "min", "changeovers.circular"
    if is_changeover_material({"material": material}):
        return "sequence_changeover", "min", "changeovers.sequence"
    return "unknown", "min", "unknown"


def make_profile(
    scope: str,
    recipe: str,
    objective_term: str,
    material: str,
    focus: str,
    sense: str,
    expected_signal: str,
    variant: str,
    term: dict[str, Any],
) -> dict[str, Any]:
    safe_term = objective_term.replace(".", "_").replace("-", "_")
    return {
        "id": f"{scope}_{variant}_{safe_term}",
        "scope": scope,
        "recipe": recipe,
        "objective_term": objective_term,
        "material": material,
        "focus": focus,
        "sense": sense,
        "expected_signal": expected_signal,
        "variant": variant,
        "source_capability": term.get("source_capability"),
        "aliases": list(term.get("aliases") or []),
        "description": term.get("description", ""),
    }


def route_audit(result: dict[str, Any]) -> dict[str, Any]:
    material = str(result.get("material", ""))
    objective_term = str(result.get("objective_term", ""))
    checks = []
    for run_key in ("baseline", "focused"):
        run = result.get(run_key, {}) or {}
        verdict = run.get("verdict", {}) or {}
        bridge = run.get("objective_bridge", {}) or {}
        signal = run.get("analysis_signal", {}) or {}
        material_audit = signal.get("material_audit", {}) or {}
        effective = dict(bridge.get("effective_weights") or {})
        mapping = dict(bridge.get("mapping") or {})
        expected_material_seen = material in effective
        active_match = bool(verdict.get("active_weight_match"))
        unexpected = list(verdict.get("unexpected_active_materials") or [])
        mapping_match = mapping_targets_material(
            mapping,
            objective_term,
            material,
        )
        material_match = material_audit.get("matches")
        checks.append({
            "run": run_key,
            "active_weight_match": active_match,
            "unexpected_active_materials": unexpected,
            "expected_material_seen": expected_material_seen,
            "mapping_targets_expected_material": mapping_match,
            "material_audit_matches": material_match,
            "analysis_material_mismatch": material_match is False,
            "material_audit_reconstructable": material_audit.get(
                "reconstructable"
            ),
            "gock_material_value": material_audit.get("gock_material_value"),
        })

    suspect = any(
        not item["active_weight_match"]
        or item["unexpected_active_materials"]
        or not item["expected_material_seen"]
        or item["mapping_targets_expected_material"] is False
        for item in checks
    )
    analysis_mismatch = any(
        item["analysis_material_mismatch"] for item in checks
    )
    return {
        "route_status": "suspect" if suspect else "passed",
        "suspect_index_mismatch": bool(suspect),
        "analysis_material_mismatch": bool(analysis_mismatch),
        "checks": checks,
    }


def mapping_targets_material(
    mapping: dict[str, Any],
    objective_term: str,
    material: str,
) -> bool | None:
    if not mapping:
        return None
    candidate = mapping.get(objective_term)
    if isinstance(candidate, dict):
        return str(candidate.get("material")) == material
    for item in mapping.values():
        if isinstance(item, dict) and str(item.get("material")) == material:
            return True
    return False


def summarize(
    results: list[dict[str, Any]],
    all_profiles: list[dict[str, Any]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    trend_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    variant_counts: dict[str, int] = {}
    focus_counts: dict[str, int] = {}
    for item in results:
        status_counts[item.get("status", "unknown")] = (
            status_counts.get(item.get("status", "unknown"), 0) + 1
        )
        trend = item.get("effectiveness", {}).get(
            "effectiveness_status",
            "not_judged",
        )
        trend_counts[trend] = trend_counts.get(trend, 0) + 1
        variant = item.get("variant", "unknown")
        variant_counts[variant] = variant_counts.get(variant, 0) + 1
        focus = item.get("focus", "unknown")
        focus_counts[focus] = focus_counts.get(focus, 0) + 1

    return {
        "catalog_count": len(all_profiles),
        "batch_offset": args.offset,
        "batch_limit": args.limit,
        "executed": len(results),
        "passed": status_counts.get("passed", 0),
        "warnings": status_counts.get("warning", 0),
        "failed": status_counts.get("failed", 0),
        "status_counts": status_counts,
        "trend_counts": trend_counts,
        "variant_counts": variant_counts,
        "focus_counts": focus_counts,
        "opposite_trend": trend_counts.get("opposite", 0),
        "suspect_index_mismatch": sum(
            1 for item in results
            if item.get("route_audit", {}).get("suspect_index_mismatch")
        ),
        "analysis_material_mismatch": sum(
            1 for item in results
            if item.get("route_audit", {}).get(
                "analysis_material_mismatch"
            )
        ),
    }


if __name__ == "__main__":
    main()
