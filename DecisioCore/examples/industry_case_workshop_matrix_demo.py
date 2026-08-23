# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Run additional industry-case datasets through the workshop full chain.

This demo extends ScenarioLibrary coverage across more industries and business
types. Each case follows the same chain:

data.db -> data_layer -> workshop capability -> standard actions -> GOCK -> evaluation.

The default case list is deliberately moderate so it can be used as a repeatable
integration check. Use ``--all`` to include every listed recipe.
"""

from __future__ import annotations

import argparse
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


DEFAULT_RECIPES = [
    "industry_apparel_master_production_plan",
    "industry_electronics_master_production_plan",
    "industry_home_appliance_master_production_plan",
    "industry_stamping_workshop_master_production_plan",
    "industry_vehicle_production_master_production_plan",
    "industry_injection_molding_master_production_plan",
]

EXTENDED_RECIPES = [
    "industry_apparel_master_production_plan_disruption",
    "industry_apparel_master_production_plan_peak_season",
    "industry_automotive_master_production_plan",
    "industry_automotive_master_production_plan_disruption",
    "industry_automotive_master_production_plan_peak_season",
    "industry_battery_cell_master_production_plan",
    "industry_battery_cell_master_production_plan_disruption",
    "industry_battery_cell_master_production_plan_peak_season",
    "industry_battery_master_production_plan",
    "industry_battery_master_production_plan_disruption",
    "industry_battery_master_production_plan_peak_season",
    "industry_electronics_master_production_plan_disruption",
    "industry_electronics_master_production_plan_peak_season",
    "industry_equipment_manufacturing_master_production_plan",
    "industry_equipment_manufacturing_master_production_plan_disruption",
    "industry_equipment_manufacturing_master_production_plan_peak_season",
    "industry_food_beverage_master_production_plan",
    "industry_food_beverage_master_production_plan_disruption",
    "industry_food_beverage_master_production_plan_peak_season",
    "industry_home_appliance_master_production_plan_disruption",
    "industry_home_appliance_master_production_plan_peak_season",
    "industry_injection_molding_master_production_plan_disruption",
    "industry_injection_molding_master_production_plan_peak_season",
    "industry_medical_device_master_production_plan",
    "industry_medical_device_master_production_plan_disruption",
    "industry_medical_device_master_production_plan_peak_season",
    "industry_precision_machining_master_production_plan",
    "industry_precision_machining_master_production_plan_disruption",
    "industry_precision_machining_master_production_plan_peak_season",
    "industry_stamping_workshop_master_production_plan_disruption",
    "industry_stamping_workshop_master_production_plan_peak_season",
    "industry_vehicle_production_master_production_plan_disruption",
    "industry_vehicle_production_master_production_plan_peak_season",
    "industry_apparel_capacity_planning",
    "industry_automotive_capacity_planning",
    "industry_battery_capacity_planning_peak",
    "industry_battery_cell_capacity_planning",
    "industry_equipment_manufacturing_capacity_planning",
    "industry_food_beverage_capacity_planning",
    "industry_home_appliance_capacity_planning",
    "industry_injection_molding_capacity_planning",
    "industry_precision_machining_capacity_planning",
    "industry_stamping_workshop_capacity_planning",
    "industry_vehicle_production_capacity_planning",
    "industry_apparel_inventory_replenishment",
    "industry_food_inventory_replenishment",
    "industry_medical_device_inventory_replenishment",
]


def run_one(recipe_name: str) -> dict:
    recipe = load_recipe(recipe_name)
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)

    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
    data_contract = ctx.metadata.get("data_contract", {}).get("business_data", {})
    analysis = ctx.derived.get("production_analysis", {})
    planning = analysis.get("planning", {})
    return {
        "recipe": recipe_name,
        "errors": ctx.metadata.get("errors", []),
        "best_type": ctx.best_solution and ctx.best_solution.get("type"),
        "solution_count": len(ctx.solutions),
        "analysis_keys": sorted(analysis.keys()),
        "objective_audit_status": planning.get("objective_audit_status"),
        "fulfilment_rate": planning.get("demand", {}).get("fulfilment_rate"),
        "utilization": planning.get("capacity", {}).get("utilization"),
        "tables": {name: meta.get("rows") for name, meta in data_contract.items()},
        "audit_count": len(auditor.records),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run industry-case workshop matrix demo."
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run default plus previously verified recipes."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Run only the first N selected recipes."
    )
    args = parser.parse_args()

    recipes = list(DEFAULT_RECIPES)
    if args.all:
        recipes.extend(EXTENDED_RECIPES)
    if args.limit is not None:
        recipes = recipes[:args.limit]

    has_error = False
    for recipe_name in recipes:
        result = run_one(recipe_name)
        print(result)
        has_error = has_error or bool(result["errors"])

    return 1 if has_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
