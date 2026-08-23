# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Automotive-parts demo for MPS-centered planning-system linkage.

The demo uses ``planning_linkage_base/automotive_parts_linkage_base`` as a
same-scene business-data foundation.  It runs MPS first, then converts the
analysis report into PlanBias and PlanSignal objects for procurement linkage,
capacity planning, scheduling release, inventory, and later disturbance flow.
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


recipe = load_recipe("planning_system_automotive_linkage")

engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
register_recipe_capabilities(cap_reg, recipe)

ctx = context_from_recipe(recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)

planning_system = ctx.derived.get("planning_system", {})
linkage_report = planning_system.get("linkage_report", {})
impact = linkage_report.get("impact", {})
signals = planning_system.get("plan_signals", [])
planning_analysis = ctx.derived.get("production_analysis", {}).get("planning", {})

summary = {
    "errors": ctx.metadata.get("errors"),
    "solution_type": ctx.best_solution and ctx.best_solution.get("type"),
    "auditor_records": len(auditor.records),
    "planning_demand": planning_analysis.get("demand", {}),
    "planning_capacity": planning_analysis.get("capacity", {}),
    "planning_system": {
        "schema": linkage_report.get("schema"),
        "anchor_node": linkage_report.get("anchor_node"),
        "impact": impact,
        "affected_nodes": linkage_report.get("affected_nodes"),
        "recommended_next_steps": linkage_report.get("recommended_next_steps"),
        "plan_bias_count": len(planning_system.get("plan_biases", [])),
        "plan_signal_count": len(signals),
        "signal_examples": signals[:5],
    },
}

print(json.dumps(summary, ensure_ascii=False, indent=2))
