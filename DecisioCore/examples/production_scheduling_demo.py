# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Demo for the Circular Sequence production scheduling capability chain."""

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


recipe = load_recipe("production_scheduling")

engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
register_recipe_capabilities(cap_reg, recipe)

ctx = context_from_recipe(recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)

print(ctx.metadata.get("errors"))
print(ctx.best_solution and ctx.best_solution.get("type"))
print(len(auditor.records))

# The audit separates horizontal sequence changes from vertical cross-cycle
# changes and verifies both against the solved GOCK objective materials.
changeovers = ctx.derived.get("production_analysis", {}).get("changeovers")
if changeovers:
    configured = changeovers["configured"]
    summary = {
        "direction_audit_complete": changeovers.get(
            "direction_audit_complete"
        ),
        "direction_audit_status": changeovers.get("direction_audit_status"),
        "direction_audit_passed": changeovers.get("direction_audit_passed"),
        "missing_objective_materials": changeovers.get(
            "missing_objective_materials"
        ),
        "estimated_weighted_changeover_cost": changeovers[
            "estimated_weighted_changeover_cost"
        ],
        "gock_weighted_changeover_cost": changeovers.get(
            "gock_weighted_changeover_cost"
        ),
        "audit_weighted_delta": changeovers.get("audit_weighted_delta"),
        "materials": {
            material: {
                "direction": item["direction"],
                "property": item["property"],
                "observed_objective_units": item[
                    "observed_objective_units"
                ],
                "gock_material_value": item["gock_material_value"],
                "observed_delta": item["observed_delta"],
                "weighted_delta": item["weighted_delta"],
                "matches": item["matches"],
            }
            for material, item in changeovers.get(
                "objective_material_audit", {}
            ).items()
        },
        "sequence": {
            "property": configured["sequence"]["property"],
            "mode": configured["sequence"]["mode"],
            **{
                key: configured["sequence"]["all_states"][key]
                for key in (
                    "changes", "product_to_product_changes",
                    "empty_transitions", "objective_units",
                )
            },
        },
        "circular": {
            "property": configured["circular"]["property"],
            "mode": configured["circular"]["mode"],
            **{
                key: configured["circular"]["all_states"][key]
                for key in (
                    "changes", "product_to_product_changes",
                    "empty_transitions", "objective_units",
                )
            },
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
