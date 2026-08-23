# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Run DecisioWorks important example-topic recipes.

The demo concentrates examples that are important for explaining DecisioWorks
business semantics:

1. shift and maintenance capacity semantics;
2. planning-level shared bottleneck resources;
3. FineTune adjustment around an existing plan.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from toolkit import create_standard_engine
from recipe_loader import (
    context_from_recipe,
    load_recipe,
    pipeline_from_recipe,
    register_recipe_capabilities,
)


IMPORTANT_EXAMPLE_RECIPES = [
    "example_shift_maintenance_planning",
    "example_shared_resource_planning",
    "example_finetune_planning",
]


def compact(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): compact(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [compact(item) for item in value]
    if hasattr(value, "to_dict"):
        try:
            if hasattr(value, "columns"):
                return value.to_dict(orient="records")[:5]
            return compact(value.to_dict())
        except Exception:
            return str(value)
    return str(value)


def run_recipe(recipe_name: str) -> dict[str, Any]:
    recipe = load_recipe(recipe_name)
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)
    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)

    production_meta = ctx.metadata.get("production", {})
    analysis = ctx.derived.get("production_analysis", {})
    return {
        "recipe": recipe_name,
        "title": ((recipe.get("context") or {}).get("metadata") or {}).get("example_topic", {}).get("title"),
        "errors": ctx.metadata.get("errors", []),
        "best_type": ctx.best_solution and ctx.best_solution.get("type"),
        "solution_count": len(ctx.solutions),
        "analysis_keys": sorted(analysis.keys()) if isinstance(analysis, dict) else [],
        "shared_resource": compact(analysis.get("shared_resource") if isinstance(analysis, dict) else {}),
        "finetune": compact(production_meta.get("finetune", {})),
        "objective_material_status": compact(production_meta.get("objective_material_status", {})),
        "audit_count": len(auditor.records),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run important DecisioWorks example topics.")
    parser.add_argument("--recipe", action="append", choices=IMPORTANT_EXAMPLE_RECIPES)
    args = parser.parse_args()

    recipes = args.recipe or IMPORTANT_EXAMPLE_RECIPES
    results = [run_recipe(recipe) for recipe in recipes]
    print(json.dumps({"results": results}, ensure_ascii=False, indent=2))
    return 1 if any(item["errors"] for item in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
