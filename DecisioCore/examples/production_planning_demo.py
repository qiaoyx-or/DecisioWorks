# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Demo for the Workshop production-planning capability chain."""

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


recipe = load_recipe("production_planning")

engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
register_recipe_capabilities(cap_reg, recipe)

ctx = context_from_recipe(recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)

print(ctx.metadata.get("errors"))
print(ctx.best_solution and ctx.best_solution.get("type"))
print(len(auditor.records))

# Planning evaluation separates business-facing demand/capacity statistics from
# exact objective-material auditing. job_bias is strictly reconstructable from
# cumulative delivery bias; waittime remains an authoritative GOCK model value.
planning = ctx.derived.get("production_analysis", {}).get("planning")
if planning:
    demand = planning["demand"]
    capacity = planning["capacity"]
    job_bias = planning["objective_material_audit"].get("job_bias", {})
    waittime = planning["objective_material_audit"].get("waittime", {})
    summary = {
        "material_presence_complete": planning.get(
            "material_presence_complete"
        ),
        "business_reconstruction_complete": planning.get(
            "business_reconstruction_complete"
        ),
        "verified_materials_passed": planning.get(
            "verified_materials_passed"
        ),
        "objective_audit_status": planning.get("objective_audit_status"),
        "objective_audit_passed": planning.get("objective_audit_passed"),
        "missing_objective_materials": planning.get(
            "missing_objective_materials"
        ),
        "unverified_objective_materials": planning.get(
            "unverified_objective_materials"
        ),
        "demand": {
            key: demand[key] for key in (
                "total_demand", "total_output", "fulfilment_rate",
                "final_shortage_quantity", "final_surplus_quantity",
                "cumulative_shortage_quantity",
                "cumulative_surplus_quantity", "objective_units",
            )
        },
        "capacity": {
            key: capacity[key] for key in (
                "available_capacity", "processing_load",
                "planned_load_with_setup_wait", "setup_wait_load_increment",
                "idle_capacity", "overload_quantity", "overloaded_cells",
                "utilization",
            )
        },
        "job_bias_audit": job_bias,
        "waittime_audit": waittime,
        "gock_weighted_objective": planning.get("gock_weighted_objective"),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
