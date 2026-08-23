# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Run assembled business-scenario samples through data-acquisition contracts.

These samples are intentionally data-contract-only. They verify that
BusinessScenarioDataLibrary assembled prototypes can enter the standard action
pipeline without pretending that a solver model has already been selected.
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


BUSINESS_SAMPLE_RECIPES = [
    "business_sample_automotive_supply_chain_data_contract",
    "business_sample_tablets_lot_sizing_data_contract",
    "business_sample_aerospace_surface_treatment_data_contract",
    "business_sample_cold_formed_steel_lot_sizing_data_contract",
    "business_sample_plastic_tube_lot_sizing_data_contract",
    "business_sample_textile_energy_scheduling_data_contract",
    "business_constructed_automotive_paint_shop_data_contract",
    "business_constructed_battery_formation_aging_data_contract",
    "business_constructed_medical_sterilization_data_contract",
    "business_constructed_food_dairy_filling_data_contract",
    "business_constructed_semiconductor_test_burnin_data_contract",
    "business_constructed_appliance_mixed_model_data_contract",
    "business_extended_logistics_cold_chain_data_contract",
    "business_extended_sheet_metal_cutting_data_contract",
    "business_extended_pallet_container_loading_data_contract",
    "business_extended_pharma_packaging_robot_data_contract",
    "business_extended_electronics_smt_energy_data_contract",
    "business_reference_stamping_shift_capacity_data_contract",
    "business_reference_stamping_kitting_inventory_data_contract",
    "business_reference_injection_multicolor_data_contract",
    "business_reference_injection_circular_capacity_data_contract",
]


def table_rows(summary: dict) -> dict:
    """Return row counts for table-level entries in a data-contract summary."""

    rows = {}
    for name, meta in summary.items():
        if name == "tables":
            continue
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
    return {
        "recipe": recipe_name,
        "errors": ctx.metadata.get("errors", []),
        "business_type": boundary.get("business_type"),
        "dataset": boundary.get("dataset"),
        "status": boundary.get("status"),
        "tables": table_rows(data_contract),
        "audit_count": len(auditor.records),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run business-sample data-contract demo."
    )
    parser.add_argument(
        "--limit", type=int, default=None, help="Run only first N recipes."
    )
    args = parser.parse_args()

    recipes = BUSINESS_SAMPLE_RECIPES[:args.limit] if args.limit is not None else BUSINESS_SAMPLE_RECIPES
    has_error = False
    for recipe_name in recipes:
        result = run_one(recipe_name)
        print(result)
        has_error = has_error or bool(result["errors"])

    return 1 if has_error else 0


if __name__ == "__main__":
    raise SystemExit(main())

