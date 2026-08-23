# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Run planning-system second-cycle release demonstration.

``planning_system`` is an advanced application layer over the existing
DecisioCore/GOCK flow, not an independent solver system.  This demo turns
local scheduling feedback into a next-cycle MPS release policy, re-runs the
MPS recipe with that runtime policy, then compares cycle-1 and cycle-2
release views.

It does not mutate any ``data.db`` file.  The output is a JSON-safe comparison
between cycle-1 release and cycle-2 release candidates.
"""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from toolkit import create_standard_engine
from recipe_loader import (
    context_from_recipe,
    load_recipe,
    pipeline_from_recipe,
    register_recipe_capabilities,
)
from planning_system import (
    build_next_release_policy_from_scheduling_feedback,
    build_release_policy_candidates_from_scheduling_feedback,
    build_release_package,
    build_scheduling_input_view,
    feedback_from_scheduling_report,
    validate_scheduling_semantic_consistency,
)


SCENARIOS = {
    "injection": {
        "scene_id": "injection_molding_linkage_base",
        "planning_recipe": "planning_system_injection_molding_linkage",
        "scheduling_recipe": "planning_system_injection_molding_release_scheduling",
        "semantic_consistency": {
            "coverage_policy": "local_subset_expected",
            "dimension_policies": {
                "product_ids": "local_subset_expected",
                "process_ids": "local_subset_expected",
                "workcenter_ids": "local_subset_expected",
                "time_units": "local_subset_expected",
            },
        },
    },
    "automotive": {
        "scene_id": "automotive_parts_linkage_base",
        "planning_recipe": "planning_system_automotive_linkage",
        "scheduling_recipe": "planning_system_automotive_release_scheduling",
        "semantic_consistency": {
            "coverage_policy": "local_subset_expected",
            "dimension_policies": {
                "product_ids": "local_subset_expected",
                "process_ids": "local_subset_expected",
                "workcenter_ids": "local_subset_expected",
                "time_units": "local_subset_expected",
            },
        },
    },
}


def run_recipe(recipe_name: str, *, planning_system_patch: dict[str, Any] | None = None):
    recipe = load_recipe(recipe_name)
    if planning_system_patch:
        recipe = deepcopy(recipe)
        inputs = recipe.setdefault("context", {}).setdefault("inputs", {})
        planning_system = inputs.setdefault("planning_system", {})
        for key, value in planning_system_patch.items():
            if key == "extra_biases":
                existing = list(planning_system.get("extra_biases", []) or [])
                planning_system["extra_biases"] = existing + list(value or [])
            elif key == "metadata" and isinstance(value, dict):
                metadata = dict(planning_system.get("metadata", {}) or {})
                metadata.update(value)
                planning_system["metadata"] = metadata
            elif key == "production_planning_objective" and isinstance(value, dict):
                production = inputs.setdefault("production", {})
                planning = production.setdefault("planning", {})
                # Governance objective is canonical-only. Replace the legacy
                # recipe objective instead of merging aliases such as job_bias.
                planning["objective"] = dict(value)
            else:
                planning_system[key] = value

    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)
    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
    return ctx, auditor


def planning_result_from_context(ctx: Any) -> Any:
    return (
        ctx.derived.get("planning_result:workshop")
        or ctx.derived.get("planning_result")
        or []
    )


def summarize_release(package: dict[str, Any], view: dict[str, Any]) -> dict[str, Any]:
    validation = package.get("validation", {}) or {}
    return {
        "package_id": package.get("id"),
        "scene_id": package.get("scene_id"),
        "task_count": package.get("task_count"),
        "total_quantity": package.get("total_quantity"),
        "validation_status": validation.get("status"),
        "filtered_records": validation.get("filtered_records"),
        "required_objects": view.get("required_objects"),
    }


def build_governed_planning_objective(
    base_objective: dict[str, Any] | None,
    objective_weights: dict[str, Any] | None,
) -> tuple[dict[str, float], dict[str, Any]]:
    """Map consumed objective-system weights into the next MPS objective.

    The bridge is intentionally narrow and auditable.  It only emits GOCK
    WorkshopEngine objective terms currently advertised through
    ``engine_adapters``: demand_balance/job_bias and
    capacity_wait_time/waittime.  The scale is bounded so a governance signal
    can influence the next cycle without becoming an uncontrolled rewrite of
    the recipe.
    """

    alias_to_canonical = {
        "job_bias": "demand_balance",
        "waittime": "capacity_wait_time",
    }
    objective: dict[str, float] = {}
    base_aliases: list[dict[str, str]] = []
    for key, value in dict(base_objective or {}).items():
        if value is None:
            continue
        raw_key = str(key)
        canonical_key = alias_to_canonical.get(raw_key, raw_key)
        if canonical_key != raw_key:
            base_aliases.append({
                "alias": raw_key,
                "canonical": canonical_key,
            })
        objective[canonical_key] = objective.get(canonical_key, 0.0) + float(value)

    source = {
        alias_to_canonical.get(str(key), str(key)): float(value)
        for key, value in dict(objective_weights or {}).items()
        if value is not None
    }
    mappings: list[dict[str, Any]] = []

    if "demand_balance" in source:
        value = max(-0.01, min(0.01, source["demand_balance"] * 0.001))
        objective["demand_balance"] = value
        mappings.append({
            "source_objective": "demand_balance",
            "target_objective": "demand_balance",
            "gock_material": "job_bias",
            "source_weight": source["demand_balance"],
            "applied_weight": value,
            "scale_policy": "bounded * 0.001",
        })

    if "capacity_wait_time" in source:
        value = max(-0.01, min(0.01, source["capacity_wait_time"] * 0.001))
        objective["capacity_wait_time"] = value
        mappings.append({
            "source_objective": "capacity_wait_time",
            "target_objective": "capacity_wait_time",
            "gock_material": "waittime",
            "source_weight": source["capacity_wait_time"],
            "applied_weight": value,
            "scale_policy": "bounded * 0.001",
        })

    return objective, {
        "schema": "DecisioCore.planning_system.governed_objective_override.v1",
        "status": "mapped" if mappings else "no_supported_terms",
        "source": "cycle_1 planning_system -> objective_system consumption",
        "target": "cycle_2 ctx.inputs.production.planning.objective",
        "base_objective": dict(base_objective or {}),
        "base_aliases_normalized": base_aliases,
        "source_objective_weights": source,
        "objective_override": objective,
        "mappings": mappings,
        "notes": [
            "Only objective terms advertised by engine_adapters are mapped.",
            "Release policy remains runtime interface data; no data.db is modified.",
        ],
    }


def run_scenario(name: str, config: dict[str, Any]) -> dict[str, Any]:
    planning_ctx, planning_auditor = run_recipe(config["planning_recipe"])
    scheduling_ctx, scheduling_auditor = run_recipe(config["scheduling_recipe"])

    cycle_1_package = planning_ctx.derived.get("planning_release_package", {})
    cycle_1_view = planning_ctx.derived.get("scheduling_input_view", {})
    semantic_consistency = validate_scheduling_semantic_consistency(
        cycle_1_view,
        scheduling_ctx.derived.get("business_data"),
        **dict(config.get("semantic_consistency", {}) or {}),
    )
    changeovers = scheduling_ctx.derived.get("production_analysis", {}).get(
        "changeovers",
        {},
    )
    scheduling_feedback = feedback_from_scheduling_report(
        changeovers,
        metadata={
            "scene_id": config["scene_id"],
            "source": "planning_system_second_cycle_release_demo",
        },
    )
    next_release_policy = build_next_release_policy_from_scheduling_feedback(
        scheduling_feedback,
        cycle_1_view,
    )
    release_policy_candidates = build_release_policy_candidates_from_scheduling_feedback(
        scheduling_feedback,
        cycle_1_view,
    )
    base_objective = (
        load_recipe(config["planning_recipe"])
        .get("context", {})
        .get("inputs", {})
        .get("production", {})
        .get("planning", {})
        .get("objective", {})
    )
    governed_objective, governance_objective_mapping = (
        build_governed_planning_objective(
            base_objective,
            planning_ctx.derived.get("objective_weights"),
        )
    )
    cycle_2_planning_ctx, cycle_2_planning_auditor = run_recipe(
        config["planning_recipe"],
        planning_system_patch={
            "report_id": f"planning_system.{config['scene_id']}.cycle_2",
            "release_policy": next_release_policy,
            "production_planning_objective": governed_objective,
            "extra_biases": [bias.to_dict() for bias in scheduling_feedback.biases],
            "metadata": {
                "scene_id": config["scene_id"],
                "cycle": "cycle_2_mps_rerun",
                "advanced_application_layer": (
                    "planning_system coordinates existing DecisioCore actions; "
                    "it does not replace data_layer, objective_system, marginal_control or GOCK"
                ),
                "governed_objective_source": (
                    "cycle_1 objective_system consumption -> cycle_2 MPS objective"
                ),
            },
        },
    )
    cycle_2_package = cycle_2_planning_ctx.derived.get("planning_release_package", {})
    cycle_2_view = cycle_2_planning_ctx.derived.get("scheduling_input_view", {})

    return {
        "scenario": name,
        "scene_id": config["scene_id"],
        "planning_solution_type": (
            planning_ctx.best_solution and planning_ctx.best_solution.get("type")
        ),
        "scheduling_solution_type": (
            scheduling_ctx.best_solution and scheduling_ctx.best_solution.get("type")
        ),
        "auditor_records": {
            "planning": len(planning_auditor.records),
            "scheduling": len(scheduling_auditor.records),
        },
        "cycle_1_release": summarize_release(cycle_1_package, cycle_1_view),
        "cycle_1_consumption": planning_ctx.derived.get("planning_system_consumption"),
        "semantic_consistency": semantic_consistency,
        "scheduling_feedback": {
            "bias_count": len(scheduling_feedback.biases),
            "biases": [bias.to_dict() for bias in scheduling_feedback.biases],
            "changeover_audit_status": changeovers.get("direction_audit_status"),
            "weighted_changeover_cost": changeovers.get(
                "estimated_weighted_changeover_cost"
            ),
        },
        "cycle_2_release_policy": next_release_policy,
        "release_policy_candidates": release_policy_candidates,
        "cycle_2_governance_objective": governance_objective_mapping,
        "cycle_2_mps_rerun": {
            "rerun": True,
            "planning_solution_type": (
                cycle_2_planning_ctx.best_solution
                and cycle_2_planning_ctx.best_solution.get("type")
            ),
            "auditor_records": len(cycle_2_planning_auditor.records),
            "errors": cycle_2_planning_ctx.metadata.get("errors"),
            "bias_count": len(cycle_2_planning_ctx.derived.get("plan_biases", []) or []),
            "signal_count": len(cycle_2_planning_ctx.derived.get("plan_signals", []) or []),
            "consumption": cycle_2_planning_ctx.derived.get("planning_system_consumption"),
            "objective_override": governed_objective,
            "objective_weights": cycle_2_planning_ctx.derived.get("objective_weights"),
        },
        "cycle_2_release": summarize_release(cycle_2_package, cycle_2_view),
        "delta": {
            "task_count_delta": (
                (cycle_2_package.get("task_count") or 0)
                - (cycle_1_package.get("task_count") or 0)
            ),
            "total_quantity_delta": (
                (cycle_2_package.get("total_quantity") or 0.0)
                - (cycle_1_package.get("total_quantity") or 0.0)
            ),
            "strategy": next_release_policy.get("release_strategy"),
        },
    }


def main(argv: list[str] | None = None) -> None:
    names = list(argv or sys.argv[1:] or SCENARIOS)
    unknown = [name for name in names if name not in SCENARIOS]
    if unknown:
        raise SystemExit(f"Unknown scenario(s): {', '.join(unknown)}")

    summary = {
        "schema": "DecisioCore.examples.planning_system_second_cycle_release.v1",
        "meaning": (
            "MPS remains the coordination center: scheduling feedback becomes "
            "runtime release policy for the next planning cycle."
        ),
        "database_write": False,
        "scenarios": [run_scenario(name, SCENARIOS[name]) for name in names],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
