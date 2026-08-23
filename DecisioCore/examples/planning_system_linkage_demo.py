# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Demo for MPS-centered planning-system linkage.

This demo first runs the normal production-planning chain.  After
``SOLUTION_EVALUATION`` produces MPS analysis, the ``IMPACT_ANALYSIS``
action derives ``PlanBias`` and routes it to plan-linkage nodes.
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


recipe = load_recipe("planning_system_linkage")

engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
register_recipe_capabilities(cap_reg, recipe)

ctx = context_from_recipe(recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)

print(ctx.metadata.get("errors"))
print(ctx.best_solution and ctx.best_solution.get("type"))
print(len(auditor.records))

planning_system = ctx.derived.get("planning_system", {})
linkage_report = planning_system.get("linkage_report", {})
summary = {
    "schema": linkage_report.get("schema"),
    "anchor_node": linkage_report.get("anchor_node"),
    "impact": linkage_report.get("impact"),
    "affected_nodes": linkage_report.get("affected_nodes"),
    "recommended_next_steps": linkage_report.get("recommended_next_steps"),
    "plan_bias_count": len(planning_system.get("plan_biases", [])),
    "plan_signal_count": len(planning_system.get("plan_signals", [])),
}

print(json.dumps(summary, ensure_ascii=False, indent=2))
