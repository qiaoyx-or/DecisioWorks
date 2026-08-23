# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Helpers for running DecisioCore examples from agent recipe YAML files."""

from __future__ import annotations

from copy import deepcopy
from importlib import import_module
from pathlib import Path
from typing import Any

import yaml

from core.context import DecisionContext
from core.types import StandardActionType

EXAMPLES_DIR = Path(__file__).resolve().parent
DECISIOCORE_ROOT = EXAMPLES_DIR.parent
WORKSPACE_ROOT = DECISIOCORE_ROOT.parent
RECIPE_DIR = EXAMPLES_DIR / "agent_recipes"
PATH_KEYS = {
    "source", "database", "target", "result_target", "data_layer_path"
}


def load_recipe(recipe_name_or_path: str | Path) -> dict[str, Any]:
    """Load an agent recipe by name or file path."""

    recipe_path = _recipe_path(recipe_name_or_path)
    with recipe_path.open("r", encoding="utf-8") as stream:
        recipe = yaml.safe_load(stream) or {}

    if not isinstance(recipe, dict):
        raise ValueError(f"Recipe must be a YAML mapping: {recipe_path}")

    recipe.setdefault("_recipe_path", str(recipe_path))

    return resolve_recipe_paths(recipe, WORKSPACE_ROOT)


def register_recipe_capabilities(cap_reg, recipe: dict[str, Any]) -> list[str]:
    """Register capability functions declared in recipe.register.

    Each item must be a dotted function path accepting a CapabilityRegistry.
    The return value is the list of successfully registered dotted paths for
    audit and tests.
    """

    registered: list[str] = []
    for dotted in recipe.get("register", []) or []:
        module_name, _, function_name = str(dotted).rpartition(".")
        if not module_name or not function_name:
            raise ValueError(f"Invalid recipe registration function: {dotted}")

        module = import_module(module_name)
        register = getattr(module, function_name, None)
        if register is None:
            raise ValueError(
                f"Unsupported recipe registration function: {dotted}"
            )

        register(cap_reg)
        registered.append(str(dotted))

    return registered



def context_from_recipe(recipe: dict[str, Any]) -> DecisionContext:
    """Build a DecisionContext from recipe.context."""

    context_config = deepcopy(recipe.get("context") or {})
    if not isinstance(context_config, dict):
        raise ValueError("recipe.context must be a mapping")

    ctx = DecisionContext()
    for field_name in ("inputs", "derived", "constraints", "metadata"):
        value = context_config.get(field_name)
        if value is not None:
            if not isinstance(value, dict):
                raise ValueError(
                    f"recipe.context.{field_name} must be a mapping"
                )

            getattr(ctx, field_name).update(value)

    if "objective" in context_config:
        ctx.objective = context_config["objective"]

    if "disturbances" in context_config:
        ctx.disturbances = list(context_config["disturbances"] or [])

    return ctx


def pipeline_from_recipe(recipe: dict[str, Any]) -> list[StandardActionType]:
    """Convert recipe.pipeline entries into StandardActionType values."""

    pipeline = recipe.get("pipeline") or []
    if not isinstance(pipeline, list):
        raise ValueError("recipe.pipeline must be a list")

    return [
        action if isinstance(
            action, StandardActionType
        ) else StandardActionType(str(action)) for action in pipeline
    ]


def resolve_recipe_paths(
        recipe: dict[str, Any],
        workspace: str | Path = WORKSPACE_ROOT
) -> dict[str, Any]:
    """
    Resolve path-like recipe values to absolute paths relative to the
    workspace root.
    """

    resolved = deepcopy(recipe)
    _resolve_mapping_paths(resolved, Path(workspace).resolve())

    return resolved


def _recipe_path(recipe_name_or_path: str | Path) -> Path:
    candidate = Path(recipe_name_or_path).expanduser()
    if candidate.suffix in {
            ".yaml", ".yml"
    } or candidate.is_absolute() or candidate.parent != Path("."):
        path = candidate
    else:
        path = RECIPE_DIR / f"{candidate}.yaml"

    if not path.is_absolute():
        path = path.resolve()

    if not path.exists():
        raise FileNotFoundError(f"Recipe file does not exist: {path}")

    return path


def _resolve_mapping_paths(
        value: Any,
        workspace: Path, key: str | None = None
) -> Any:
    if isinstance(value, dict):
        for item_key, item_value in list(value.items()):
            value[item_key] = _resolve_mapping_paths(
                item_value, workspace, str(item_key)
            )
        return value

    if isinstance(value, list):
        return [
            _resolve_mapping_paths(item, workspace, key) for item in value
        ]

    if isinstance(value, str) and key in PATH_KEYS and value:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = workspace / path
        return str(path.resolve())

    return value
