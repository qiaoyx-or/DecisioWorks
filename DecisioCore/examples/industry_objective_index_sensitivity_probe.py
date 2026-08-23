# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Industry-data objective index sensitivity probe.

The sample objective probe validates the two built-in demonstration recipes.
This script applies the same route-audit method to industry datasets. It focuses
on objective materials created by industry MPS recipes and records why industry
scheduling recipes are or are not suitable for the same objective-index probe.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from objective_index_sensitivity_probe import (  # noqa: E402
    classify_material,
    is_changeover_material,
    route_audit,
    semantic_aliases,
)
from objective_sensitivity_analysis_demo import (  # noqa: E402
    discover_created_terms,
    run_profile,
)


DEFAULT_RECIPE_SCOPES: tuple[tuple[str, str], ...] = (
    (
        "planning",
        "industry_multi_home_appliance_mps_baseline_demand_mix_a",
    ),
    (
        "planning",
        "industry_multi_battery_cell_manufacturing_mps_baseline_capacity_tight_b",
    ),
    (
        "planning",
        "industry_multi_automotive_parts_mps_baseline_demand_mix_a",
    ),
    (
        "planning",
        "industry_multi_stamping_workshop_mps_baseline_capacity_tight_b",
    ),
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run fine-grained objective index sensitivity probes on industry "
            "recipes."
        )
    )
    parser.add_argument(
        "--recipe-scope",
        action="append",
        default=[],
        help=(
            "Recipe scope in the form scope:recipe. Repeatable. "
            "Defaults to a curated industry MPS set."
        ),
    )
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Maximum profiles to run. Use 0 to run the full catalog.",
    )
    parser.add_argument("--time-limit", type=int, default=8)
    parser.add_argument("--threads", type=int, default=16)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--product-limit", type=int, default=4)
    parser.add_argument("--workcenter-limit", type=int, default=6)
    parser.add_argument("--total-limit", type=int, default=2)
    parser.add_argument("--property-limit", type=int, default=4)
    parser.add_argument("--changeover-limit", type=int, default=4)
    parser.add_argument(
        "--scheduling-scan-limit",
        type=int,
        default=40,
        help=(
            "Number of industry scheduling recipes to scan for created "
            "objective materials. This scan records coverage boundaries and "
            "does not solve profiles unless materials are explicitly present."
        ),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    recipe_scopes = (
        [parse_recipe_scope(item) for item in args.recipe_scope]
        if args.recipe_scope else list(DEFAULT_RECIPE_SCOPES)
    )
    catalog, discovery = build_profile_catalog(recipe_scopes, args)
    scheduling_scan = scan_scheduling_recipes(args.scheduling_scan_limit)

    offset = max(args.offset, 0)
    if args.limit and args.limit > 0:
        selected = catalog[offset: offset + args.limit]
    else:
        selected = catalog[offset:]

    results = []
    for index, profile in enumerate(selected, start=offset):
        print(
            json.dumps(
                {
                    "event": "profile_start",
                    "index": index,
                    "id": profile["id"],
                    "recipe": profile["recipe"],
                    "objective_term": profile["objective_term"],
                    "material": profile["material"],
                },
                ensure_ascii=False,
            ),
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
            json.dumps(
                {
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
                },
                ensure_ascii=False,
            ),
            flush=True,
        )

    summary = summarize(results, catalog, discovery, scheduling_scan, args)
    payload = {
        "schema": (
            "DecisioCore.examples."
            "industry_objective_index_sensitivity_probe.v1"
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "profile_catalog_count": len(catalog),
        "offset": offset,
        "limit": args.limit,
        "time_limit": args.time_limit,
        "threads": args.threads,
        "governance_enabled": not args.raw,
        "discovery": discovery,
        "scheduling_scan": scheduling_scan,
        "summary": summary,
        "profiles": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"event": "batch_summary", **summary}, ensure_ascii=False))

    if (
        summary["failed"]
        or summary["suspect_index_mismatch"]
        or summary["opposite_trend"]
    ):
        raise SystemExit(1)


def parse_recipe_scope(text: str) -> tuple[str, str]:
    """Parse a ``scope:recipe`` argument."""

    if ":" not in text:
        raise ValueError(f"recipe scope must be scope:recipe, got {text!r}")
    scope, recipe = text.split(":", 1)
    if scope not in {"planning", "scheduling"}:
        raise ValueError(f"unsupported scope: {scope}")
    if not recipe:
        raise ValueError("recipe name must not be empty")
    return scope, recipe


def build_profile_catalog(
    recipe_scopes: list[tuple[str, str]],
    args: argparse.Namespace,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Discover created objective materials and build focused profiles."""

    catalog: list[dict[str, Any]] = []
    discovery: list[dict[str, Any]] = []
    for scope, recipe in recipe_scopes:
        try:
            terms = discover_created_terms(recipe)
        except Exception as exc:
            discovery.append(
                {
                    "scope": scope,
                    "recipe": recipe,
                    "status": "failed",
                    "reason": str(exc),
                    "term_count": 0,
                    "selected_term_count": 0,
                    "profile_count": 0,
                }
            )
            continue

        selected_terms = select_industry_terms(scope, terms, args)
        start_count = len(catalog)
        for term in selected_terms:
            catalog.extend(profile_variants(scope, recipe, term))
        discovery.append(
            {
                "scope": scope,
                "recipe": recipe,
                "status": "ok",
                "term_count": len(terms),
                "selected_term_count": len(selected_terms),
                "profile_count": len(catalog) - start_count,
                "selected_materials": [
                    str(item.get("material", item.get("name", "")))
                    for item in selected_terms
                ],
            }
        )
    return catalog, discovery


def select_industry_terms(
    scope: str,
    terms: list[dict[str, Any]],
    args: argparse.Namespace,
) -> list[dict[str, Any]]:
    """Select a bounded, fine-grained material subset for industry recipes."""

    groups: dict[str, list[dict[str, Any]]] = {
        "product": [],
        "workcenter": [],
        "property": [],
        "changeover": [],
        "total": [],
    }
    for term in terms:
        material = str(term.get("material") or term.get("name") or "")
        if ".by_product." in material:
            groups["product"].append(term)
        elif ".by_workcenter." in material:
            groups["workcenter"].append(term)
        elif ".by_property." in material:
            groups["property"].append(term)
        elif is_changeover_material(term):
            groups["changeover"].append(term)
        elif material in {"job_bias", "waittime", "workload", "idletime"}:
            groups["total"].append(term)

    if scope == "planning":
        return dedupe_terms(
            groups["product"][: max(args.product_limit, 0)]
            + groups["workcenter"][: max(args.workcenter_limit, 0)]
            + groups["total"][: max(args.total_limit, 0)]
        )

    return dedupe_terms(
        groups["changeover"][: max(args.changeover_limit, 0)]
        + groups["property"][: max(args.property_limit, 0)]
        + groups["product"][: max(args.product_limit, 0)]
        + groups["total"][: max(args.total_limit, 0)]
    )


def dedupe_terms(terms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove duplicate materials while preserving recipe discovery order."""

    seen: set[str] = set()
    selected = []
    for term in terms:
        material = str(term.get("material") or term.get("name") or "")
        if material in seen:
            continue
        seen.add(material)
        selected.append(term)
    return selected


def profile_variants(
    scope: str,
    recipe: str,
    term: dict[str, Any],
) -> list[dict[str, Any]]:
    """Create direct-material and semantic-alias variants for one material."""

    material = str(term.get("material") or term.get("name"))
    focus, sense, expected_signal = classify_material(scope, material)
    variants = [
        make_industry_profile(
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
            make_industry_profile(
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


def make_industry_profile(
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
    """Build a run_profile-compatible profile with recipe-qualified IDs."""

    safe_recipe = safe_slug(recipe)
    safe_term = safe_slug(objective_term)
    return {
        "id": f"{scope}_{safe_recipe}_{variant}_{safe_term}",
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


def safe_slug(value: str) -> str:
    """Convert a recipe/material name to a stable compact identifier."""

    return re.sub(r"[^0-9A-Za-z_]+", "_", value).strip("_")


def scan_scheduling_recipes(limit: int) -> list[dict[str, Any]]:
    """Scan industry scheduling recipes for objective material availability."""

    if limit <= 0:
        return []
    recipe_dir = Path(__file__).resolve().parent / "agent_recipes"
    recipes = sorted(
        path.stem for path in recipe_dir.glob("industry_*scheduling*.yaml")
    )[:limit]
    scanned = []
    for recipe in recipes:
        try:
            terms = discover_created_terms(recipe)
            scanned.append(
                {
                    "recipe": recipe,
                    "status": "ok",
                    "term_count": len(terms),
                    "materials": [
                        str(item.get("material", item.get("name", "")))
                        for item in terms[:12]
                    ],
                }
            )
        except Exception as exc:
            scanned.append(
                {
                    "recipe": recipe,
                    "status": "failed",
                    "term_count": 0,
                    "reason": str(exc),
                }
            )
    return scanned


def summarize(
    results: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
    discovery: list[dict[str, Any]],
    scheduling_scan: list[dict[str, Any]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    """Summarize industry route, trend and discovery coverage."""

    status_counts = count_by(results, lambda item: item.get("status", "unknown"))
    trend_counts = count_by(
        results,
        lambda item: item.get("effectiveness", {}).get(
            "effectiveness_status", "not_judged"
        ),
    )
    variant_counts = count_by(
        results,
        lambda item: item.get("variant", "unknown"),
    )
    focus_counts = count_by(results, lambda item: item.get("focus", "unknown"))
    route_counts = count_by(
        results,
        lambda item: item.get("route_audit", {}).get(
            "route_status", "unknown"
        ),
    )
    by_recipe = count_by(results, lambda item: item.get("recipe", "unknown"))

    scheduling_with_terms = sum(
        1 for item in scheduling_scan if int(item.get("term_count", 0)) > 0
    )
    return {
        "catalog_count": len(catalog),
        "executed": len(results),
        "batch_offset": max(args.offset, 0),
        "batch_limit": args.limit,
        "passed": status_counts.get("passed", 0),
        "warnings": status_counts.get("warning", 0),
        "failed": status_counts.get("failed", 0),
        "status_counts": status_counts,
        "trend_counts": trend_counts,
        "variant_counts": variant_counts,
        "focus_counts": focus_counts,
        "route_counts": route_counts,
        "by_recipe": by_recipe,
        "semantic_alias_profiles": variant_counts.get("semantic_alias", 0),
        "direct_material_profiles": variant_counts.get("material_direct", 0),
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
        "recipe_discovery_count": len(discovery),
        "scheduling_recipes_scanned": len(scheduling_scan),
        "scheduling_recipes_with_objective_terms": scheduling_with_terms,
    }


def count_by(
    items: list[dict[str, Any]],
    key_func,
) -> dict[str, int]:
    """Count items by a derived string key."""

    counts: dict[str, int] = {}
    for item in items:
        key = str(key_func(item))
        counts[key] = counts.get(key, 0) + 1
    return counts


if __name__ == "__main__":
    main()
