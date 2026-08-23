# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Run generated same-scene multi-instance industry recipes.

The demo is used to verify a full chain for constructed business-semantic
datasets:

data.db -> data_layer -> capability -> standard actions -> GOCK -> analysis.

Unlike the baseline industry matrix demos, this file discovers
``industry_multi_*`` recipes automatically. That makes it suitable for ongoing
dataset expansion where the same scenario and same business type may contain
multiple data instances.
"""

from __future__ import annotations

import argparse
import json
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


RECIPE_DIR = Path(__file__).resolve().parent / "agent_recipes"


def discover_recipes(business: str) -> list[str]:
    recipes = []
    for path in sorted(RECIPE_DIR.glob("industry_multi_*.yaml")):
        name = path.stem
        if business == "mps" and "_mps_" not in name:
            continue
        if business == "scheduling" and "_scheduling_" not in name:
            continue
        recipes.append(name)
    return recipes


def run_one(recipe_name: str) -> dict:
    recipe = load_recipe(recipe_name)
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)

    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)

    analysis = ctx.derived.get("production_analysis", {})
    planning = analysis.get("planning", {})
    changeovers = analysis.get("changeovers", {})
    data_contract = ctx.metadata.get("data_contract", {}).get("business_data", {})
    errors = ctx.metadata.get("errors", [])

    return {
        "recipe": recipe_name,
        "errors": errors,
        "ok": not bool(errors),
        "best_type": ctx.best_solution and ctx.best_solution.get("type"),
        "solution_count": len(ctx.solutions),
        "analysis_keys": sorted(analysis.keys()),
        "objective_audit_status": planning.get("objective_audit_status"),
        "fulfilment_rate": planning.get("demand", {}).get("fulfilment_rate"),
        "utilization": planning.get("capacity", {}).get("utilization"),
        "direction_audit_passed": changeovers.get("direction_audit_passed"),
        "sequence_changes": changeovers.get("sequence", {}).get("changes"),
        "circular_changes": changeovers.get("circular", {}).get("changes"),
        "tables": {name: meta.get("rows") for name, meta in data_contract.items()},
        "audit_count": len(auditor.records),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run generated same-scene multi-instance industry recipes."
    )
    parser.add_argument(
        "--business",
        choices=["all", "mps", "scheduling"],
        default="all",
        help="Select recipe group.",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--recipe",
        action="append",
        default=None,
        help="Run an explicit recipe name. Can be passed multiple times.",
    )
    parser.add_argument(
        "--json-summary",
        type=Path,
        default=None,
        help="Optional path to write machine-readable summary.",
    )
    args = parser.parse_args()

    recipes = args.recipe or discover_recipes(args.business)
    if args.limit is not None:
        recipes = recipes[: args.limit]

    results = []
    failed = False
    for recipe_name in recipes:
        result = run_one(recipe_name)
        print(result)
        results.append(result)
        failed = failed or not result["ok"]

    summary = {
        "recipe_count": len(recipes),
        "ok_count": sum(1 for item in results if item["ok"]),
        "failed_count": sum(1 for item in results if not item["ok"]),
        "results": results,
    }
    if args.json_summary:
        args.json_summary.parent.mkdir(parents=True, exist_ok=True)
        args.json_summary.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
