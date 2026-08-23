# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Run selected assembled business-scenario samples through solver trials.

The recipes in this demo have crossed the boundary from data-contract checks to
workshop planning or projection-style solver trials. Projection trials validate
the standard action chain and canonical data.db entry, while still preserving
the boundary that supply-chain, MLCLSP/backorder, and energy-aware scheduling
need more specific model bridges before being called complete.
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


SOLVER_TRIAL_RECIPES = [
    "business_sample_aerospace_surface_treatment_solver_trial",
    "business_sample_cold_formed_steel_solver_trial",
    "business_sample_plastic_tube_solver_trial",
    "business_sample_automotive_supply_chain_solver_trial",
    "business_sample_tablets_lot_sizing_solver_trial",
    "business_sample_textile_energy_scheduling_solver_trial",
    "business_constructed_automotive_paint_shop_solver_trial",
    "business_constructed_food_dairy_filling_solver_trial",
    "business_constructed_appliance_mixed_model_solver_trial",
    "business_constructed_battery_formation_aging_solver_trial",
    "business_constructed_medical_sterilization_solver_trial",
    "business_constructed_semiconductor_test_burnin_solver_trial",
    "business_extended_logistics_cold_chain_solver_trial",
    "business_extended_sheet_metal_cutting_solver_trial",
    "business_extended_pallet_container_loading_solver_trial",
    "business_extended_pharma_packaging_robot_solver_trial",
    "business_extended_electronics_smt_energy_solver_trial",
    "business_reference_stamping_shift_capacity_solver_trial",
    "business_reference_stamping_kitting_inventory_solver_trial",
    "business_reference_injection_multicolor_solver_trial",
    "business_reference_injection_circular_capacity_solver_trial",
]


def table_rows(summary: dict) -> dict:
    rows = {}
    for name, meta in summary.items():
        if isinstance(meta, dict) and "rows" in meta:
            rows[name] = meta.get("rows")
    return rows


def run_one(recipe_name: str) -> dict:
    recipe = load_recipe(recipe_name)
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)

    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
    data_contract = ctx.metadata.get("data_contract", {}).get("business_data", {})
    boundary = ctx.metadata.get("capability_boundary", {})
    analysis = ctx.derived.get("production_analysis", {})
    return {
        "recipe": recipe_name,
        "errors": ctx.metadata.get("errors", []),
        "dataset": boundary.get("dataset"),
        "status": boundary.get("status"),
        "best_type": ctx.best_solution and ctx.best_solution.get("type"),
        "solutions": len(ctx.solutions),
        "tables": table_rows(data_contract),
        "analysis": sorted(analysis.keys()),
        "audit_count": len(auditor.records),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run business-scenario solver trial demo."
    )
    parser.add_argument(
        "--limit", type=int, default=None, help="Run only first N recipes."
    )
    args = parser.parse_args()

    recipes = SOLVER_TRIAL_RECIPES[:args.limit] if args.limit is not None else SOLVER_TRIAL_RECIPES
    has_error = False
    for recipe_name in recipes:
        result = run_one(recipe_name)
        print(result)
        has_error = has_error or bool(result["errors"])

    return 1 if has_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
