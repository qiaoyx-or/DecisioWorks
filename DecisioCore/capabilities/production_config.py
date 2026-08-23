# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Shared configuration parsing helpers for production planning and scheduling capabilities."""

from __future__ import annotations

from typing import Any

from core.context import DecisionContext

DEFAULT_PRODUCTION_KEY = "production"
DEFAULT_ENGINE_KEY = "production_engine"
DEFAULT_RESULT_KEY = "planning_result"


SCENARIO_CONFIG_KEYS = {
    "constraints",
    "objective",
    "changeover",
    "setup_parameters",
    "setup_mode",
    "initial_objective_overrides",
    "iterations",
    "solver",
    "dispatch",
    "workcenter",
    "sequence_length",
    "cycle_count",
    "preprocess",
    "filter_zero_values",
}

SCENARIO_ALIASES = {
    "workshop": (
        "planning", "workshop", "production_planning", "production_scheduling"
    ),
    "circular_sequence": (
        "scheduling", "circular_sequence"
    ),
}


def resolve_production_config(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Resolve production config without mixing planning and scheduling sections.

    Preferred structure:
        ctx.inputs["production"] = {
            "engine_type": "workshop" | "circular_sequence",
            "planning": {...},
            "scheduling": {...},
        }

    Compatibility structure:
        ctx.inputs["production"] = {"engine_type": "...", "constraints": {...}, ...}
    """

    common: dict[str, Any] = {}
    selected: dict[str, Any] = {}
    flat_compat: dict[str, Any] = {}

    for container in (ctx.inputs, ctx.metadata):
        for key in (DEFAULT_PRODUCTION_KEY, "production_engine"):
            value = container.get(key)
            if isinstance(value, dict):
                _merge_production_container(
                    value, common, selected, flat_compat
                )

    if params:
        _merge_production_container(
            params, common, selected, flat_compat
        )

    selected_engine_type = _resolve_engine_type(
        common, flat_compat, selected, ctx
    )
    nested = _select_scenario_config(selected, selected_engine_type)
    explicit = _explicit_scenario_config(ctx, selected_engine_type)

    config = dict(common)
    if nested:
        config.update(nested)
    elif explicit:
        config.update(explicit)
    else:
        # Backward compatibility: only apply flat scenario keys when no isolated
        # scenario section exists. This prevents planning and scheduling sections
        # from contaminating each other in the new structure.
        config.update(flat_compat)
    if explicit:
        config.update(explicit)
    if params:
        scenario_aliases = SCENARIO_ALIASES[
            "workshop"
        ] + SCENARIO_ALIASES[
            "circular_sequence"
        ]
        config.update(
            {
                key: value for key, value in params.items() if key not in scenario_aliases
            }
        )

    config["engine_type"] = selected_engine_type

    return config


def _resolve_engine_type(
    common: dict[str, Any],
    flat_compat: dict[str, Any],
    selected: dict[str, Any],
    ctx: DecisionContext,
) -> str:
    if "engine_type" in common or "engine_type" in flat_compat:
        return engine_type(common | flat_compat)

    selected_keys = set(selected)
    if selected_keys & set(SCENARIO_ALIASES["circular_sequence"]):
        return "circular_sequence"

    if selected_keys & set(SCENARIO_ALIASES["workshop"]):
        return "workshop"

    for container in (ctx.inputs, ctx.metadata):
        if any(
                isinstance(
                    container.get(key), dict
                ) for key in SCENARIO_ALIASES["circular_sequence"]
        ):
            return "circular_sequence"

        if any(
                isinstance(
                    container.get(key), dict
                ) for key in SCENARIO_ALIASES["workshop"]
        ):
            return "workshop"

    return engine_type(common | flat_compat)


def production_engine_key(config: dict[str, Any]) -> str:
    """Return an engine cache key isolated by production scenario."""

    return f"{DEFAULT_ENGINE_KEY}:{engine_type(config)}"


def production_result_key(config: dict[str, Any]) -> str:
    """Return a result cache key isolated by production scenario."""

    return f"{DEFAULT_RESULT_KEY}:{engine_type(config)}"


def _merge_production_container(
    value: dict[str, Any],
    common: dict[str, Any],
    selected: dict[str, Any],
    flat_compat: dict[str, Any],
) -> None:
    scenario_aliases = SCENARIO_ALIASES[
        "workshop"
    ] + SCENARIO_ALIASES[
        "circular_sequence"
    ]

    for key, item in value.items():
        if key in scenario_aliases:
            if isinstance(item, dict):
                selected[key] = dict(item)
        elif key in SCENARIO_CONFIG_KEYS:
            flat_compat[key] = item
        else:
            common[key] = item


def _select_scenario_config(
        selected: dict[str, Any],
        selected_engine_type: str
) -> dict[str, Any]:
    config: dict[str, Any] = {}

    for key in SCENARIO_ALIASES.get(selected_engine_type, ()):
        value = selected.get(key)
        if isinstance(value, dict):
            config.update(value)
    return config


def _explicit_scenario_config(
        ctx: DecisionContext,
        selected_engine_type: str
) -> dict[str, Any]:
    config: dict[str, Any] = {}
    for container in (ctx.inputs, ctx.metadata):
        for key in SCENARIO_ALIASES.get(selected_engine_type, ()):
            value = container.get(key)
            if isinstance(value, dict):
                config.update(value)

    return config


def engine_type(config: dict[str, Any]) -> str:
    raw = str(config.get("engine_type", "workshop")).lower().replace("-", "_")
    aliases = {
        "planning": "workshop",
        "production_planning": "workshop",
        "workshop_planning": "workshop",
        "scheduling": "circular_sequence",
        "production_scheduling": "circular_sequence",
        "circular": "circular_sequence",
    }

    return aliases.get(raw, raw)


def section(config: dict[str, Any], name: str) -> dict[str, Any]:
    value = config.get(name, {})

    if hasattr(value, "items"):
        return dict(value.items()) if not isinstance(value, dict) else dict(value)
    return {}


def as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default

    if isinstance(value, bool):
        return value

    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def as_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default

    return int(value)


def as_float(value: Any) -> float:
    return float(str(value).split("#", 1)[0].strip())


def is_csp(config: dict[str, Any]) -> bool:
    constraints = section(config, "constraints")
    return as_bool(constraints.get("CSP") or constraints.get("csp"), False)


def objective_weights(config: dict[str, Any]) -> dict[str, float]:
    objective = section(config, "objective")
    return {str(key): as_float(value) for key, value in objective.items()}


def solver_config(config: dict[str, Any]) -> dict[str, Any]:
    solver = section(config, "solver")
    normalized: dict[str, Any] = {}

    for key, value in solver.items():
        name = str(key)
        if name in {"time_limit", "threads"}:
            normalized[name] = as_int(value)
        else:
            normalized[name] = value

    return normalized


def business_data(ctx: DecisionContext, config: dict[str, Any]):
    """Return standardized business data loaded by DATA_ACQUISITION.

    Data preprocessing belongs to the selected engine-entry function
    (``ensure_workshop_engine`` or ``ensure_circular_sequence_engine``), where
    the target Form/Engine is known. Keeping this helper read-only prevents the
    same preprocessing pipeline from running once during data lookup and again
    during engine construction.
    """

    key = config.get("business_data_key", "business_data")

    if key not in ctx.derived:
        raise KeyError(f"Missing business data in ctx.derived[{key!r}]")

    return ctx.derived[key]
