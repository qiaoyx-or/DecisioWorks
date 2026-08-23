# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Demo for MPS release -> scheduling recipe -> scheduling feedback.

This is the first concrete planning-system engineering chain:

MPS result
    -> PlanReleasePackage
    -> SchedulingInputView
    -> SchedulingRecipeBinding
    -> circular-sequence scheduling
    -> scheduling changeover PlanBias feedback

All handoff data stays runtime-only.  No data.db file is modified.
"""

from pathlib import Path
import json
import sys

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
    PlanningSystemRouter,
    build_next_release_policy_from_scheduling_feedback,
    build_release_package,
    build_scheduling_input_view,
    feedback_from_scheduling_report,
    validate_scheduling_semantic_consistency,
)


def run_recipe(recipe_name: str):
    recipe = load_recipe(recipe_name)
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)
    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
    return ctx, auditor


planning_ctx, planning_auditor = run_recipe("planning_system_injection_molding_linkage")
scheduling_ctx, scheduling_auditor = run_recipe(
    "planning_system_injection_molding_release_scheduling"
)

release_package = planning_ctx.derived.get("planning_release_package", {})
scheduling_view = planning_ctx.derived.get("scheduling_input_view", {})
scheduling_binding = planning_ctx.derived.get("scheduling_recipe_binding", {})
planning_consumption = planning_ctx.derived.get("planning_system_consumption", {})
semantic_consistency = validate_scheduling_semantic_consistency(
    scheduling_view,
    scheduling_ctx.derived.get("business_data"),
)
changeovers = scheduling_ctx.derived.get("production_analysis", {}).get(
    "changeovers",
    {},
)
scheduling_feedback = feedback_from_scheduling_report(
    changeovers,
    metadata={
        "scene_id": release_package.get("scene_id"),
        "source": "planning_system_release_scheduling_chain_demo",
    },
)
scheduling_report = PlanningSystemRouter().build_report(
    scheduling_feedback,
    report_id="planning_system.scheduling_feedback",
    metadata={
        "scene_id": release_package.get("scene_id"),
        "source": "production_scheduling.changeovers",
    },
)
next_release_policy = build_next_release_policy_from_scheduling_feedback(
    scheduling_feedback,
    scheduling_view,
)
planning_result = (
    planning_ctx.derived.get("planning_result:workshop")
    or planning_ctx.derived.get("planning_result")
    or []
)
business_data = planning_ctx.derived.get("business_data")
next_release_package_obj = build_release_package(
    planning_result,
    business_data,
    scene_id=release_package.get("scene_id") or "injection_molding_linkage_base",
    package_id=f"{release_package.get('scene_id') or 'scene'}.next_cycle_release",
    source="next_cycle_from_scheduling_feedback",
    release_policy=next_release_policy,
    metadata={
        "source_feedback_id": next_release_policy.get("source_feedback_id"),
        "business_meaning": "SCHEDULE_FEEDBACK drives a candidate next-cycle MPS release policy",
    },
)
next_release_package = next_release_package_obj.to_dict()
next_scheduling_view = build_scheduling_input_view(next_release_package_obj).to_dict()

summary = {
    "errors": {
        "planning": planning_ctx.metadata.get("errors"),
        "scheduling": scheduling_ctx.metadata.get("errors"),
    },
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
    "release_package": {
        "id": release_package.get("id"),
        "scene_id": release_package.get("scene_id"),
        "task_count": release_package.get("task_count"),
        "total_quantity": release_package.get("total_quantity"),
        "validation": release_package.get("validation"),
        "sample_tasks": release_package.get("tasks", [])[:5],
    },
    "scheduling_input_view": {
        "id": scheduling_view.get("id"),
        "task_count": scheduling_view.get("task_count"),
        "required_objects": scheduling_view.get("required_objects"),
        "policy": scheduling_view.get("policy"),
    },
    "scheduling_recipe_binding": {
        "status": scheduling_binding.get("status"),
        "recipe_name": scheduling_binding.get("recipe_name"),
        "recipe_path": scheduling_binding.get("recipe_path"),
        "data_source": scheduling_binding.get("data_source"),
        "engine_type": scheduling_binding.get("engine_type"),
        "validation": scheduling_binding.get("validation"),
    },
    "planning_consumption": planning_consumption,
    "planning_objective_weights": planning_ctx.derived.get("objective_weights"),
    "semantic_consistency": semantic_consistency,
    "scheduling_changeovers": {
        "direction_audit_status": changeovers.get("direction_audit_status"),
        "direction_audit_passed": changeovers.get("direction_audit_passed"),
        "estimated_weighted_changeover_cost": changeovers.get(
            "estimated_weighted_changeover_cost"
        ),
        "gock_weighted_changeover_cost": changeovers.get(
            "gock_weighted_changeover_cost"
        ),
        "audit_weighted_delta": changeovers.get("audit_weighted_delta"),
        "materials": {
            material: {
                "direction": item.get("direction"),
                "property": item.get("property"),
                "observed_objective_units": item.get(
                    "observed_objective_units"
                ),
                "gock_material_value": item.get("gock_material_value"),
                "weighted_delta": item.get("weighted_delta"),
                "matches": item.get("matches"),
            }
            for material, item in dict(
                changeovers.get("objective_material_audit", {}) or {}
            ).items()
        },
    },
    "scheduling_feedback": {
        "bias_count": len(scheduling_feedback.biases),
        "biases": [bias.to_dict() for bias in scheduling_feedback.biases],
        "signal_count": len(scheduling_report.generated_signals),
        "signals": [
            signal.to_dict() for signal in scheduling_report.generated_signals
        ],
    },
    "next_cycle_release": {
        "policy": next_release_policy,
        "task_count": next_release_package.get("task_count"),
        "total_quantity": next_release_package.get("total_quantity"),
        "validation": next_release_package.get("validation"),
        "required_objects": next_scheduling_view.get("required_objects"),
    },
}

print(json.dumps(summary, ensure_ascii=False, indent=2))
