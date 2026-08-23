# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Run multiple ScenarioLibrary datasets through the workshop full chain.

This demo exercises the same end-to-end path for several independent datasets:
standard SQLite data mapping, business-data loading, capability assembly,
standard-action orchestration, GOCK workshop solving, solution selection, and
business evaluation. It intentionally keeps solver settings small so the demo
is a repeatable integration check rather than a stress test.
"""

from pathlib import Path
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


RECIPES = [
    "scenario_library_capacity_planning",
    "industry_automotive_master_production_plan",
    "industry_battery_master_production_plan",
    "industry_automotive_capacity_planning",
    "industry_battery_capacity_planning_peak",
    "industry_food_inventory_replenishment",
]


def run_one(recipe_name: str) -> dict:
    recipe = load_recipe(recipe_name)
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)

    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
    data_contract = ctx.metadata.get("data_contract", {}).get("business_data", {})
    analysis = ctx.derived.get("production_analysis", {})

    return {
        "recipe": recipe_name,
        "errors": ctx.metadata.get("errors", []),
        "best_type": ctx.best_solution and ctx.best_solution.get("type"),
        "solution_count": len(ctx.solutions),
        "analysis_keys": sorted(analysis.keys()),
        "tables": {name: meta.get("rows") for name, meta in data_contract.items()},
        "audit_count": len(auditor.records),
    }


if __name__ == "__main__":
    for result in [run_one(name) for name in RECIPES]:
        print(result)
