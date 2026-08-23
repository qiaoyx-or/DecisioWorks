# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""AI-friendly discovery and recipe execution entrypoints for DecisioCore.

This module intentionally stays lightweight and PYTHONPATH-friendly.  It exposes
DecisioCore contracts, recipes, and summary-level run artifacts without exposing
raw GOCK/solver internals.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import logging
import time
import traceback
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from core.context import DecisionContext
from capabilities.data_acquisition import register_business_data_acquisition
from capabilities.marginalization import register_marginalization_capabilities
from capabilities.objective_system import register_objective_system_capability
from capabilities.planning_system import register_planning_system_capabilities
from capabilities.production import register_production_capabilities
from marginal_control.capability import register_marginal_control_capabilities
from toolkit import create_standard_engine


DECISIOCORE_ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = DECISIOCORE_ROOT.parent
DATASETS_ROOT = WORKSPACE_ROOT / "DataSets"
RECIPE_DIR = DECISIOCORE_ROOT / "examples" / "agent_recipes"
CAPABILITIES_PATH = DECISIOCORE_ROOT / "capabilities.yaml"
ACTION_CONTRACTS_PATH = DECISIOCORE_ROOT / "action_contracts.yaml"

HEAVY_CONTEXT_KEYS = {
    "business_data",
    "production_engine",
    "planning_result",
    "production_result",
}

REGISTRATION_FUNCTIONS = {
    "capabilities.data_acquisition.register_business_data_acquisition": register_business_data_acquisition,
    "capabilities.production.register_production_capabilities": register_production_capabilities,
    "capabilities.objective_system.register_objective_system_capability": register_objective_system_capability,
    "capabilities.planning_system.register_planning_system_capabilities": register_planning_system_capabilities,
    "capabilities.planning_system.register_planning_system_capability": register_planning_system_capabilities,
    "capabilities.marginalization.register_marginalization_capabilities": register_marginalization_capabilities,
    "marginal_control.capability.register_marginal_control_capabilities": register_marginal_control_capabilities,
}


class AiToolkitError(Exception):
    """Raised for recoverable AI-toolkit command failures."""


@contextlib.contextmanager
def _quiet_decisioworks_logging():
    logger = logging.getLogger("decisioworks")
    previous_disabled = logger.disabled
    logger.disabled = True
    try:
        yield
    finally:
        logger.disabled = previous_disabled


def read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def build_discovery() -> dict[str, Any]:
    """Build a machine-readable inventory for agents without executing recipes."""

    action_contracts = read_yaml(ACTION_CONTRACTS_PATH)
    capabilities = read_yaml(CAPABILITIES_PATH)
    recipes = _discover_recipes()
    datasets = _discover_datasets()

    return {
        "schema_version": "1.0",
        "project": "DecisioWorks",
        "entrypoints": {
            "import_mode": f"PYTHONPATH={DECISIOCORE_ROOT}",
            "commands": [
                "python -m ai_toolkit discover --pretty",
                "python -m ai_toolkit run-recipe <recipe> --pretty",
            ],
        },
        "standard_actions": action_contracts.get("standard_actions", {}),
        "capability_groups": capabilities.get("capability_groups", {}),
        "tool_cards": _build_tool_cards(action_contracts, capabilities, recipes),
        "recipes": recipes,
        "datasets": datasets,
        "guardrails": {
            "license_boundary": (
                "DecisioCore is source-available for evaluation, verification, "
                "and integration testing. It is not open-source software and "
                "does not grant commercial deployment, redistribution, SaaS "
                "operation, competitive reuse, or protected capability use rights."
            ),
            "gock_boundary": "Use DecisioCore.engine_adapters; do not call OptimizationCalculusKernel directly from agent workflows.",
            "database_write_requires_dispatch_target": True,
            "raw_solver_objects_exported": False,
        },
    }


def run_recipe(
    recipe_name_or_path: str | Path,
    *,
    artifact_dir: str | Path | None = None,
    run_id: str | None = None,
    include_audit_records: bool = False,
) -> dict[str, Any]:
    """
    Execute a recipe through DecisioCore standard actions and return
    JSON-safe summary.
    """

    from examples.recipe_loader import (
        context_from_recipe,
        load_recipe,
        pipeline_from_recipe
    )

    started_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        recipe = load_recipe(recipe_name_or_path)
        engine, cap_reg, _action_reg, auditor = create_standard_engine(
            max_workers=2
        )
        for dotted in recipe.get("register", []) or []:
            register = REGISTRATION_FUNCTIONS.get(str(dotted))
            if register is None:
                raise AiToolkitError(
                    f"Unsupported recipe registration function: {dotted}"
                )
            register(cap_reg)

        ctx = context_from_recipe(recipe)
        pipeline = pipeline_from_recipe(recipe)
        with _quiet_decisioworks_logging(), contextlib.redirect_stdout(
                io.StringIO()
        ):
            ctx = engine.execute_pipeline(pipeline, ctx)

        completed_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        summary = _run_summary(
            recipe,
            ctx,
            auditor.records,
            pipeline=[getattr(item, "value", str(item)) for item in pipeline],
            started_at=started_at,
            completed_at=completed_at,
            include_audit_records=include_audit_records,
        )
    except Exception as exc:
        completed_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        summary = _error_summary(
            recipe_name_or_path, exc, started_at, completed_at
        )

    if artifact_dir:
        artifact_paths = write_run_artifacts(
            summary, artifact_dir, run_id=run_id
        )
        summary["artifacts"] = artifact_paths

    return summary


def write_run_artifacts(
        summary: dict[str, Any],
        artifact_dir: str | Path, *, run_id: str | None = None
) -> list[dict[str, str]]:
    """
    Write summary-level run artifacts and return relative artifact descriptors.
    """

    base = Path(artifact_dir).expanduser().resolve()
    final_run_id = run_id or str(summary.get("run_id") or f"run-{int(time.time())}")
    run_dir = base / final_run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "schema_version": "1.0",
        "run_id": final_run_id,
        "recipe": summary.get("recipe", {}).get("name"),
        "request_id": summary.get("request_id"),
        "status": summary.get("status"),
        "started_at": summary.get("started_at"),
        "completed_at": summary.get("completed_at"),
        "guardrails": {
            "gock_boundary": "DecisioCore.engine_adapters only",
            "raw_solver_objects_exported": False,
            "database_write_requires_dispatch_target": True,
        },
        "artifacts": [
            "run_manifest.json",
            "run_summary.json",
            "audit_records.json",
            "context_summary.json",
        ],
    }

    artifact_summary = dict(summary)
    artifact_summary["artifacts"] = []
    audit_records = summary.get("audit", {}).get("records", [])
    context_summary = summary.get("context_summary", {})

    files = {
        "run_manifest.json": manifest,
        "run_summary.json": artifact_summary,
        "audit_records.json": audit_records,
        "context_summary.json": context_summary,
    }
    for name, payload in files.items():
        write_json(run_dir / name, payload)

    return [
        {"name": name, "path": str((run_dir / name).relative_to(base))}
        for name in files
    ]


def summarize_context(ctx: DecisionContext) -> dict[str, Any]:
    """
    Return a compact summary of DecisionContext without raw engine/data objects.
    """

    return {
        "request_id": ctx.request_id,
        "inputs": _json_safe(ctx.inputs),
        "derived": {
            key: _summarize_context_value(
                key, value
            ) for key, value in sorted(
                ctx.derived.items()
            )
        },
        "derived_keys": sorted(ctx.derived.keys()),
        "constraints": _json_safe(ctx.constraints),
        "objective": _json_safe(ctx.objective),
        "solutions": [_summarize_solution(item) for item in ctx.solutions],
        "best_solution": _summarize_solution(ctx.best_solution),
        "disturbance_count": len(ctx.disturbances),
        "metadata": _json_safe(ctx.metadata),
        "history": _json_safe(ctx.history),
    }


def _discover_recipes() -> list[dict[str, Any]]:
    recipes = []
    for path in sorted(RECIPE_DIR.glob("*.yaml")):
        recipe = read_yaml(path)
        pipeline = [str(item) for item in recipe.get("pipeline", []) or []]
        recipes.append(
            {
                "name": recipe.get("name") or path.stem,
                "path": str(path.relative_to(WORKSPACE_ROOT)),
                "purpose": recipe.get("purpose", ""),
                "pipeline": pipeline,
                "register": recipe.get("register", []) or [],
                "expected_outputs": recipe.get("expected_outputs", []) or [],
                "safety": recipe.get("safety", {}) or {},
            }
        )
    return recipes


def _discover_datasets() -> list[dict[str, Any]]:
    datasets = []
    for path in sorted(DATASETS_ROOT.rglob("manifest.yaml")):
        manifest = read_yaml(path)
        if not manifest:
            continue
        datasets.append(
            {
                "id": _dataset_id_from_manifest(path),
                "path": str(path.relative_to(WORKSPACE_ROOT)),
                "dataset": manifest.get("dataset", {}),
                "execution_contract": manifest.get("execution_contract", {}),
                "validation": manifest.get("validation", {}),
                "ai_profile": manifest.get("ai_profile", {}),
            }
        )
    return datasets


def _dataset_id_from_manifest(path: Path) -> str:
    """Return a stable discovery id for top-level and nested datasets."""

    rel_parent = path.parent.relative_to(DATASETS_ROOT)
    if len(rel_parent.parts) == 1:
        return rel_parent.parts[0]
    return "__".join(rel_parent.parts)


def _build_tool_cards(
    action_contracts: dict[str, Any],
    capabilities: dict[str, Any],
    recipes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    standard_actions = action_contracts.get("standard_actions", {}) or {}
    capability_groups = capabilities.get("capability_groups", {}) or {}
    safety = capabilities.get("capability_groups", {}).get("agent_usage_notes")
    if safety is None:
        safety = capabilities.get("agent_usage_notes", []) or []

    cards = []
    for action_name, contract in standard_actions.items():
        handlers = []
        for group_name, group in capability_groups.items():
            if not isinstance(group, Mapping):
                continue

            for action in group.get("actions", []) or []:
                if action.get("action") == action_name:
                    handlers.append(
                        {
                            "group": group_name,
                            "handler": action.get("handler"),
                            "register_function": group.get("register_function"),
                        }
                    )
        suggested_recipes = [
            recipe["name"] for recipe in recipes if action_name in recipe.get(
                "pipeline", []
            )
        ]
        card = {
            "name": action_name,
            "intent": contract.get("intent"),
            "required_inputs": contract.get("required_inputs", []) or [],
            "optional_inputs": contract.get("optional_inputs", []) or [],
            "expected_outputs": contract.get("expected_outputs", []) or [],
            "failure_conditions": contract.get("failure_conditions", []) or [],
            "capability_handlers": handlers,
            "suggested_recipes": suggested_recipes,
            "safety": safety,
        }
        if contract.get("skipped_when"):
            card["skipped_when"] = contract.get("skipped_when")

        if contract.get("implementation_status"):
            card["implementation_status"] = contract.get("implementation_status")

        cards.append(card)

    return cards


def _run_summary(
    recipe: dict[str, Any],
    ctx: DecisionContext,
    audit_records: list[dict[str, Any]],
    *,
    pipeline: list[str],
    started_at: str,
    completed_at: str,
    include_audit_records: bool,
) -> dict[str, Any]:
    errors = ctx.metadata.get("errors", []) or []
    warnings = ctx.metadata.get("warnings", []) or []
    status = "error" if errors else "ok"
    context_summary = summarize_context(ctx)
    production_analysis = ctx.derived.get("production_analysis")

    return {
        "schema_version": "1.0",
        "run_id": f"{recipe.get('name', 'recipe')}-{ctx.request_id}",
        "started_at": started_at,
        "completed_at": completed_at,
        "recipe": {
            "name": recipe.get("name"),
            "path": recipe.get("_recipe_path"),
            "purpose": recipe.get("purpose"),
        },
        "status": status,
        "request_id": ctx.request_id,
        "pipeline": pipeline,
        "errors": _json_safe(errors),
        "warnings": _json_safe(warnings),
        "outputs": {
            "best_solution": _summarize_solution(ctx.best_solution),
            "solution_count": len(ctx.solutions),
            "derived_keys": sorted(ctx.derived.keys()),
            "production_analysis_keys": sorted(
                production_analysis.keys()
            ) if isinstance(
                production_analysis, Mapping
            ) else [],
        },
        "audit": {
            "record_count": len(audit_records),
            "records": _json_safe(audit_records) if include_audit_records else [],
        },
        "context_summary": context_summary,
        "guardrails": {
            "gock_boundary": "DecisioCore.engine_adapters only",
            "raw_solver_objects_exported": False,
            "database_write_requires_dispatch_target": True,
        },
        "artifacts": [],
    }


def _error_summary(
        recipe_name_or_path: str | Path,
        exc: Exception,
        started_at: str,
        completed_at: str
) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "run_id": f"error-{int(time.time())}",
        "started_at": started_at,
        "completed_at": completed_at,
        "recipe": {"name_or_path": str(recipe_name_or_path)},
        "status": "error",
        "request_id": None,
        "pipeline": [],
        "errors": [str(exc)],
        "warnings": [],
        "outputs": {},
        "audit": {"record_count": 0, "records": []},
        "context_summary": {},
        "guardrails": {
            "gock_boundary": "DecisioCore.engine_adapters only",
            "raw_solver_objects_exported": False,
            "database_write_requires_dispatch_target": True,
        },
        "debug": {"traceback": traceback.format_exc(limit=5)},
        "artifacts": [],
    }


def _summarize_context_value(key: str, value: Any) -> Any:
    if key in HEAVY_CONTEXT_KEYS:
        return _object_summary(value)
    return _json_safe(value)


def _summarize_solution(solution: Any) -> Any:
    if solution is None:
        return None

    if not isinstance(solution, Mapping):
        return _object_summary(solution)

    summary = {}
    for key, value in solution.items():
        if key == "result":
            summary[key] = _object_summary(value)
        else:
            summary[key] = _json_safe(value, max_depth=3, max_items=20)

    return summary


def _object_summary(value: Any) -> dict[str, Any]:
    summary: dict[str, Any] = {"type": type(value).__name__}
    shape = getattr(value, "shape", None)
    if shape is not None:
        summary["shape"] = [int(item) for item in shape]

    if isinstance(value, Mapping):
        summary["key_count"] = len(value)
        summary["keys"] = [str(item) for item in list(value.keys())[:20]]
    elif isinstance(value, Sequence) and not isinstance(
            value, (str, bytes, bytearray)
    ):
        summary["count"] = len(value)

    return summary


def _json_safe(value: Any, *, max_depth: int = 4, max_items: int = 50) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    if max_depth < 0:
        return _object_summary(value)

    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass

    if isinstance(value, Path):
        return str(value)

    if isinstance(value, Mapping):
        return {
            str(key): _json_safe(
                item,
                max_depth=max_depth - 1,
                max_items=max_items
            ) for key, item in list(value.items())[:max_items]
        }

    if isinstance(
            value, Sequence
    ) and not isinstance(
        value, (str, bytes, bytearray)
    ):
        return [
            _json_safe(
                item, max_depth=max_depth - 1, max_items=max_items
            ) for item in list(value)[:max_items]
        ]

    if hasattr(value, "to_dict"):
        try:
            return _json_safe(
                value.to_dict(),
                max_depth=max_depth - 1,
                max_items=max_items
            )
        except Exception:
            return _object_summary(value)

    return _object_summary(value)


def _print_json(payload: Any, *, pretty: bool = False) -> None:
    kwargs = {"ensure_ascii": False}
    if pretty:
        kwargs["indent"] = 2
    print(json.dumps(payload, **kwargs))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="AI-friendly DecisioCore discovery and recipe runner."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    discover = subparsers.add_parser(
        "discover",
        help="Print AI-friendly toolkit discovery JSON."
    )
    discover.add_argument(
        "--pretty", action="store_true", help="Pretty-print JSON output."
    )

    run = subparsers.add_parser(
        "run-recipe",
        help="Run a DecisioCore recipe and print JSON summary."
    )
    run.add_argument("recipe", help="Recipe name or path.")
    run.add_argument(
        "--artifact-dir",
        help="Optional directory for summary-level run artifacts."
    )
    run.add_argument("--run-id", help="Optional artifact run id.")
    run.add_argument(
        "--include-audit-records",
        action="store_true",
        help="Include safe audit records in stdout JSON."
    )
    run.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print JSON output."
    )

    args = parser.parse_args(argv)
    if args.command == "discover":
        payload = build_discovery()
        _print_json(payload, pretty=args.pretty)
        return 0

    if args.command == "run-recipe":
        payload = run_recipe(
            args.recipe,
            artifact_dir=args.artifact_dir,
            run_id=args.run_id,
            include_audit_records=args.include_audit_records,
        )
        _print_json(payload, pretty=args.pretty)
        return 0 if payload.get("status") == "ok" else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
