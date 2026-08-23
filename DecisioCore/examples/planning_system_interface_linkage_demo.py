# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Interface-level planning-system linkage demonstration.

This demo closes the explicit engineering boundary for nodes that are not yet
solved by GOCK.  MPS and local scheduling can be solved by current engines; the
procurement, inventory, kitting and capacity-planning nodes are exposed as
runtime linkage interfaces through PlanBias/PlanSignal.

No ``data.db`` is mutated.  The result is a JSON-safe description of which
plan nodes are fully closed by engines, which nodes are interface-level
contracts, and which signals carry the next integration work.
"""

from __future__ import annotations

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
from planning_system import contracts_summary


SCENARIOS = {
    "injection": {
        "scene_id": "injection_molding_linkage_base",
        "recipe": "planning_system_injection_molding_linkage",
    },
    "automotive": {
        "scene_id": "automotive_parts_linkage_base",
        "recipe": "planning_system_automotive_linkage",
    },
    "electronics": {
        "scene_id": "electronics_assembly_linkage_base",
        "recipe": "planning_system_electronics_assembly_linkage",
    },
}

NODE_CLOSURE = {
    "master_production_plan": "engine_closed",
    "production_scheduling": "engine_closed_when_bound_to_release_view",
    "objective_system": "governance_consumed",
    "marginal_control": "governance_consumed",
    "procurement_linkage": "interface_level",
    "kitting_analysis": "interface_level",
    "capacity_planning": "interface_level",
    "inventory_replenishment": "interface_level",
    "disturbance_response": "interface_level",
    "demand_planning": "interface_level",
    "production_execution": "interface_level",
}


def _run_recipe(recipe_name: str):
    recipe = load_recipe(recipe_name)
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_recipe_capabilities(cap_reg, recipe)
    ctx = context_from_recipe(recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
    return ctx, auditor


def _group_signals(signals: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for signal in signals:
        target = str(signal.get("target_node") or "unknown")
        bucket = grouped.setdefault(target, {
            "signal_count": 0,
            "signal_types": [],
            "bias_ids": [],
            "standard_objects": [],
            "examples": [],
        })
        bucket["signal_count"] += 1
        if signal.get("signal_type") not in bucket["signal_types"]:
            bucket["signal_types"].append(signal.get("signal_type"))
        for bias_id in signal.get("bias_ids", []) or []:
            if bias_id not in bucket["bias_ids"]:
                bucket["bias_ids"].append(bias_id)
        for standard_object in signal.get("standard_objects", []) or []:
            if standard_object not in bucket["standard_objects"]:
                bucket["standard_objects"].append(standard_object)
        if len(bucket["examples"]) < 2:
            bucket["examples"].append({
                "id": signal.get("id"),
                "description": signal.get("description"),
                "recommended_action": signal.get("recommended_action"),
            })
    return grouped


def _contract_index() -> dict[str, dict[str, Any]]:
    return {
        item["node"]: item
        for item in contracts_summary().get("nodes", [])
    }


def run_scenario(name: str, config: dict[str, str]) -> dict[str, Any]:
    ctx, auditor = _run_recipe(config["recipe"])
    planning_system = ctx.derived.get("planning_system", {})
    signals = list(planning_system.get("plan_signals", []) or [])
    biases = list(planning_system.get("plan_biases", []) or [])
    grouped = _group_signals(signals)
    contracts = _contract_index()

    node_summary = {}
    for node, contract in contracts.items():
        node_summary[node] = {
            "business_view": contract.get("business_view"),
            "closure_status": NODE_CLOSURE.get(node, "interface_level"),
            "role": contract.get("role"),
            "standard_objects": contract.get("standard_objects", []),
            "primary_inputs": contract.get("primary_inputs", []),
            "produced_biases": contract.get("produced_biases", []),
            "signal_summary": grouped.get(node, {
                "signal_count": 0,
                "signal_types": [],
                "bias_ids": [],
                "standard_objects": [],
                "examples": [],
            }),
        }

    return {
        "scenario": name,
        "scene_id": config["scene_id"],
        "recipe": config["recipe"],
        "solution_type": ctx.best_solution and ctx.best_solution.get("type"),
        "auditor_records": len(auditor.records),
        "errors": ctx.metadata.get("errors"),
        "bias_count": len(biases),
        "signal_count": len(signals),
        "consumption": ctx.derived.get("planning_system_consumption"),
        "node_summary": node_summary,
        "interface_boundary": {
            "database_write": False,
            "plan_bias_storage": "runtime_interface_data",
            "closed_by_current_engines": [
                "master_production_plan",
                "production_scheduling",
            ],
            "interface_level_nodes": [
                node for node, status in NODE_CLOSURE.items()
                if status == "interface_level"
            ],
            "governance_nodes": [
                "objective_system",
                "marginal_control",
            ],
        },
    }


def main(argv: list[str] | None = None) -> None:
    names = list(argv or sys.argv[1:] or SCENARIOS)
    unknown = [name for name in names if name not in SCENARIOS]
    if unknown:
        raise SystemExit(f"Unknown scenario(s): {', '.join(unknown)}")

    summary = {
        "schema": "DecisioCore.examples.planning_system_interface_linkage.v1",
        "meaning": (
            "MPS and scheduling are engine-backed; procurement, inventory, "
            "kitting and capacity-planning are exposed as runtime linkage "
            "interfaces until external/customer strategies consume them."
        ),
        "database_write": False,
        "scenarios": [run_scenario(name, SCENARIOS[name]) for name in names],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
