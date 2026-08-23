# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Demo for the generated ScenarioLibrary procurement data contract."""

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


recipe = load_recipe("scenario_library_procurement_data_contract")

engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
register_recipe_capabilities(cap_reg, recipe)

ctx = context_from_recipe(recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)

summary = ctx.metadata.get("data_contract", {}).get("business_data", {})
key_rows = {
    name: summary.get(name, {}).get("rows")
    for name in ("material", "demand", "kitting", "bom")
}

print(ctx.metadata.get("errors"))
print(key_rows)
print(ctx.metadata.get("capability_boundary", {}))
print(len(auditor.records))
