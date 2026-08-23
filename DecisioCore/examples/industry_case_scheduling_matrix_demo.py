# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Run industry-case job-scheduling datasets through circular-sequence chains.

The recipes in this demo are intentionally bounded access-chain recipes. They
verify that mapped ``data.db`` contracts can enter DecisioCore's standard
actions and the circular-sequence adapter. Scenario-specific changeover
objectives should be added after business-property semantics are confirmed.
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
    "industry_apparel_job_scheduling_baseline",
    "industry_automotive_job_scheduling_baseline",
    "industry_battery_cell_job_scheduling_baseline",
    "industry_battery_job_scheduling_baseline",
    "industry_electronics_job_scheduling_baseline",
    "industry_equipment_manufacturing_job_scheduling_baseline",
    "industry_food_beverage_job_scheduling_baseline",
    "industry_home_appliance_job_scheduling_baseline",
]

EXTENDED_RECIPES = [
    "industry_apparel_job_scheduling_disruption",
    "industry_apparel_job_scheduling_peak_season",
    "industry_automotive_job_scheduling_disruption",
    "industry_automotive_job_scheduling_peak_season",
    "industry_battery_cell_job_scheduling_disruption",
    "industry_battery_cell_job_scheduling_peak_season",
    "industry_battery_job_scheduling_disruption",
    "industry_battery_job_scheduling_peak_season",
    "industry_electronics_job_scheduling_disruption",
    "industry_electronics_job_scheduling_peak_season",
    "industry_equipment_manufacturing_job_scheduling_disruption",
    "industry_equipment_manufacturing_job_scheduling_peak_season",
    "industry_food_beverage_job_scheduling_disruption",
    "industry_food_beverage_job_scheduling_peak_season",
    "industry_home_appliance_job_scheduling_disruption",
    "industry_home_appliance_job_scheduling_peak_season",
    "industry_injection_molding_job_scheduling_baseline",
    "industry_injection_molding_job_scheduling_disruption",
    "industry_injection_molding_job_scheduling_peak_season",
    "industry_medical_device_job_scheduling_baseline",
    "industry_medical_device_job_scheduling_disruption",
    "industry_medical_device_job_scheduling_peak_season",
    "industry_precision_machining_job_scheduling_baseline",
    "industry_precision_machining_job_scheduling_disruption",
    "industry_precision_machining_job_scheduling_peak_season",
    "industry_stamping_workshop_job_scheduling_baseline",
    "industry_stamping_workshop_job_scheduling_disruption",
    "industry_stamping_workshop_job_scheduling_peak_season",
    "industry_vehicle_production_job_scheduling_baseline",
    "industry_vehicle_production_job_scheduling_disruption",
    "industry_vehicle_production_job_scheduling_peak_season",
]


def run_one(recipe_name: str) -> dict:
    recipe = load_recipe(recipe_name)
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)
    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
    analysis = ctx.derived.get("production_analysis", {})
    changeovers = analysis.get("changeovers", {})
    data_contract = ctx.metadata.get("data_contract", {}).get("business_data", {})
    return {
        "recipe": recipe_name,
        "errors": ctx.metadata.get("errors", []),
        "best_type": ctx.best_solution and ctx.best_solution.get("type"),
        "solution_count": len(ctx.solutions),
        "analysis_keys": sorted(analysis.keys()),
        "direction_audit_passed": changeovers.get("direction_audit_passed"),
        "sequence_changes": changeovers.get("sequence", {}).get("changes"),
        "circular_changes": changeovers.get("circular", {}).get("changes"),
        "tables": {name: meta.get("rows") for name, meta in data_contract.items()},
        "audit_count": len(auditor.records),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run industry-case circular-sequence scheduling matrix demo."
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run default plus extended job-scheduling access-chain recipes.",
    )
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    recipes = list(DEFAULT_RECIPES)
    if args.all:
        recipes.extend(EXTENDED_RECIPES)
    if args.limit is not None:
        recipes = recipes[:args.limit]

    failed = False
    for recipe_name in recipes:
        result = run_one(recipe_name)
        print(result)
        failed = failed or bool(result["errors"])

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
