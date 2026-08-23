# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Objective-material sensitivity analysis for production examples.

This demo validates that exposed GOCK objective materials are actually reachable
through DecisioCore's standard action chain. It runs a preflight constraint
parsing step, discovers created objective materials, then solves one profile per
selected material with objective_system governance explicitly enabled.

The output is a JSON evidence summary. It is intentionally conservative: the
verdict focuses on material creation, weight routing, bridge consistency, and
available post-solve analysis signals. It does not claim that one short bounded
solve proves a global optimum trade-off.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from capabilities.production_config import DEFAULT_ENGINE_KEY
from core.types import StandardActionType
from recipe_loader import (
    context_from_recipe,
    load_recipe,
    pipeline_from_recipe,
    register_recipe_capabilities,
)
from toolkit import create_standard_engine


PLANNING_RECIPE = "production_planning"
SCHEDULING_RECIPE = "production_scheduling"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run objective-material sensitivity analysis demos."
    )
    parser.add_argument(
        "--scope",
        choices=("planning", "scheduling", "all"),
        default="all",
        help="Recipe family to validate.",
    )
    parser.add_argument(
        "--max-profiles",
        type=int,
        default=8,
        help="Maximum profiles to solve after material discovery.",
    )
    parser.add_argument(
        "--time-limit",
        type=int,
        default=30,
        help="Per-profile solver time limit in seconds.",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=16,
        help="Per-profile solver thread limit.",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Disable objective_system governance for comparison.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional JSON output path.",
    )
    args = parser.parse_args()

    scopes = (
        [args.scope]
        if args.scope != "all"
        else ["planning", "scheduling"]
    )
    profiles: list[dict[str, Any]] = []
    for scope in scopes:
        try:
            profiles.extend(discover_profiles(scope))
        except Exception as exc:
            reason = str(exc)
            profiles.append({
                "id": f"{scope}_preflight",
                "scope": scope,
                "recipe": (
                    PLANNING_RECIPE
                    if scope == "planning"
                    else SCHEDULING_RECIPE
                ),
                "status": "failed",
                "verdict": "preflight_failed",
                "reason": reason,
                "effectiveness": {
                    "effectiveness_status": "not_judged",
                    "reason": "preflight_failed_before_solver",
                    "errors": [reason],
                    "metrics": [],
                },
            })

    selected_profiles = profiles[:max(args.max_profiles, 0)]
    results = [
        run_profile(
            profile,
            time_limit=args.time_limit,
            threads=args.threads,
            governance_enabled=not args.raw,
        )
        for profile in selected_profiles
    ]

    summary = {
        "demo": "objective_sensitivity_analysis",
        "governance_enabled": not args.raw,
        "profile_count": len(results),
        "passed": sum(1 for item in results if item["status"] == "passed"),
        "warnings": sum(1 for item in results if item["status"] == "warning"),
        "failed": sum(1 for item in results if item["status"] == "failed"),
        "effectiveness_counts": effectiveness_counts(results),
        "profiles": results,
    }

    payload = json.dumps(summary, ensure_ascii=False, indent=2)
    print(payload)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")

    if summary["failed"]:
        raise SystemExit(1)


def effectiveness_counts(results: list[dict[str, Any]]) -> dict[str, int]:
    """Count direction-effectiveness statuses across profile results."""

    keys = [
        "effective",
        "opposite",
        "ineffective",
        "mixed",
        "not_judged",
    ]
    counts = {key: 0 for key in keys}
    for item in results:
        status = (
            item.get("effectiveness", {}).get("effectiveness_status")
            or "not_judged"
        )
        counts[status] = counts.get(status, 0) + 1
    return counts


def discover_profiles(scope: str) -> list[dict[str, Any]]:
    """Discover objective materials created by the recipe's constraints."""

    if scope == "planning":
        recipe_name = PLANNING_RECIPE
        selector_groups = [
            {
                "id": "planning_demand_product",
                "prefixes": ("job_bias.by_product.", "job_bias"),
                "focus": "demand_balance",
                "sense": "max",
                "expected_signal": "planning.demand",
            },
            {
                "id": "planning_waittime_workcenter",
                "prefixes": ("waittime.by_workcenter.", "waittime"),
                "focus": "capacity_wait_time",
                "sense": "min",
                "expected_signal": "planning.capacity",
            },
            {
                "id": "planning_workload_workcenter",
                "prefixes": ("workload.by_workcenter.", "workload"),
                "focus": "capacity_workload",
                "sense": "min",
                "expected_signal": "planning.capacity",
            },
            {
                "id": "planning_idletime_workcenter",
                "prefixes": ("idletime.by_workcenter.", "idletime"),
                "focus": "capacity_idle_time",
                "sense": "min",
                "expected_signal": "planning.capacity",
            },
        ]
    elif scope == "scheduling":
        recipe_name = SCHEDULING_RECIPE
        selector_groups = [
            {
                "id": "scheduling_sequence_changeover",
                "prefixes": ("color",),
                "focus": "sequence_changeover",
                "sense": "min",
                "expected_signal": "changeovers.sequence",
            },
            {
                "id": "scheduling_circular_changeover",
                "prefixes": ("capacity",),
                "focus": "circular_changeover",
                "sense": "min",
                "expected_signal": "changeovers.circular",
            },
            {
                "id": "scheduling_demand_product",
                "prefixes": ("job_bias.by_product.", "job_bias"),
                "focus": "demand_balance",
                "sense": "max",
                "expected_signal": "changeovers",
            },
        ]
    else:
        raise ValueError(f"Unsupported scope: {scope}")

    terms = discover_created_terms(recipe_name)
    profiles: list[dict[str, Any]] = []
    for selector in selector_groups:
        term = pick_created_term(terms, selector["prefixes"])
        if term is None:
            profiles.append({
                "id": selector["id"],
                "scope": scope,
                "recipe": recipe_name,
                "status": "skipped",
                "reason": "objective material not created",
                "prefixes": list(selector["prefixes"]),
            })
            continue

        material = str(term["material"])
        profiles.append({
            "id": selector["id"],
            "scope": scope,
            "recipe": recipe_name,
            "objective_term": str(term["name"]),
            "material": material,
            "focus": selector["focus"],
            "sense": selector["sense"],
            "expected_signal": selector["expected_signal"],
            "description": term.get("description", ""),
        })

    return profiles


def discover_created_terms(recipe_name: str) -> list[dict[str, Any]]:
    """Run data acquisition and constraint parsing, then inspect the engine."""

    recipe = load_recipe(recipe_name)
    recipe = prepare_recipe_for_sensitivity(
        recipe,
        time_limit=5,
        threads=2,
    )
    engine, cap_reg, _action_reg, _auditor = create_standard_engine(
        max_workers=2
    )
    register_recipe_capabilities(cap_reg, recipe)
    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline([
        StandardActionType.DATA_ACQUISITION,
        StandardActionType.CONSTRAINT_PARSING,
    ], ctx)
    errors = ctx.metadata.get("errors")
    if errors:
        raise RuntimeError(f"preflight failed for {recipe_name}: {errors}")

    production_engine = ctx.derived.get(DEFAULT_ENGINE_KEY)
    if production_engine is None:
        raise RuntimeError(f"production engine not available: {recipe_name}")

    terms = (
        production_engine.list_objective_terms()
        if hasattr(production_engine, "list_objective_terms")
        else []
    )
    status_by_name = {
        item["name"]: item
        for item in (
            production_engine.objective_material_status()
            if hasattr(production_engine, "objective_material_status")
            else []
        )
    }
    created_terms = []
    for term in terms:
        status = status_by_name.get(term["name"], {})
        if status.get("created", False):
            created_terms.append({**term, "created": True})

    return created_terms


def pick_created_term(
        terms: list[dict[str, Any]],
        prefixes: tuple[str, ...],
) -> dict[str, Any] | None:
    """Pick the first created term matching preferred prefixes in order."""

    for prefix in prefixes:
        for term in terms:
            name = str(term.get("name", ""))
            if name == prefix or name.startswith(prefix):
                return term

    return None


def run_profile(
        profile: dict[str, Any],
        *,
        time_limit: int,
        threads: int,
        governance_enabled: bool,
) -> dict[str, Any]:
    """Solve baseline and focused profiles, then compare KPI direction."""

    if profile.get("status") == "skipped":
        return {
            **profile,
            "status": "warning",
            "verdict": "skipped_material_not_created",
        }
    if profile.get("status") == "failed":
        return profile

    baseline = solve_profile_once(
        profile,
        time_limit=time_limit,
        threads=threads,
        governance_enabled=governance_enabled,
        objective_weight=0.0,
        run_label="baseline_zero_weight",
    )
    focused = solve_profile_once(
        profile,
        time_limit=time_limit,
        threads=threads,
        governance_enabled=governance_enabled,
        objective_weight=1.0,
        run_label="focused_single_active",
    )

    effectiveness = evaluate_effectiveness(
        profile,
        baseline.get("analysis_signal", {}),
        focused.get("analysis_signal", {}),
        baseline_errors=baseline.get("errors", []),
        focused_errors=focused.get("errors", []),
    )
    status = combine_profile_status(
        baseline.get("status", "failed"),
        focused.get("status", "failed"),
        effectiveness["effectiveness_status"],
    )

    return {
        "id": profile["id"],
        "scope": profile["scope"],
        "recipe": profile["recipe"],
        "focus": profile["focus"],
        "objective_term": profile["objective_term"],
        "material": profile["material"],
        "sense": profile["sense"],
        "expected_signal": profile["expected_signal"],
        "status": status,
        "pipeline_status": {
            "baseline": baseline.get("status"),
            "focused": focused.get("status"),
        },
        "effectiveness": effectiveness,
        "baseline": compact_run_evidence(baseline),
        "focused": compact_run_evidence(focused),
    }


def solve_profile_once(
        profile: dict[str, Any],
        *,
        time_limit: int,
        threads: int,
        governance_enabled: bool,
        objective_weight: float,
        run_label: str,
) -> dict[str, Any]:
    """Execute one weighted objective profile and collect route evidence."""

    recipe = load_recipe(profile["recipe"])
    recipe = prepare_recipe_for_sensitivity(
        recipe,
        time_limit=time_limit,
        threads=threads,
    )
    ctx = context_from_recipe(recipe)
    ctx.inputs["objective_system"] = objective_system_config_for_profile(
        profile,
        governance_enabled=governance_enabled,
        objective_weight=objective_weight,
    )

    engine, cap_reg, _action_reg, auditor = create_standard_engine(
        max_workers=2
    )
    register_recipe_capabilities(cap_reg, recipe)
    try:
        ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
    except Exception as exc:
        return {
            "run_label": run_label,
            "status": "failed",
            "errors": [str(exc)],
            "verdict": {
                "active_weight_match": False,
                "unexpected_active_materials": [],
                "analysis_signal_match": False,
                "errors": [str(exc)],
            },
            "analysis_signal": {"available": False},
            "objective_system": {},
            "objective_bridge": {},
            "best_solution_type": None,
            "auditor_record_count": len(auditor.records),
        }

    bridge = ctx.metadata.get("production", {}).get(
        "objective_system_bridge", {}
    )
    production_engine = ctx.derived.get(DEFAULT_ENGINE_KEY)
    engine_objective_bridge = (
        getattr(production_engine, "_objective_bridge", {}) or {}
        if production_engine is not None else {}
    )
    metadata_objective_bridge = ctx.metadata.get("production", {}).get(
        "objective_bridge", {}
    )
    context_objective_bridge = (
        ctx.objective.get("bridge", {}) if ctx.objective else {}
    )
    objective_bridge, objective_bridge_source = _select_objective_bridge(
        (
            ("engine._objective_bridge", engine_objective_bridge),
            ("ctx.metadata.production.objective_bridge", metadata_objective_bridge),
            ("ctx.objective.bridge", context_objective_bridge),
        )
    )
    bridge_weights = bridge.get("weights") or {}
    resolved_weights = objective_bridge.get("resolved_weights") or {}
    effective_weights = _effective_objective_weights(
        bridge_weights,
        resolved_weights,
    )
    material = profile["material"]
    expected_weight = expected_material_weight(
        profile,
        governance_enabled=governance_enabled,
        objective_weight=objective_weight,
    )

    actual_weight = float(effective_weights.get(material, 0.0))
    active_weight_match = (
        abs(actual_weight - expected_weight) <= 1e-9
    )
    unexpected_active = [
        key for key, value in effective_weights.items()
        if key != material and abs(float(value)) > 1e-12
    ]
    signal = extract_analysis_signal(ctx, profile)
    signal_match = signal.get("available", False)
    errors = ctx.metadata.get("errors") or []
    status = classify_result(
        errors=errors,
        active_weight_match=active_weight_match,
        unexpected_active=unexpected_active,
        signal_match=signal_match,
    )

    return {
        "run_label": run_label,
        "objective_weight": objective_weight,
        "status": status,
        "errors": errors,
        "verdict": {
            "active_weight_match": active_weight_match,
            "unexpected_active_materials": unexpected_active,
            "analysis_signal_match": signal_match,
            "errors": errors,
        },
        "objective_system": {
            "governance_mode": bridge.get("governance_mode"),
            "governance_enabled": bridge.get("governance_enabled"),
            "weights": bridge.get("weights", {}),
        },
        "objective_bridge": {
            "effective_weights": effective_weights,
            "bridge_source": objective_bridge_source,
            "metadata_weights": bridge_weights,
            "resolved_weights": resolved_weights,
            "mapping": objective_bridge.get("mapping", {}),
            "missing_materials": objective_bridge.get(
                "missing_materials", []
            ),
            "unknown_terms": objective_bridge.get("unknown_terms", []),
        },
        "analysis_signal": signal,
        "best_solution_type": (
            ctx.best_solution or {}
        ).get("type") if ctx.best_solution else None,
        "auditor_record_count": len(auditor.records),
    }


def _select_objective_bridge(
        candidates: tuple[tuple[str, Any], ...],
) -> tuple[dict[str, Any], str]:
    """Pick the bridge created closest to the actual GOCK objective call."""

    for source, candidate in candidates:
        if isinstance(candidate, dict) and candidate.get("resolved_weights"):
            return candidate, source
    for source, candidate in candidates:
        if isinstance(candidate, dict) and candidate:
            return candidate, source
    return {}, "unavailable"


def _effective_objective_weights(
        metadata_weights: dict[str, Any] | None,
        resolved_weights: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return the material weights that should be audited as solver-active."""

    if resolved_weights:
        return dict(resolved_weights)
    return dict(metadata_weights or {})


def compact_run_evidence(run: dict[str, Any]) -> dict[str, Any]:
    """Keep one run's evidence readable in the final report."""

    return {
        "run_label": run.get("run_label"),
        "objective_weight": run.get("objective_weight"),
        "status": run.get("status"),
        "errors": run.get("errors", []),
        "verdict": run.get("verdict", {}),
        "objective_system": run.get("objective_system", {}),
        "objective_bridge": run.get("objective_bridge", {}),
        "analysis_signal": run.get("analysis_signal", {}),
        "best_solution_type": run.get("best_solution_type"),
        "auditor_record_count": run.get("auditor_record_count", 0),
    }


def combine_profile_status(
        baseline_status: str,
        focused_status: str,
        effectiveness_status: str,
) -> str:
    """Combine route status and direction status into a profile status."""

    if baseline_status == "failed" or focused_status == "failed":
        return "failed"
    if effectiveness_status in {
            "opposite", "ineffective", "mixed", "not_judged"
    }:
        return "warning"
    if baseline_status == "warning" or focused_status == "warning":
        return "warning"
    return "passed"


def evaluate_effectiveness(
        profile: dict[str, Any],
        baseline_signal: dict[str, Any],
        focused_signal: dict[str, Any],
        *,
        baseline_errors: list[Any],
        focused_errors: list[Any],
) -> dict[str, Any]:
    """Judge whether the focused objective moves KPIs as expected."""

    if baseline_errors or focused_errors:
        return {
            "effectiveness_status": "not_judged",
            "reason": "baseline_or_focused_run_failed",
            "baseline_errors": baseline_errors,
            "focused_errors": focused_errors,
            "metrics": [],
        }
    if not baseline_signal.get("available") or not focused_signal.get(
            "available"
    ):
        return {
            "effectiveness_status": "not_judged",
            "reason": "analysis_signal_unavailable",
            "metrics": [],
        }

    metrics = effectiveness_metrics(profile, baseline_signal, focused_signal)
    comparable = [
        item for item in metrics
        if item["observation"] in {"effective", "opposite", "unchanged"}
    ]
    if not comparable:
        return {
            "effectiveness_status": "not_judged",
            "reason": "no_comparable_metric_for_material",
            "metrics": metrics,
        }

    effective_count = sum(
        1 for item in comparable if item["observation"] == "effective"
    )
    opposite_count = sum(
        1 for item in comparable if item["observation"] == "opposite"
    )
    unchanged_count = sum(
        1 for item in comparable if item["observation"] == "unchanged"
    )

    if effective_count and not opposite_count:
        status = "effective"
        reason = "focused_objective_improved_expected_metric_direction"
    elif opposite_count and not effective_count:
        status = "opposite"
        reason = "focused_objective_moved_metric_against_expected_direction"
    elif effective_count and opposite_count:
        status = "mixed"
        reason = "focused_objective_created_mixed_metric_directions"
    elif unchanged_count == len(comparable):
        status = "ineffective"
        reason = "focused_objective_created_no_observable_metric_change"
    else:
        status = "not_judged"
        reason = "metric_direction_inconclusive"

    return {
        "effectiveness_status": status,
        "reason": reason,
        "metric_count": len(metrics),
        "comparable_metric_count": len(comparable),
        "effective_metric_count": effective_count,
        "opposite_metric_count": opposite_count,
        "unchanged_metric_count": unchanged_count,
        "metrics": metrics,
    }


def effectiveness_metrics(
        profile: dict[str, Any],
        baseline_signal: dict[str, Any],
        focused_signal: dict[str, Any],
) -> list[dict[str, Any]]:
    """Return metric comparisons relevant to one objective material."""

    metrics = objective_material_effectiveness_metrics(
        profile, baseline_signal, focused_signal
    )
    if profile["scope"] == "planning":
        metrics.extend(planning_effectiveness_metrics(
            profile, baseline_signal, focused_signal
        ))
        return metrics
    if profile["scope"] == "scheduling":
        metrics.extend(scheduling_effectiveness_metrics(
            profile, baseline_signal, focused_signal
        ))
        return metrics
    return metrics


def objective_material_effectiveness_metrics(
        profile: dict[str, Any],
        baseline_signal: dict[str, Any],
        focused_signal: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compare the authoritative GOCK objective material value."""

    baseline_value = nested_value(
        baseline_signal, "material_audit.gock_material_value"
    )
    focused_value = nested_value(
        focused_signal, "material_audit.gock_material_value"
    )
    direction = "increase" if profile.get("sense") == "max" else "decrease"
    metric = compare_metric(
        "objective_material.gock_material_value",
        baseline_value,
        focused_value,
        expected_direction=direction,
    )
    metric["metric_role"] = "primary_objective_material"
    return [metric]


def planning_effectiveness_metrics(
        profile: dict[str, Any],
        baseline_signal: dict[str, Any],
        focused_signal: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build planning KPI comparisons for demand and capacity materials."""

    focus = profile.get("focus")
    material = str(profile.get("material", ""))
    metrics: list[dict[str, Any]] = []
    if focus == "demand_balance":
        for name, direction in (
                ("demand.fulfilment_rate", "increase"),
                ("demand.final_shortage_quantity", "decrease"),
                ("demand.cumulative_shortage_quantity", "decrease"),
        ):
            metrics.append(compare_metric(
                name,
                nested_value(baseline_signal, name),
                nested_value(focused_signal, name),
                expected_direction=direction,
            ))
        return metrics

    workcenter = workcenter_from_material(material)
    baseline_row = workcenter_metric_row(baseline_signal, workcenter)
    focused_row = workcenter_metric_row(focused_signal, workcenter)

    if focus == "capacity_wait_time":
        metrics.append(compare_metric(
            scoped_metric_name("capacity.setup_wait_load_increment", workcenter),
            setup_wait_load(baseline_signal, baseline_row),
            setup_wait_load(focused_signal, focused_row),
            expected_direction="decrease",
        ))
    elif focus == "capacity_workload":
        metrics.append(compare_metric(
            scoped_metric_name("capacity.processing_load", workcenter),
            capacity_metric(
                baseline_signal,
                baseline_row,
                "processing_load",
            ),
            capacity_metric(
                focused_signal,
                focused_row,
                "processing_load",
            ),
            expected_direction="decrease",
        ))
    elif focus == "capacity_idle_time":
        metrics.append(compare_metric(
            scoped_metric_name("capacity.idle_capacity", workcenter),
            capacity_metric(baseline_signal, baseline_row, "idle_capacity"),
            capacity_metric(focused_signal, focused_row, "idle_capacity"),
            expected_direction="decrease",
        ))

    return metrics


def scheduling_effectiveness_metrics(
        profile: dict[str, Any],
        baseline_signal: dict[str, Any],
        focused_signal: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build scheduling KPI comparisons for sequence/circular changes."""

    focus = profile.get("focus")
    if focus == "sequence_changeover":
        prefix = "sequence"
    elif focus == "circular_changeover":
        prefix = "circular"
    else:
        return []

    return [
        compare_metric(
            f"{prefix}.objective_units",
            nested_value(baseline_signal, f"{prefix}.objective_units"),
            nested_value(focused_signal, f"{prefix}.objective_units"),
            expected_direction="decrease",
        ),
        compare_metric(
            f"{prefix}.changes",
            nested_value(baseline_signal, f"{prefix}.changes"),
            nested_value(focused_signal, f"{prefix}.changes"),
            expected_direction="decrease",
        ),
    ]


def compare_metric(
        name: str,
        baseline_value: Any,
        focused_value: Any,
        *,
        expected_direction: str,
) -> dict[str, Any]:
    """Compare one metric against its expected direction."""

    baseline_number = to_number(baseline_value)
    focused_number = to_number(focused_value)
    if baseline_number is None or focused_number is None:
        return {
            "name": name,
            "baseline": baseline_value,
            "focused": focused_value,
            "delta": None,
            "expected_direction": expected_direction,
            "observation": "unavailable",
        }

    delta = focused_number - baseline_number
    tolerance = max(1e-9, abs(baseline_number) * 1e-7)
    if abs(delta) <= tolerance:
        observation = "unchanged"
    elif expected_direction == "increase":
        observation = "effective" if delta > 0 else "opposite"
    elif expected_direction == "decrease":
        observation = "effective" if delta < 0 else "opposite"
    else:
        observation = "unavailable"

    return {
        "name": name,
        "baseline": baseline_number,
        "focused": focused_number,
        "delta": delta,
        "expected_direction": expected_direction,
        "observation": observation,
    }


def nested_value(data: dict[str, Any], dotted_name: str) -> Any:
    """Read a dotted JSON path from a nested dictionary."""

    value: Any = data
    for part in dotted_name.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def to_number(value: Any) -> float | None:
    """Convert a JSON value to float when possible."""

    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def workcenter_from_material(material: str) -> str | None:
    """Extract the workcenter id encoded in a fine-grained material name."""

    prefixes = (
        "waittime.by_workcenter.",
        "workload.by_workcenter.",
        "idletime.by_workcenter.",
    )
    for prefix in prefixes:
        if material.startswith(prefix):
            return material[len(prefix):]
    return None


def workcenter_metric_row(
        signal: dict[str, Any],
        workcenter: str | None,
) -> dict[str, Any] | None:
    """Find a workcenter-level capacity profile row if a material is scoped."""

    if workcenter is None:
        return None
    rows = (
        signal.get("capacity_profile", {}).get("by_workcenter", [])
        if isinstance(signal.get("capacity_profile"), dict) else []
    )
    for row in rows:
        if str(row.get("workcenter")) == str(workcenter):
            return row
    return None


def setup_wait_load(
        signal: dict[str, Any],
        row: dict[str, Any] | None,
) -> float | None:
    """Return setup/wait load globally or by workcenter."""

    if row is not None:
        planned = to_number(row.get("planned_load_with_setup_wait"))
        processing = to_number(row.get("processing_load"))
        if planned is None or processing is None:
            return None
        return planned - processing
    return to_number(nested_value(signal, "capacity.setup_wait_load_increment"))


def capacity_metric(
        signal: dict[str, Any],
        row: dict[str, Any] | None,
        metric_name: str,
) -> float | None:
    """Return a capacity metric globally or by workcenter."""

    if row is not None:
        return to_number(row.get(metric_name))
    return to_number(nested_value(signal, f"capacity.{metric_name}"))


def scoped_metric_name(name: str, workcenter: str | None) -> str:
    """Attach scope information to a metric name for readable reports."""

    if workcenter is None:
        return name
    return f"{name}@workcenter.{workcenter}"


def prepare_recipe_for_sensitivity(
        recipe: dict[str, Any],
        *,
        time_limit: int,
        threads: int,
) -> dict[str, Any]:
    """Return a recipe copy with bounded solver settings and no DB writes."""

    prepared = deepcopy(recipe)
    production = prepared["context"]["inputs"]["production"]
    branch_name = "planning" if "planning" in production else "scheduling"
    branch = production[branch_name]
    branch["iterations"] = 0
    branch.pop("initial_objective_overrides", None)
    branch.setdefault("solver", {})
    branch["solver"]["time_limit"] = int(time_limit)
    branch["solver"]["threads"] = int(threads)

    dispatch = production.setdefault("dispatch", {})
    dispatch["write_database"] = False
    dispatch.pop("target", None)
    dispatch.pop("result_target", None)
    production.pop("result_target", None)

    return prepared


def objective_system_config_for_profile(
        profile: dict[str, Any],
        *,
        governance_enabled: bool,
        objective_weight: float=1.0,
) -> dict[str, Any]:
    """Build a single-active-material objective_system config."""

    return {
        "strategy": "weighted_sum",
        "governance": {
            "enabled": bool(governance_enabled),
            "zero_weight_policy": "zero",
        },
        "terms": [{
            "id": profile["id"],
            "name": profile["objective_term"],
            "weight": float(objective_weight),
            "sense": profile["sense"],
            "metadata": {
                "sensitivity_focus": profile["focus"],
                "expected_signal": profile["expected_signal"],
            },
        }],
    }


def expected_material_weight(
        profile: dict[str, Any],
        *,
        governance_enabled: bool,
        objective_weight: float=1.0,
) -> float:
    """Return the expected GOCK material weight after objective_system."""

    del governance_enabled  # Single enabled factor normalizes to one.
    if profile["sense"] == "max":
        return -float(objective_weight)
    return float(objective_weight)


def classify_result(
        *,
        errors: list[Any],
        active_weight_match: bool,
        unexpected_active: list[str],
        signal_match: bool,
) -> str:
    if errors:
        return "failed"
    if not active_weight_match or unexpected_active:
        return "failed"
    if not signal_match:
        return "warning"
    return "passed"


def extract_analysis_signal(
        ctx,
        profile: dict[str, Any],
) -> dict[str, Any]:
    """Extract compact KPI evidence for the focused objective material."""

    analysis = ctx.derived.get("production_analysis") or {}
    if profile["scope"] == "planning":
        planning = analysis.get("planning") or {}
        demand = planning.get("demand") or {}
        capacity = planning.get("capacity") or {}
        capacity_profile = planning.get("capacity_profile") or {}
        audit = planning.get("objective_material_audit") or {}
        material_audit = audit.get(profile["material"], {})
        return {
            "available": bool(planning),
            "objective_audit_status": planning.get("objective_audit_status"),
            "objective_audit_passed": planning.get("objective_audit_passed"),
            "material_audit": material_audit,
            "demand": {
                "fulfilment_rate": demand.get("fulfilment_rate"),
                "final_shortage_quantity": demand.get(
                    "final_shortage_quantity"
                ),
                "cumulative_shortage_quantity": demand.get(
                    "cumulative_shortage_quantity"
                ),
            },
            "capacity": {
                "utilization": capacity.get("utilization"),
                "processing_load": capacity.get("processing_load"),
                "idle_capacity": capacity.get("idle_capacity"),
                "setup_wait_load_increment": capacity.get(
                    "setup_wait_load_increment"
                ),
                "overload_quantity": capacity.get("overload_quantity"),
            },
            "capacity_profile": {
                "by_workcenter": capacity_profile.get("by_workcenter", []),
                "by_time_unit": capacity_profile.get("by_time_unit", []),
            },
            "gock_weighted_objective": planning.get(
                "gock_weighted_objective"
            ),
        }

    changeovers = analysis.get("changeovers") or {}
    material_audit = (
        changeovers.get("objective_material_audit") or {}
    ).get(profile["material"], {})
    configured = changeovers.get("configured") or {}
    sequence = (configured.get("sequence") or {}).get("all_states") or {}
    circular = (configured.get("circular") or {}).get("all_states") or {}
    return {
        "available": bool(changeovers),
        "direction_audit_status": changeovers.get("direction_audit_status"),
        "direction_audit_passed": changeovers.get("direction_audit_passed"),
        "material_audit": material_audit,
        "sequence": {
            "changes": sequence.get("changes"),
            "objective_units": sequence.get("objective_units"),
        },
        "circular": {
            "changes": circular.get("changes"),
            "objective_units": circular.get("objective_units"),
        },
        "estimated_weighted_changeover_cost": changeovers.get(
            "estimated_weighted_changeover_cost"
        ),
        "gock_weighted_changeover_cost": changeovers.get(
            "gock_weighted_changeover_cost"
        ),
    }


if __name__ == "__main__":
    main()
