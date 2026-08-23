# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Demo for MPS release package and scheduling input view.

This demo keeps the linkage boundary explicit:
MPS result is released as runtime interface data, not written back to data.db.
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


recipe = load_recipe("planning_system_injection_molding_linkage")

engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
register_recipe_capabilities(cap_reg, recipe)

ctx = context_from_recipe(recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)

release_package = ctx.derived.get("planning_release_package", {})
scheduling_view = ctx.derived.get("scheduling_input_view", {})
scheduling_binding = ctx.derived.get("scheduling_recipe_binding", {})
planning_system = ctx.derived.get("planning_system", {})

summary = {
    "errors": ctx.metadata.get("errors"),
    "solution_type": ctx.best_solution and ctx.best_solution.get("type"),
    "auditor_records": len(auditor.records),
    "release_package": {
        "schema": release_package.get("schema"),
        "id": release_package.get("id"),
        "scene_id": release_package.get("scene_id"),
        "task_count": release_package.get("task_count"),
        "total_quantity": release_package.get("total_quantity"),
        "validation": release_package.get("validation"),
        "sample_tasks": release_package.get("tasks", [])[:5],
    },
    "scheduling_input_view": {
        "schema": scheduling_view.get("schema"),
        "id": scheduling_view.get("id"),
        "task_count": scheduling_view.get("task_count"),
        "required_objects": scheduling_view.get("required_objects"),
        "policy": scheduling_view.get("policy"),
    },
    "scheduling_recipe_binding": {
        "schema": scheduling_binding.get("schema"),
        "status": scheduling_binding.get("status"),
        "recipe_name": scheduling_binding.get("recipe_name"),
        "recipe_path": scheduling_binding.get("recipe_path"),
        "data_source": scheduling_binding.get("data_source"),
        "engine_type": scheduling_binding.get("engine_type"),
        "validation": scheduling_binding.get("validation"),
    },
    "planning_system": {
        "plan_bias_count": len(planning_system.get("plan_biases", [])),
        "plan_signal_count": len(planning_system.get("plan_signals", [])),
        "release_package_status": ctx.metadata.get("planning_system", {}).get("release_package_status"),
        "release_task_count": ctx.metadata.get("planning_system", {}).get("release_task_count"),
        "scheduling_binding_status": ctx.metadata.get("planning_system", {}).get("scheduling_binding_status"),
        "scheduling_binding_recipe": ctx.metadata.get("planning_system", {}).get("scheduling_binding_recipe"),
        "consumption": ctx.derived.get("planning_system_consumption"),
        "objective_weights": ctx.derived.get("objective_weights"),
    },
}

print(json.dumps(summary, ensure_ascii=False, indent=2))
